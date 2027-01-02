"""Estado local de spotDL y reintentos de material propio. Ninguna URL se toma de las M3U."""
from collections import Counter
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import tempfile
from threading import Event

from changes import lock
from library import Index, digest, fold, read_regular, require, safe_path, stamp, valid_rel
from schedule import Schedule
from library import audio_key, recording_key
from local_matches import LocalMatches, artists_of, file_part
from sources import records, save_metadata, process, metadata_timeout

TRACK = re.compile('[a-zA-Z0-9]{22}')
FMT = {'mp3','m4a','opus','ogg','flac','wav'}
DEFAULT = {'enabled': False, 'cron': '0 4 * * *', 'limit': 10, 'attempts': 3}
MAX_BYTES = 512 * 1024**2


def track_id(song):
    value = song.get('song_id') or song.get('id')
    if isinstance(value, str) and TRACK.fullmatch(value):
        return value
    m = re.fullmatch(r'(?:https://open\.spotify\.com/track/|spotify:track:)([a-zA-Z0-9]{22})(?:\?.*)?',
                     str(song.get('url', '')))
    return m[1] if m else ''


def song_parts(song):
    title = song.get('name') or song.get('title')
    artist = song.get('artist') or song.get('artists')
    if isinstance(artist, list):
        artist = artist[0] if artist else ''
    if isinstance(artist, dict):
        artist = artist.get('name')
    require(all(isinstance(x, str) and x.strip() for x in (title, artist)), 'Falta título o artista.')
    return file_part(title), file_part(artist)


def last_logs(data):
    # No devolver trazas sin filtrar, cabeceras ni URL potencialmente privadas.
    files = []
    for folder in ('logs','importados'):
        root = data/folder
        if root.is_symlink():
            continue
        for p in root.glob('*spotdl*.log'):
            try:
                if not p.is_symlink() and p.is_file():
                    files.append((p.stat().st_mtime_ns, p))
            except OSError:
                continue
    recent = []
    for ns, p in sorted(files, reverse=True)[:12]:
        try:
            with p.open('rb') as f:
                length = f.seek(0, 2)
                f.seek(max(0, length-262144))
                txt = re.sub(r'\x1b\[[0-9;]*m', '', f.read(262144).decode('utf-8','replace'))
            failed = sum(bool(re.search('error|failed|not found|no results', l, re.I)) for l in txt.splitlines())
            ok = len(re.findall(r'(?im)\bdownloaded\b', txt))
            skip = len(re.findall(r'(?im)\bskipping\b|already exists', txt))
            label = re.sub(r'^[0-9]{8}T[0-9]{6}_|_spotdl_.*$', '', p.stem)
            recent.append(dict(time=ns//10**9, name=label, errors=failed, done=ok,
                               skipped=skip, partial=length>262144))
        except OSError:
            continue
    return recent


def allowed(data):
    try:
        lines = read_regular(safe_path(data, 'permitidos.txt')).decode('utf-8-sig').splitlines()
        return {s.strip() for s in lines if TRACK.fullmatch(s.strip())}
    except (OSError, ValueError):
        return set()


def source(data, key):
    try:
        p = safe_path(data, 'entrada/'+key)
        if p.is_file() and 0 < p.stat().st_size <= MAX_BYTES:
            return p
    except (ValueError, OSError):
        pass
    return None


def inspect_library(idx, fmt, direct=None):
    """Solo cuentan como disponibles las pistas que existen y tienen contenido."""
    pending, manifests, warnings = {}, [], []
    local = LocalMatches(idx)
    def register(key, origin, song_id='', fix=''):
        if not valid_rel(key) or Path(key).suffix[1:].lower() not in FMT or len(Path(key).name.encode()) > 255:
            return
        rec = pending.setdefault(key, dict(key=key, origins=[], ids=set(), fix=fix))
        if fix and not rec['fix']:
            rec['fix'] = fix
        if origin not in rec['origins']:
            rec['origins'].append(origin)
        if song_id:
            rec['ids'].add(song_id)

    for row in idx.summary['missing']:
        alternatives=idx.recordings.get(audio_key(row['target'])) or local.possible(row['target'])
        register(row['target'], row['path'], fix=row['fix'] or ('Revisar copias' if alternatives else ''))
    items = records(idx,warnings) if direct is None else [
        (dict(folder=direct.folder),direct.songs,'Enlace puntual')]
    for item,entries,origin in items:
        folder=item['folder']
        found=invalid=review=0
        matches=[]
        for song in entries or []:
            try:
                require(isinstance(song,dict),'Entrada incorrecta.')
                name,artist=song_parts(song)
                title=name+' - '+artist
                key=folder+'/'+title+'.'+fmt
                if idx.recordings.get(recording_key(folder,title)):
                    found+=1
                elif match:=local.find(folder,name,artists_of(song,artist)):
                    if match.get('review'):
                        review+=1
                        register(key,origin,track_id(song),fix='Revisar créditos')
                    else:
                        found+=1
                        matches.append(dict(title=title,**match))
                        if key in pending and not pending[key]['fix']:
                            pending[key]['fix']='Revisar copias'
                elif len(Path(key).name.encode())<=255 and valid_rel(key):
                    register(key,origin,track_id(song))
                else:
                    invalid+=1
            except (ValueError,TypeError):
                invalid+=1
        manifests.append(dict(**item,total=len(entries) if entries is not None else None,
                              found=found,unknown=invalid,
                              matches=matches,review=review,
                              missing=len(entries)-found-invalid-review if entries is not None else None))
    if direct is not None:
        pending={k:v for k,v in pending.items() if 'Enlace puntual' in v['origins']}
    return pending, manifests, warnings


def publish(src, dest, cancel):
    """Copia en el mismo volumen. La publicación con enlace falla si ya existe el destino."""
    require(not src.is_symlink(), 'Origen enlazado.')
    with src.open('rb') as inp:
        st = os.fstat(inp.fileno())
        require(stat.S_ISREG(st.st_mode) and 0 < st.st_size <= MAX_BYTES, 'Archivo no válido o mayor de 512 MiB.')
        with tempfile.NamedTemporaryFile(dir=dest.parent, prefix='.spt-', delete=False) as tmp:
            name = Path(tmp.name)
            try:
                while block := inp.read(1024**2):
                    require(not cancel.is_set(), 'Cancelado.')
                    require(tmp.tell()+len(block) <= MAX_BYTES, 'Archivo demasiado grande.')
                    tmp.write(block)
                require(tmp.tell() == st.st_size and os.fstat(inp.fileno()).st_mtime_ns == st.st_mtime_ns,
                        'El archivo de origen cambió durante la copia.')
                tmp.flush()
                os.fchmod(tmp.fileno(), 0o644)
                os.fsync(tmp.fileno())
                require(not cancel.is_set(), 'Cancelado.')
                os.link(name, dest)
            finally:
                name.unlink(missing_ok=True)


def web_consent():
    return os.getenv('WEB_OWN_TRACKS','false').lower()=='true'


def run_authorized(data, tid, dest, cancel, timeout=600, *, once=None):
    """Solo IDs individuales de material propio o de dominio público autorizados en el servidor."""
    require(TRACK.fullmatch(tid) and (tid in allowed(data) or (web_consent() and once==tid)),
            'Pista no autorizada.')
    program = shutil.which('spotdl')
    require(program, 'Falta el motor spotDL.')
    fmt = dest.suffix[1:].lower()
    require(fmt in FMT, 'Formato no compatible.')
    with tempfile.TemporaryDirectory(dir=data, prefix='.trabajo-') as name:
        stage = Path(name)
        args = [program, 'download', 'https://open.spotify.com/track/'+tid,
                '--output', str(stage/'archivo.{output-ext}'), '--format', fmt,
                '--threads', '1', '--overwrite','skip']
        reason = process(args,stage,cancel,timeout)
        audio = [p for p in stage.glob('*.'+fmt) if p.is_file() and not p.is_symlink()]
        if len(audio)!=1:
            detail=reason if not audio and reason else 'Se esperaba uno. No se guardó audio.'
            raise ValueError(f'Se encontraron {len(audio)} archivos {fmt.upper()} en la carpeta temporal. '+detail)
        publish(audio[0], dest, cancel)


class Downloads:
    def __init__(self, data, writable):
        self.data, self.writable = data, writable
        self.tz = os.getenv('LOCAL_TZ','Europe/Madrid')
        self.fmt = os.getenv('SPOTDL_FORMAT','mp3')
        require(self.fmt in FMT, 'Formato de spotDL no admitido.')
        self.cancel = Event()
        self.current = None
        self.db = data/'descargas.sqlite3'
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY, config TEXT, slot TEXT);
                CREATE TABLE IF NOT EXISTS attempts(path TEXT PRIMARY KEY, tries INTEGER, message TEXT, at INTEGER);
                CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, at INTEGER, path TEXT, result TEXT,
                  origin TEXT, message TEXT);
            ''')
            db.execute("INSERT OR IGNORE INTO settings VALUES(1,?,'')", (json.dumps(DEFAULT),))
            self.config = json.loads(db.execute('SELECT config FROM settings').fetchone()[0])
        self.schedule = Schedule(self.config['cron'],self.tz)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.db, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def configure(self, body):
        cfg = {k: body[k] for k in DEFAULT}
        require(isinstance(cfg['enabled'],bool), 'Estado no válido.')
        require(type(cfg['attempts']) is int and 1 <= cfg['attempts'] <= 10, 'Usa de 1 a 10 intentos.')
        require(type(cfg['limit']) is int and 1 <= cfg['limit'] <= 50, 'Usa de 1 a 50 pistas por lote.')
        require(not cfg['enabled'] or self.writable, 'Activa la escritura para programar reintentos.')
        schedule = Schedule(cfg['cron'], self.tz)
        schedule.next_time(stamp()//60)
        with self.connect() as db:
            db.execute('UPDATE settings SET config=?', (json.dumps(cfg),))
        self.config, self.schedule = cfg, schedule
        return cfg

    def claim(self, now):
        if not self.writable or not self.config['enabled']:
            return False
        slot = self.schedule.slot(now)
        if not slot:
            return False
        with self.connect() as db:
            return bool(db.execute('UPDATE settings SET slot=? WHERE slot<?',(slot, slot)).rowcount)

    def snapshot(self, idx, direct=None):
        pending, manifests, warnings = inspect_library(idx, self.fmt, direct)
        permitted = allowed(self.data)
        engine = bool(shutil.which('spotdl'))
        with self.connect() as db:
            tries = {x['path']: dict(x) for x in db.execute('SELECT * FROM attempts')}
            events = [dict(x) for x in db.execute('SELECT * FROM events ORDER BY id DESC LIMIT 100')]
        rows = []
        for key, rec in pending.items():
            ids = rec.pop('ids')
            tid = next(iter(ids)) if len(ids) == 1 else ''
            local = source(self.data, key)
            last = tries.get(key, {})
            reason, kind = '', ''
            if rec['fix']=='Revisar créditos':
                reason='Hay distintas colaboraciones con este título. Comprueba los intérpretes de la carpeta.'
            elif rec['fix']:
                reason = 'Revisa las copias de la carpeta' if rec['fix']=='Revisar copias' else 'Revisa la ruta sugerida'
            elif key in idx.audio:
                reason = 'Existe un archivo vacío'
            elif local:
                kind = 'local'
            elif len(ids)>1:
                reason = 'Coinciden varios identificadores'
            elif not tid or tid not in permitted:
                reason = 'Sin origen autorizado'
            elif not engine:
                reason = 'Falta instalar spotDL'
            else:
                kind = 'spotDL'
            if not reason and not self.writable:
                reason = 'Solo lectura'
            attempts = last.get('tries',0)
            status = 'blocked' if reason else ('stopped' if attempts >= self.config['attempts']
                     else 'failed' if attempts else 'ready')
            can_confirm=bool(tid and self.writable and engine and web_consent() and reason=='Sin origen autorizado')
            if direct is not None and not direct.single:
                can_confirm=False
            rows.append(dict(**rec, id=digest(json.dumps([key,tid,kind]).encode()), trackId=tid, source=kind, status=status,canConfirm=can_confirm,
                             attempts=attempts, at=last.get('at',0), lastError=last.get('message',''),
                             reason=reason or last.get('message','')))
        rows.sort(key=lambda x:(x['at'],fold(x['key'])))
        return dict(rows=rows, manifests=manifests, warnings=warnings, logs=last_logs(self.data),webConsent=web_consent(),
                    events=events, metadataTimeout=metadata_timeout(), config=self.config, zone=self.tz, engine=engine,
                    counts=dict(Counter(r['status'] for r in rows)),
                    next=self.schedule.next_time(stamp()//60) if self.config['enabled'] and self.writable else 0)

    def refresh(self,idx,folder,url,cancel=None):
        token=self.cancel if cancel is None else cancel
        try:
            require(not token.is_set(),'Cancelado.')
            count=save_metadata(idx,folder,url,token)
            self.record(folder,'inventory','manual',f'Inventario actualizado · {count} pistas')
            return count
        except (ValueError,OSError) as exc:
            message=str(exc) if isinstance(exc,ValueError) else 'Comprueba la lectura y la escritura de los datos.'
            result='cancel' if token.is_set() else 'notice'
            self.record(folder,result,'manual',message+' Se mantiene la referencia local si existe.')
            raise ValueError(message) from exc

    def record(self, key, result, origin, message):
        with self.connect() as db:
            if result == 'error':
                db.execute('INSERT INTO attempts VALUES(?,1,?,?) ON CONFLICT(path) DO UPDATE SET '
                           'tries=tries+1,message=excluded.message,at=excluded.at',(key,message,stamp()))
            if result == 'ok':
                db.execute('DELETE FROM attempts WHERE path=?',(key,))
            db.execute('INSERT INTO events(at,path,result,origin,message) VALUES(?,?,?,?,?)',
                       (stamp(),key,result,origin,message))
            db.execute('DELETE FROM events WHERE id <= (SELECT max(id) FROM events)-1000')

    def batch(self, idx, origin, selected, report, *, direct=None):
        stats = dict(ok=0,error=0,cancel=0)
        require(self.writable,'Música en solo lectura.')
        with lock(self.data):
            # Resolver de nuevo para no reutilizar datos anteriores a un cambio en el disco.
            fresh = Index(idx.root,idx.data,idx.aliases)
            fresh.run()
            require(not fresh.incomplete, 'La lectura de la biblioteca ha sido incompleta.')
            if direct is not None:
                require(origin=='manual' and isinstance(selected,dict),'El enlace solo admite una selección manual.')
                direct.validate(fresh)
            rows = self.snapshot(fresh,direct)['rows']
            limit=self.config['limit']
            once=None
            if isinstance(selected,dict):
                require(origin=='manual','Solo se admite una selección manual.')
                if selected.get('own') is True:
                    once=selected.get('track')
                    batch=[r for r in rows if r['canConfirm'] and r['id']==selected.get('id')
                           and r['trackId']==once]
                    require(len(batch)==1,'El identificador ha cambiado o la pista ya no es elegible.')
                else:
                    folder=selected.get('folder')
                    ids=selected.get('ids')
                    require(valid_rel(folder) and '/' not in folder and isinstance(ids,list) and
                            0<len(ids)<=limit and all(isinstance(s,str) for s in ids) and len(ids)==len(set(ids)),
                            'La selección de la carpeta no es válida.')
                    batch=[r for r in rows if r['id'] in ids and r['key'].startswith(folder+'/')
                           and r['status'] in ('ready','failed')]
                    require(len(batch)==len(ids),'Ha cambiado la selección. Actualiza la cola.')
            else:
                batch=[r for r in rows if (selected is None and r['status'] in ('ready','failed')) or
                       (selected==r['id'] and r['status']!='blocked')][:limit]
                if selected is not None:
                    require(batch,'La pista ya no está disponible para reintentar. Actualiza la cola.')
            if not batch:
                self.record('', 'idle', origin, 'No hay pendientes con origen disponible.')
            try:
                for i, row in enumerate(batch,1):
                    if self.cancel.is_set():
                        break
                    key = row['key']
                    self.current = key
                    report('Recuperando pistas', i, len(batch))
                    try:
                        dest = safe_path(idx.root, key)
                        require(not dest.exists(), 'Ya existe en disco.')
                        dest.parent.mkdir(parents=True,exist_ok=True)
                        dest = safe_path(idx.root, key)
                        if row['source']=='local':
                            src = source(self.data, key)
                            require(src, 'El origen ya no está disponible.')
                            publish(src, dest, self.cancel)
                        else:
                            run_authorized(self.data, row['trackId'], dest, self.cancel, once=once)
                        stats['ok'] += 1
                        self.record(key,'ok',origin,'Recuperada desde '+(row['source'] or 'spotDL'))
                    except (ValueError, OSError) as exc:
                        msg = str(exc) if isinstance(exc, ValueError) else (exc.strerror or 'Error de archivo.')
                        result = 'cancel' if self.cancel.is_set() else 'error'
                        stats[result] += 1
                        self.record(key,result,origin,msg)
            finally:
                self.current = None
        return stats
