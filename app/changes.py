"""Planes de edición, escrituras atómicas y copias de recuperación."""
import fcntl
import io
import zipfile
import json
import os
import posixpath as posix
import re
import secrets
import stat
import tempfile
from time import time_ns
from pathlib import Path
from collections import Counter
from contextlib import contextmanager, nullcontext

from library import (CAT, LISTS, MAX_SIZE, Document, Index, digest, entry_path, extension,
                     fold, parse_catalog, read_regular, require, safe_path, stamp)


@contextmanager
def lock(data):
    with (data / 'spotify-manager.lock').open('a') as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError('El gestor de consola está ocupado. Espera a que termine.') from exc
        yield


def atomic(path, content, expected=None, mode=0o600):
    """expected=None crea un archivo sin pisar uno ya existente."""
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.compas-', delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(content)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
            if expected is None:
                os.link(tmp, path)
            else:
                require(digest(read_regular(path)) == expected, 'Archivo modificado fuera de SPT Music. Vuelve a abrirlo.')
                os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    fd = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Changes:
    def __init__(self, index, writable=False):
        self.idx, self.writable = index, writable
        self.backups = self.idx.data / 'backups'
        self.backups.mkdir(exist_ok=True, mode=0o700)

    def path(self, key):
        if key == CAT:
            return self.idx.data / 'playlists.txt'
        require(isinstance(key, str) and extension(key) in LISTS, 'El destino debe ser .m3u o .m3u8.')
        return safe_path(self.idx.root, key)

    def load(self, key):
        path = self.path(key)
        try:
            raw = read_regular(path)
        except FileNotFoundError:
            require(path.parent.is_dir(), 'Selecciona una carpeta existente.')
            return None, Document(b'')
        return raw, Document(raw)

    def detail(self, key):
        raw, doc = self.load(key)
        base = dict(path=key, text=doc.text, rev=doc.rev if raw is not None else '',
                    encoding=doc.encoding)
        if key == CAT:
            try:
                return dict(**base, rows=parse_catalog(doc.text), error='')
            except ValueError as exc:
                return dict(**base, rows=[], error=str(exc))
        require(raw is not None, 'La lista ya no existe.')
        entries, custom = self.idx.parse(key, doc)
        return dict(**base, entries=entries, custom=custom)

    def cleaned_zip(self):
        # Exportación independiente. No se toca la biblioteca ni se incluyen archivos de audio.
        output = io.BytesIO()
        count = volume = 0
        with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=4) as archive:
            for d in self.idx.summary['docs']:
                if not d['repeated'] or d['custom']:
                    continue
                require(not re.match(r'^[A-Za-z]:', d['path']), 'Ruta no portable para un ZIP.')
                req = dict(mode='clean', path=d['path'], rev=d['rev'])
                _, _, cleaned = self.plan(req)
                volume += len(cleaned)
                require(volume <= 64 * 1024 * 1024, 'Más de 64 MiB de listas. Exporta una a una.')
                archive.writestr(d['path'], cleaned)
                count += 1
        require(count, 'No hay listas con repeticiones que puedan limpiarse automáticamente.')
        return output.getvalue()

    def history(self):
        results = []
        for path in sorted(self.backups.glob('*.json'), reverse=True):
            try:
                results.append(json.loads(read_regular(path)))
            except (OSError, ValueError):
                continue
        return results

    def inventory(self, key):
        parent = posix.dirname(key)
        folder = parent or '.'
        require(folder in self.idx.folders, 'Vuelve a analizar la carpeta.')
        require(key.lower().endswith('.local.m3u'), 'El inventario debe terminar en .local.m3u.')
        if parent:
            require(posix.basename(key) == posix.basename(parent) + '.local.m3u', 'Nombre de inventario no válido.')
        else:
            require(key == 'Biblioteca.local.m3u', 'Nombre de inventario no válido.')
        from quality import inventory_exclusions
        omitted = inventory_exclusions(self.idx,key)
        tracks = sorted((entry_path(posix.relpath(p, folder)) for p in self.idx.audio
                         if p not in omitted and (not parent or p.startswith(parent + '/'))), key=fold)
        require(tracks, 'No hay audio en esa carpeta. Se conserva el inventario existente.')
        return '#EXTM3U\n' + '\n'.join(tracks) + '\n'

    def merge(self, key, paths):
        require(isinstance(paths, list) and 2 <= len(set(paths)) <= 100, 'Selecciona de 2 a 100 listas distintas.')
        out, seen = ['#EXTM3U'], set()
        for p in paths:
            require(p != CAT and p in self.idx.lists, 'Origen no válido.')
            item = self.detail(p)
            lines = item['text'].split('\n')
            require(not item['custom'], 'Hay directivas especiales. Usa el editor manual.')
            for row in item['entries']:
                require(row['kind'] == 'ok', 'Solo se combinan listas de audio local sin rutas rotas o externas.')
                if row['target'] in seen:
                    continue
                seen.add(row['target'])
                if row['meta']:
                    out.append(lines[row['meta'] - 1])
                out.append(entry_path(posix.relpath(row['target'], posix.dirname(key) or '.')))
        require(seen, 'Las listas están vacías.')
        return '\n'.join(out) + '\n'

    def transform(self, key, doc, mode):
        entries, custom = self.idx.parse(key, doc)
        require(not custom, 'Hay directivas especiales. Usa el editor manual.')
        lines, drop = doc.text.split('\n'), set()
        for row in entries:
            i = row['line'] - 1
            if (mode == 'clean' and row['first']) or (mode == 'prune' and row['kind'] == 'missing'):
                drop.add(i)
                if row['meta']:
                    drop.add(row['meta'] - 1)
            if mode == 'fix' and row['fix']:
                kind, path, _ = self.idx.locate(key, row['fix'])
                require(kind == 'ok' and safe_path(self.idx.root, path).is_file(),
                        'Una pista ya no está disponible. Vuelve a analizar.')
                lines[i] = row['fix']
        return '\n'.join(s for i, s in enumerate(lines) if i not in drop)

    def plan(self, body):
        # El disco puede cambiar entre el análisis, la vista previa y el guardado.
        if body.get('mode') in ('inventory', 'prune', 'fix', 'merge'):
            fresh = Index(self.idx.root, self.idx.data, self.idx.aliases)
            fresh.walk()
            require(not fresh.incomplete, 'Hay errores de lectura. Revisa los permisos y vuelve a analizar.')
            return Changes(fresh, self.writable)._plan(body)
        return self._plan(body)

    def _plan(self, body):
        mode, key = body['mode'], body['path']
        require(mode in ('manual', 'create', 'clean', 'prune', 'fix', 'inventory', 'merge', 'restore', 'catalog', 'archive'),
                'Operación no válida.')
        require((mode == 'catalog') == (key == CAT) or mode == 'restore', 'Destino no permitido.')
        raw, doc = self.load(key)
        exists = raw is not None
        before = doc.rev if exists else ''
        if mode in ('create', 'merge'):
            require(not exists, 'Ese nombre ya existe. Elige otro.')
        elif mode not in ('catalog', 'inventory', 'restore'):
            require(exists, 'El archivo ya no existe.')
        if mode in ('manual', 'catalog', 'clean', 'fix', 'prune', 'archive'):
            require(body.get('rev') == before, 'La lista ha cambiado. Ábrela de nuevo.')
        if mode == 'restore':
            bid = body['id']
            require(isinstance(bid, str) and re.fullmatch(r'\d+-[a-f0-9]{16}', bid), 'Copia no válida.')
            meta = json.loads(read_regular(self.backups / (bid + '.json')))
            require(meta['path'] == key and meta['before'], 'Esta operación no tiene versión anterior.')
            if meta['mode']=='archive':
                require(not exists,'Ya hay otra lista en esa ubicación. Se conserva sin sobrescribir.')
            else:
                require(exists,'La lista ya no existe.')
            raw_new = read_regular(self.backups / (bid + '.bak'))
            require(digest(raw_new) == meta['before'], 'La copia de seguridad no está íntegra.')
            change = Document(raw_new).text
        elif mode=='archive':
            require(before and key in self.idx.lists and key!=CAT,'Selecciona una lista local.')
            change, raw_new = '', b''
        else:
            if mode in ('manual', 'catalog', 'create'):
                change = body['text'].replace('\r\n', '\n').replace('\r', '\n').removeprefix('\ufeff')
                if mode == 'catalog':
                    parse_catalog(change)
            elif mode == 'inventory':
                change = self.inventory(key)
            elif mode == 'merge':
                change = self.merge(key, body['paths'])
            else:
                change = self.transform(key, doc, mode)
            raw_new = doc.encode(change)
        require(len(raw_new) <= MAX_SIZE, 'La salida supera 8 MiB.')
        new_doc = Document(raw_new)
        if key != CAT:
            require(not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', change), 'Caracteres de control no permitidos.')
        sign = digest(json.dumps([key, mode, before, new_doc.rev], ensure_ascii=True).encode())
        a, b = Counter(doc.text.splitlines()), Counter(change.splitlines())
        result = dict(path=key, mode=mode, before=doc.text, after=change, exists=exists,
                      revision=before, sign=sign, changed=mode=='archive' or raw != raw_new,
                      removed=sum((a - b).values()), added=sum((b - a).values()),
                      canWrite=self.writable or key == CAT)
        if key != CAT:
            entries, _ = self.idx.parse(key, new_doc)
            result.update(entries=len(entries), missing=sum(e['kind'] == 'missing' for e in entries),
                          external=sum(e['kind'] in ('url', 'external') for e in entries),
                          repeated=sum(bool(e['first']) for e in entries))
        return result, raw, raw_new

    def apply(self, body, *, already_locked=False):
        with nullcontext() if already_locked else lock(self.idx.data):
            plan, raw, new = self.plan(body)
            require(plan['canWrite'], 'Solo lectura. Descarga el resultado o activa la escritura en Docker.')
            require(plan['changed'], 'No hay cambios que guardar.')
            require(body.get('sign') == plan['sign'], 'La vista previa ha caducado. Vuelve a revisar los cambios.')
            key = plan['path']
            dest = self.path(key)
            mode = (0o600 if key == CAT else 0o644)
            if plan['exists']:
                st = dest.lstat()
                require(st.st_nlink == 1, 'Lista con enlaces físicos. Exporta una copia independiente.')
                mode = stat.S_IMODE(st.st_mode) & 0o777
            bid = f'{time_ns()}-{secrets.token_hex(8)}'
            meta = dict(id=bid, time=stamp(), path=key, mode=plan['mode'], before=plan['revision'],
                        after=digest(new), removed=plan['removed'], added=plan['added'])
            if raw is not None:
                atomic(self.backups / (bid + '.bak'), raw)
            atomic(self.backups / (bid + '.json'), json.dumps(meta).encode())
            try:
                if plan['mode']=='archive':
                    require(body.get('confirmArchive') is True and dest.lstat().st_nlink==1 and
                            digest(read_regular(dest))==plan['revision'],'Confirma la retirada de la lista actual.')
                    require(digest(read_regular(self.backups / (bid+'.bak')))==plan['revision'],
                            'No se pudo verificar la copia de seguridad.')
                    dest.unlink()
                else:
                    atomic(dest, new, plan['revision'] if plan['exists'] else None, mode)
            except Exception:
                # Si el reemplazo ha pasado y solo falla fsync, conserva el historial.
                if not dest.exists() or digest(read_regular(dest)) != meta['after']:
                    (self.backups / (bid + '.json')).unlink(missing_ok=True)
                raise
            return meta
