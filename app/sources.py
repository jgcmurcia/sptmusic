"""Referencias de una carpeta. Leer la biblioteca nunca inicia una consulta externa."""
from collections import Counter
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time

from changes import atomic, lock
from library import (Document, MAX_SIZE, digest, fold, parse_catalog, read_regular, require,
                     safe_path, stamp, valid_rel)

LINK=re.compile(r'https://open\.spotify\.com/(?:intl-[a-zA-Z]{2}/)?'
                r'(artist|album|playlist|track)/([A-Za-z0-9]{22})/?(?:[?#][^\s|]*)?')


def canonical(link):
    m=LINK.fullmatch(link) if isinstance(link,str) else None
    return 'https://open.spotify.com/'+m[1]+'/'+m[2] if m else ''


def cache(data,folder):
    return safe_path(data,'referencias/'+digest(folder.encode())+'.json')


def links(idx,warnings):
    found={}
    try:
        text=Document(read_regular(safe_path(idx.data,'playlists.txt'))).text
        for row in parse_catalog(text):
            url=canonical(row['url'])
            if url:
                found[row['folder']]=(url,'Catálogo')
    except FileNotFoundError:
        pass
    except (ValueError,OSError):
        warnings.append('Revisa el catálogo. Se usarán los enlaces válidos de las carpetas.')
    for folder in idx.folders:
        if folder=='.' or '/' in folder:
            continue
        try:
            p=safe_path(idx.root,folder+'/url.txt')
            require(p.lstat().st_size<=4096,'Enlace demasiado largo.')
            url=canonical(read_regular(p).decode('utf-8-sig').strip())
            require(url,'Enlace inválido.')
            if folder in found and found[folder][0]!=url:
                warnings.append(folder+' · El enlace del catálogo es distinto del de url.txt. Se usará el del catálogo.')
            else:
                found[folder]=(url,'url.txt')
        except FileNotFoundError:
            pass
        except (ValueError,OSError):
            warnings.append(folder+' · url.txt no contiene un enlace de Spotify compatible.')
    return found


def sync_files(data,warnings):
    active={}
    roots=[(data/'importados','Importado'),(data/'sync','Sincronización')]
    legacy=os.getenv('LEGACY_SYNC')
    if legacy:
        roots.insert(0,(Path(legacy),'Anterior'))
    for root,label in roots:
        try:
            if root.is_symlink() or not root.is_dir():
                if label=='Anterior':
                    warnings.append('No se puede leer el directorio de sincronización anterior.')
                continue
            for p in root.iterdir():
                if p.suffix=='.spotdl' and not p.is_symlink() and p.is_file() and valid_rel(p.stem):
                    if label=='Importado' and p.stem in active and active[p.stem][0].stat().st_mtime_ns>p.stat().st_mtime_ns:
                        continue
                    active[p.stem]=(p,label)
        except OSError:
            warnings.append(label+' · Revisa los permisos de lectura.')
    return active


def parse_manifest(raw):
    obj=json.loads(raw.decode('utf-8-sig'))
    songs=obj.get('songs') if isinstance(obj,dict) else obj
    require(isinstance(songs,list),'Formato de referencia no válido.')
    query=obj.get('query') if isinstance(obj,dict) else None
    if isinstance(query,list) and len(query)==1:
        query=query[0]
    return songs,canonical(query)


def source_link(idx,folder):
    url=links(idx,[]).get(folder,('',))[0]
    if not url:
        match=sync_files(idx.data,[]).get(folder)
        if match:
            _,url=parse_manifest(read_regular(match[0]))
    return url


def records(idx,warnings):
    urls=links(idx,warnings)
    files=sync_files(idx.data,warnings)
    counts=Counter(p.split('/')[0] for p,(n,_,_) in idx.audio.items() if n and p.count('/')==1)
    lists={d['path'].split('/')[0]:d for d in idx.summary['docs'] if d['path'].count('/')==1}
    for folder in sorted(files.keys()|urls.keys()|lists.keys()|counts.keys(),key=fold):
        url,via=urls.get(folder,('',''))
        kind=url.split('/')[-2] if url else ''
        songs=None
        src='Local'
        origin=''
        at=0
        if folder in files:
            p,label=files[folder]
            try:
                songs,query=parse_manifest(read_regular(p))
                if query and not url:
                    url,via,kind=query,'.spotdl',query.split('/')[-2]
                at=int(p.stat().st_mtime)
                src,origin=label,p.name
            except (OSError,ValueError,RecursionError):
                songs=None
                warnings.append(p.name+' · No se pudo interpretar la sincronización.')
        if url:
            try:
                cached=json.loads(read_regular(cache(idx.data,folder)))
                if (isinstance(cached,dict) and cached.get('url')==url and
                        isinstance(cached.get('at'),int) and cached['at']>=at and
                        isinstance(cached.get('songs'),list) and cached['songs']):
                    songs,at=cached['songs'],cached['at']
                    src,origin='Consulta','Consulta · '+folder
            except FileNotFoundError:
                pass
            except (OSError,ValueError,RecursionError):
                warnings.append(folder+' · Se omitió una consulta guardada ilegible.')
        doc=lists.get(folder)
        yield dict(folder=folder,url=url,via=via,kind=kind,files=counts[folder],source=src,
                   emptyList=bool(doc and not doc['entries'] and not counts[folder]),time=at),songs,origin


def metadata_timeout():
    try:
        n=int(os.getenv('SPOTDL_METADATA_TIMEOUT','300'))
    except ValueError:
        return 300
    return n if 30<=n<=1800 else 300


def metadata_command(program,url,out):
    if program=='/opt/motor/bin/spotdl' and url.split('/')[-2] in ('playlist','album','track'):
        return ['/opt/motor/bin/python',str(Path(__file__).with_name('playlist_metadata.py')),url,str(out)]
    return [program,'save',url,'--save-file',str(out),'--threads','2','--max-retries','2','--lyrics']


def diagnostic(info):
    # Devolver categorías fijas. Los registros pueden incluir nombres, enlaces o credenciales.
    info=info.lower()
    if b'incomplete_inventory' in info:
        return 'El proveedor devolvió un inventario incompleto. Vuelve a consultarlo más tarde.'
    if re.search(rb'\b429\b|rate limit|too many requests',info):
        return 'Límite de solicitudes (429). Espera antes de volver a consultar.'
    if re.search(rb'\b(401|403)\b|unauthorized|forbidden|private playlist',info):
        return 'Acceso denegado. Revisa la disponibilidad del enlace.'
    if re.search(rb'\b404\b',info):
        return 'El servidor devolvió un error 404.'
    if re.search(rb'no results|no matches|no matching (?:songs|tracks)|could not find a match',info):
        return 'La búsqueda no devolvió resultados.'
    if re.search(rb'filenotfounderror|file not found|no such file or directory',info):
        return 'El proceso no encontró un archivo o programa necesario.'
    if b'permission denied' in info:
        return 'El proceso no tiene permisos de acceso a un archivo o carpeta.'
    if re.search(rb'timeout|timed out|connectionerror|connection refused|name resolution|clientconnectorerror|gaierror',info):
        return 'Revisa la conexión y el DNS del contenedor.'
    return ''


def process(args,stage,cancel,timeout):
    require(not cancel.is_set(),'Cancelado.')
    with tempfile.TemporaryFile(dir=stage) as logs:
        with subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=logs,stderr=logs,
                              cwd=stage,start_new_session=True) as proc:
            deadline=time.monotonic()+timeout
            rc=None
            try:
                while not cancel.is_set():
                    left=deadline-time.monotonic()
                    if left<=0:
                        break
                    try:
                        rc=proc.wait(timeout=min(1,left))
                        break
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                if proc.poll() is None:
                    try:
                        os.killpg(proc.pid,signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.wait()
        require(not cancel.is_set(),'Cancelado.')
        logs.seek(max(0,logs.tell()-32768))
        reason=diagnostic(logs.read())
        if rc is None:
            raise ValueError(f'spotDL superó el tiempo de espera ({timeout} s). '+(reason or 'No indicó la causa.'))
        require(rc==0,reason or f'spotDL terminó con código {rc}.')
        return reason



def read_metadata(idx,url,cancel):
    require(url and canonical(url)==url,'Enlace de Spotify no válido.')
    program=shutil.which('spotdl')
    require(program,'Falta el motor spotDL.')
    with tempfile.TemporaryDirectory(dir=idx.data,prefix='.consulta-') as name:
        stage=Path(name)
        out=stage/'inventario.spotdl'
        reason=process(metadata_command(program,url,out),stage,cancel,metadata_timeout())
        require(out.is_file() and not out.is_symlink(),reason or 'spotDL no generó el inventario.')
        try:
            songs,_=parse_manifest(read_regular(out))
        except (ValueError,RecursionError) as e:
            raise ValueError('spotDL devolvió un inventario ilegible. Se mantiene la referencia anterior.') from e
        require(songs and any(isinstance(s,dict) and (s.get('name') or s.get('title')) and
                              (s.get('artist') or s.get('artists')) for s in songs),
                reason or 'No se recibió ninguna pista. Se mantiene la referencia anterior.')
        fields=('name','title','artist','artists','song_id','id','url')
        songs=[{k:s[k] for k in fields if k in s} if isinstance(s,dict) else {} for s in songs]
        return songs


def save_metadata(idx,folder,url,cancel):
    require(isinstance(folder,str) and valid_rel(folder) and '/' not in folder and
            url and canonical(url)==url and source_link(idx,folder)==url,
            'Enlace de carpeta no válido o modificado. Actualiza la biblioteca.')
    songs=read_metadata(idx,url,cancel)
    new=json.dumps(dict(at=stamp(),url=url,songs=songs),ensure_ascii=False).encode()
    require(len(new)<=MAX_SIZE,'El inventario supera 8 MiB.')
    with lock(idx.data):
        require(not cancel.is_set(),'Cancelado.')
        require(source_link(idx,folder)==url,'El origen ha cambiado. Repite la consulta.')
        path=cache(idx.data,folder)
        path.parent.mkdir(mode=0o700,exist_ok=True)
        atomic(path,new,digest(read_regular(path)) if path.exists() else None)
        return len(songs)
