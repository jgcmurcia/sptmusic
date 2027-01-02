"""Índice local de música y M3U. Las referencias de una lista nunca se abren."""
from __future__ import annotations

import codecs
import hashlib
import os
from pathlib import Path
import posixpath as posix
import re
import sqlite3
import stat
import time
import unicodedata
from collections import defaultdict
from urllib.parse import urlsplit, unquote

AUDIO = {'.mp3', '.flac', '.m4a', '.ogg', '.opus', '.wav', '.aac', '.aiff',
         '.aif', '.alac', '.wma', '.ape', '.wv', '.mpc', '.dsf', '.m4b'}
LISTS = {'.m3u', '.m3u8'}
MAX_SIZE = 8 * 1024 * 1024
CAT = '@catalog'
DEFAULT_MUSIC = '/music'


def digest(b):
    return hashlib.sha256(b).hexdigest()


def stamp():
    return int(time.time())


def fold(s):
    return unicodedata.normalize("NFC", s).casefold()


def recording_key(folder, stem):
    """Admite los dos órdenes del script antiguo sin perder versiones ni cruzar carpetas."""
    parts = fold(stem).split(' - ')
    if len(parts) == 2 and all(part.strip() for part in parts):
        return folder, tuple(sorted(part.strip() for part in parts))
    return folder, (fold(stem),)


def audio_key(path):
    return recording_key(posix.dirname(path),posix.splitext(posix.basename(path))[0])


def extension(s):
    return posix.splitext(s)[1].lower()


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def valid_rel(s):
    return (isinstance(s, str) and 0 < len(s) <= 4096 and
            not re.search(r'[\x00-\x1f\x7f\\]', s) and
            all(x not in ('', '.', '..') for x in s.split('/')))


def safe_path(root, key):
    require(valid_rel(key), 'Ruta fuera de la biblioteca o con caracteres no admitidos.')
    p = root
    for part in key.split('/'):
        p = p / part
        require(not p.is_symlink(), 'No se admiten enlaces simbólicos.')
    return p


def read_regular(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode), 'Se esperaba un archivo normal.')
        raw = f.read(MAX_SIZE + 1)
        require(len(raw) <= MAX_SIZE, 'Lista demasiado grande (máximo 8 MiB).')
        return raw


class Document:
    def __init__(self, raw):
        self.bom = raw.startswith(codecs.BOM_UTF8)
        self.encoding = 'utf-8-sig' if self.bom else 'utf-8'
        try:
            t = raw.decode(self.encoding)
        except UnicodeDecodeError:
            require(not self.bom, 'UTF-8 dañado.')
            self.encoding = 'cp1252'
            t = raw.decode(self.encoding)
        require('\0' not in t, 'Archivo binario o UTF-16. Convierte la lista a UTF-8.')
        match = re.search(r'\r\n|\n|\r', t)
        self.eol = match[0] if match else '\n'
        self.text = t.replace('\r\n', '\n').replace('\r', '\n')
        self.rev = digest(raw)
        require(not re.search(r'(?im)^\s*#EXT-X-', self.text), 'Lista HLS omitida.')

    def encode(self, text):
        try:
            return text.replace('\n', self.eol).encode(self.encoding)
        except UnicodeEncodeError as e:
            raise ValueError('La lista usa Windows-1252. Convierte a UTF-8 para añadir estos caracteres.') from e


def parse_catalog(text):
    rows, names, folders, urls = [], set(), set(), set()
    for n, line in enumerate(text.split('\n'), 1):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        parts = line.split('|')
        require(len(parts) in (2, 3), f'Línea {n} · Usa nombre|URL|carpeta.')
        name, url = parts[:2]
        folder = (parts[2] if len(parts) == 3 else '') or name
        for s in (name, folder):
            require(valid_rel(s) and not re.search(r'[/|:*?"<>]', s)
                    and not s.startswith(('-', '#')) and s == s.strip() and '  ' not in s,
                    f'Línea {n} · Nombre o carpeta no válidos.')
        m = re.fullmatch(r'https://open\.spotify\.com/(?:intl-[a-zA-Z]{2}/)?'
                         r'(playlist|artist|album|track)/([A-Za-z0-9]+)/?(?:[?#][^\s|]*)?',url)
        require(m, f'Línea {n} · Usa un enlace de playlist, artista, álbum o canción de Spotify.')
        kind, ident = m.groups()
        url = f'https://open.spotify.com/{kind}/{ident}'
        require(name not in names and folder not in folders, f'Línea {n} · Nombre o carpeta repetidos.')
        names.add(name)
        folders.add(folder)
        base = url.partition('?')[0]
        rows.append(dict(name=name, folder=folder, url=url, kind=kind, duplicate=base in urls))
        urls.add(base)
    return rows


def signature(st):
    return f'{st.st_dev}:{st.st_ino}:{st.st_size}:{st.st_mtime_ns}:{st.st_ctime_ns}'


def file_hash(root, rel, expected):
    p = safe_path(root, rel)
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        st = os.fstat(fd)
        require(stat.S_ISREG(st.st_mode) and signature(st) == expected, 'Audio modificado, vuelve a analizar.')
        h = hashlib.file_digest(f, 'sha256').hexdigest()
        require(signature(os.fstat(fd)) == expected, 'Audio modificado durante el análisis.')
        return h


def entry_path(rel):
    return './' + rel if rel.startswith(('#', ' ')) or re.match(r'^\w+:', rel) else rel


class Index:
    def __init__(self, root, data, aliases):
        self.root, self.data = root, data
        self.aliases = sorted({s.replace('\\', '/').rstrip('/') for s in [str(root), '/music', *aliases] if s},
                              key=len, reverse=True)
        self.audio, self.folders, self.lists = {}, {'.'}, {}
        self.refs = {}
        self.excluded = set()
        self.recordings = defaultdict(list)
        self.names, self.paths = defaultdict(list), defaultdict(list)
        self.warnings = []
        self.incomplete = False
        self.summary = {}

    def walk(self):
        def warn(exc):
            self.incomplete = True
            self.warnings.append(str(exc))

        for directory, dirs, files in os.walk(self.root, onerror=warn, followlinks=False):
            here = Path(directory)
            skipped = {d for d in dirs if (here / d).is_symlink() or d in
                       ('.sptmusic-trash', '.Trash', '.snapshot', '@eaDir', '#recycle', '$RECYCLE.BIN')}
            self.excluded.update((here / d).relative_to(self.root).as_posix() for d in skipped)
            dirs[:] = sorted(set(dirs) - skipped)
            folder = here.relative_to(self.root).as_posix()
            if folder != '.' and (not valid_rel(folder) or any(0xd800 <= ord(c) <= 0xdfff for c in folder)):
                self.warnings.append(f'{folder!r} · Carpeta omitida por su nombre.')
                dirs.clear()
                continue
            self.folders.add(folder)
            for fn in files:
                ext = extension(fn)
                if ext not in AUDIO | LISTS:
                    continue
                p = here / fn
                key = p.relative_to(self.root).as_posix()
                try:
                    st = p.lstat()
                    if not stat.S_ISREG(st.st_mode) or not valid_rel(key) or any(
                            0xd800 <= ord(c) <= 0xdfff for c in key):
                        self.excluded.add(key)
                        self.warnings.append(f'{key!r} · Enlace o nombre no admitido.')
                        continue
                    if ext in LISTS:
                        self.lists[key] = st.st_mtime
                    else:
                        self.audio[key] = (st.st_size, signature(st), (st.st_dev, st.st_ino))
                        self.names[fold(fn)].append(key)
                        self.paths[fold(key)].append(key)
                        if st.st_size:
                            self.recordings[audio_key(key)].append(key)
                except OSError as exc:
                    warn(exc)

    def locate(self, playlist, raw):
        s = raw.strip().replace('\\', '/')
        if s.lower().startswith('file:'):
            try:
                url = urlsplit(s)
            except ValueError:
                return 'external', s, ''
            if url.netloc and url.netloc.lower() != 'localhost':
                return 'external', s, ''
            s = unquote(url.path).replace('\\', '/')
            if re.match(r'^/[a-zA-Z]:/', s):
                s = s[1:]
        if s.startswith('//'):
            return 'external', s, ''
        if not re.match(r'^[A-Za-z]:/', s) and re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*:', s):
            return 'url', s, ''
        directory = posix.dirname(playlist)
        if s.startswith('/') or re.match(r'^[A-Za-z]:/', s):
            for prefix in self.aliases:
                if prefix and s.startswith(prefix + '/'):
                    key = s[len(prefix) + 1:].lstrip('/')
                    break
            else:
                return 'external', s, ''
        else:
            key = posix.join(directory, s)
        key = posix.normpath(key)
        if not valid_rel(key) or extension(key) not in AUDIO:
            return 'external', s, ''
        if key in self.audio:
            return 'ok', key, ''
        if self.excluded:
            parts = key.split('/')
            if any('/'.join(parts[:i]) in self.excluded for i in range(1, len(parts)+1)):
                return 'external', s, ''
        if '%' in key:
            decoded = unquote(key)
            if decoded in self.audio:
                return 'ok', decoded, ''
        choices = (self.paths.get(fold(key)) or self.recordings.get(audio_key(key)) or
                   self.names.get(fold(posix.basename(key)), []))
        suggestion = entry_path(posix.relpath(choices[0], directory or '.')) if len(choices) == 1 else ''
        return 'missing', key, suggestion

    def parse(self, key, doc):
        entries, seen, extinf = [], {}, None
        custom = False
        for n, line in enumerate(doc.text.split('\n'), 1):
            s = line.strip()
            if not s:
                continue
            if s.startswith('#'):
                if s.upper().startswith('#EXTINF:'):
                    extinf = n
                elif s.upper().startswith(('#EXT', '#KODIPROP', '#VLCOPT')) and s.upper() != '#EXTM3U':
                    custom = True
                continue
            kind, target, fix = self.locate(key, s)
            first = None
            if kind in ('ok', 'missing'):
                first = seen.get(target)
                seen.setdefault(target, n)
            entries.append(dict(line=n, raw=s, kind=kind, target=target, fix=fix, first=first, meta=extinf))
            extinf = None
        return entries, custom

    def compare_files(self, deep, progress):
        by_size = defaultdict(list)
        for key, (size, _, _) in self.audio.items():
            if size > 0:
                by_size[size].append(key)
        candidates = [p for group in by_size.values() if len(group) > 1 for p in group]
        by_hash, pending = defaultdict(list), 0
        db = sqlite3.connect(self.data / 'hashes.sqlite3', timeout=10)
        try:
            db.execute('CREATE TABLE IF NOT EXISTS cache(sig TEXT PRIMARY KEY, sha TEXT NOT NULL)')
            for i, key in enumerate(candidates, 1):
                size, sig, _ = self.audio[key]
                row = db.execute('SELECT sha FROM cache WHERE sig=?', (sig,)).fetchone()
                if row:
                    sha = row[0]
                elif not deep:
                    pending += 1
                    continue
                else:
                    progress('Verificando archivos', i, len(candidates))
                    try:
                        sha = file_hash(self.root, key, sig)
                    except (OSError, ValueError) as e:
                        self.warnings.append(f'{key} · {e}')
                        pending += 1
                        continue
                    db.execute('INSERT OR REPLACE INTO cache VALUES (?,?)', (sig, sha))
                    if i % 25 == 0:
                        db.commit()
                by_hash[(size, sha)].append(key)
            db.commit()
        finally:
            db.close()
        copies = []
        for (size, sha), group in by_hash.items():
            if len(group) > 1:
                inodes = {self.audio[p][2] for p in group}
                copies.append(dict(paths=sorted(group), size=size, sha=sha,
                                   extra=size * (len(inodes) - 1), links=len(group) - len(inodes)))
        return sorted(copies, key=lambda x: -x['extra']), pending

    def run(self, deep=False, progress=lambda *_: None):
        progress('Leyendo carpetas', 0, 0)
        self.walk()
        docs, missing, repeats = [], [], []
        refs, sets = defaultdict(set), defaultdict(list)
        doc_order = {}
        for i, key in enumerate(sorted(self.lists, key=fold), 1):
            progress('Analizando listas', i, len(self.lists))
            try:
                doc = Document(read_regular(safe_path(self.root, key)))
                entries, custom = self.parse(key, doc)
            except (OSError, ValueError) as e:
                self.warnings.append(f'{key} · {e}')
                continue
            n_missing = n_repeated = n_ext = n_fix = 0
            order = []
            for entry in entries:
                k, target = entry['kind'], entry['target']
                order.append((k, target))
                if k == 'ok':
                    refs[target].add(key)
                if k == 'missing':
                    n_missing += 1
                    n_fix += bool(entry['fix'])
                    missing.append(dict(path=key, **entry))
                if k in ('url', 'external'):
                    n_ext += 1
                if entry['first'] is not None:
                    n_repeated += 1
                    repeats.append(dict(path=key, **entry))
            if order and not n_ext and not n_missing:
                sets[tuple(sorted(order))].append(key)
                doc_order[key] = tuple(order)
            docs.append(dict(path=key, rev=doc.rev, entries=len(entries), missing=n_missing,
                             repeated=n_repeated, external=n_ext, fixes=n_fix, custom=custom,
                             local=key.lower().endswith('.local.m3u'), modified=int(self.lists[key])))
        same = [dict(paths=paths, ordered=len({doc_order[k] for k in paths}) == 1, total=len(tracks))
                for tracks, paths in sets.items() if len(paths) > 1]
        self.refs = dict(refs)
        shared = [dict(track=k, paths=sorted(group)) for k, group in refs.items() if len(group) > 1]
        copies, pending = self.compare_files(deep, progress)
        tracks = [dict(path=p, size=info[0], refs=len(refs.get(p, ()))) for p, info in sorted(self.audio.items())]
        self.summary = dict(time=stamp(), docs=docs, tracks=tracks, folders=sorted(self.folders, key=fold),
                            missing=missing, repeats=repeats, same=same, shared=shared, copies=copies,
                            pending=pending, warnings=self.warnings, size=sum(a[0] for a in self.audio.values()))
        return self.summary
