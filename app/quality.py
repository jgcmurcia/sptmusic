"""Revisión de copias, planes de edición y papelera por lote."""
import base64
import json
import math
import os
import posixpath as posix
import re
import secrets
import sqlite3
import stat
import subprocess
import zlib
from collections import defaultdict, Counter
from contextlib import closing, contextmanager

from acoustic import FORMATS, similarity, MIN_SIMILARITY
from changes import atomic, lock
from library import (Document, Index, MAX_SIZE, digest, entry_path, fold, read_regular,
                     require, safe_path, signature, stamp, recording_key)

TRASH = '.sptmusic-trash'
UNKNOWN = dict(codec='',seconds=0,rate=0,bits=0,hz=0,channels=0)


@contextmanager
def database(data):
    with closing(sqlite3.connect(data/'calidad.sqlite3',timeout=10)) as db:
        db.executescript('''
          CREATE TABLE IF NOT EXISTS meta(sig TEXT PRIMARY KEY, info TEXT);
          CREATE TABLE IF NOT EXISTS batches(id TEXT PRIMARY KEY, at INTEGER, state TEXT, summary TEXT, payload BLOB);
          CREATE TABLE IF NOT EXISTS rules(playlist TEXT, path TEXT, winner TEXT, sig TEXT, kept TEXT,
            PRIMARY KEY(playlist,path));
        ''')
        with db:
            yield db


def inventory_exclusions(index,key):
    if not (index.data/'calidad.sqlite3').exists():
        return set()
    with database(index.data) as db:
        pairs = db.execute('SELECT path,winner,sig,kept FROM rules WHERE playlist=?',(key,))
        return {p for p,w,a,b in pairs if p in index.audio and w in index.audio
                and index.audio[p][1]==a and index.audio[w][1]==b}


def inspect_audio(index,path):
    size,sig,_ = index.audio[path]
    if not size:
        return UNKNOWN
    fd = os.open(safe_path(index.root,path), os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb'):
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and signature(info)==sig,'Vuelve a analizar la biblioteca.')
        try:
            output = subprocess.run(['nice','-n','10','ffprobe','-v','error','-protocol_whitelist','file',
                '-format_whitelist',FORMATS,'-threads','1','-select_streams','a:0','-show_entries',
                'format=duration,bit_rate:stream=codec_name,bit_rate,sample_rate,channels,bits_per_raw_sample,bits_per_sample',
                '-of','json',f'/proc/self/fd/{fd}'],pass_fds=(fd,),capture_output=True,timeout=12,check=True)
            data = json.loads(output.stdout)
            a,fmt = data['streams'][0], data['format']
            seconds = float(fmt['duration'])
            if not math.isfinite(seconds) or seconds<=0:
                return UNKNOWN
            return dict(codec=a['codec_name'],seconds=round(seconds,2),
                        rate=round(int(a.get('bit_rate') or fmt.get('bit_rate') or size*8/seconds)/1000),
                        bits=int(a.get('bits_per_raw_sample') or a.get('bits_per_sample') or 0),
                        hz=int(a.get('sample_rate') or 0), channels=int(a.get('channels') or 0))
        except (ValueError,TypeError,KeyError,IndexError,subprocess.SubprocessError,OverflowError):
            return UNKNOWN


def rank(item):
    codec = item['codec']
    lossless = codec in ('flac','alac','ape') or codec.startswith('pcm_')
    return (bool(codec),lossless,codec=='flac',item['bits'] if lossless else item['rate'],item['hz'],item['channels'])


def stem(path):
    return posix.splitext(posix.basename(path))[0]


def original(path):
    return re.sub(r' \([1-9]\d{0,2}\)$','',stem(path))


def groupkey(path):
    return recording_key(posix.dirname(path),original(path))


def group_id(paths,index):
    return digest(json.dumps([(p,index.audio[p][1]) for p in paths]).encode())


def scope_groups(index,scope):
    require(isinstance(scope,dict),'Ámbito no válido.')
    key = scope.get('list','')
    folder = scope.get('folder','')
    require(isinstance(key,str) and isinstance(folder,str) and not (key and folder),'Ámbito no válido.')
    counts = Counter()
    rev = ''
    if key:
        require(key in index.lists,'La lista ya no existe.')
        doc = Document(read_regular(safe_path(index.root,key)))
        entries,custom = index.parse(key,doc)
        require(not custom,'Esta lista contiene directivas especiales.')
        counts.update(e['target'] for e in entries if e['kind']=='ok')
        rev = doc.rev
    else:
        require(not folder or folder in index.folders,'Carpeta no encontrada.')
        counts.update(p for p in index.audio if not folder or (posix.dirname(p) or '.')==folder)
    by_name = defaultdict(list)
    for p in sorted(counts):
        by_name[groupkey(p)].append(p)
    if key:
        # Una lista con solo el MP3 puede aprovechar un FLAC vecino aunque no esté en la M3U.
        # Una decisión anterior de conservar el MP3 tiene prioridad mientras sigan los mismos archivos.
        excluded=inventory_exclusions(index,key)
        for path in index.audio:
            if not path.lower().endswith('.flac') or path in excluded:
                continue
            pair=groupkey(path)
            if pair in by_name and path not in counts:
                paths=by_name[pair]
                if any(p.lower().endswith('.mp3') for p in paths) and not any(
                        p.lower().endswith('.flac') and p in counts for p in paths):
                    paths.append(path)
    groups = {}
    for pair,paths in sorted(by_name.items(),key=lambda g:(g[0][0],min(fold(original(p)) for p in g[1]))):
        if len(paths)<2 and counts[paths[0]]<2:
            continue
        # Dos títulos numerados se consideran independientes si falta el original sin número.
        if not any(stem(p)==original(p) for p in paths):
            continue
        paths.sort()
        groups[group_id(paths,index)] = paths
    return groups,counts,rev


def evidence(index,db,paths):
    # Compara las huellas ya extraídas. No obliga a decodificar la biblioteca al abrir una lista.
    if len(paths)==1:
        return 'repeat'
    sigs = [index.audio[p][1] for p in paths]
    raw = [db.execute('SELECT duration, raw FROM prints WHERE sig=?',(sig,)).fetchone() for sig in sigs]
    if all(raw):
        return 'sound' if all(abs(a[0]-raw[0][0])<=3 and similarity(a[1],raw[0][1])>=MIN_SIMILARITY
                              for a in raw[1:]) else 'different'
    return 'name'


def describe(index,scope,offset=0):
    groups,counts,rev = scope_groups(index,scope)
    require(type(offset)==int and 0<=offset<=len(groups),'Página fuera de rango.')
    rows = []
    exact = {p:r['sha'] for r in index.summary.get('copies',[]) for p in r['paths']}
    from acoustic import Acoustic
    with database(index.data) as db, closing(sqlite3.connect(Acoustic(index.data).path)) as sound:
        for ident,paths in list(groups.items())[offset:offset+12]:
            items=[]
            for path in paths:
                size,sig,_=index.audio[path]
                cached=db.execute('SELECT info FROM meta WHERE sig=?',(sig,)).fetchone()
                if cached:
                    meta=json.loads(cached[0])
                else:
                    meta=inspect_audio(index,path)
                    if meta['codec']:
                        db.execute('INSERT OR REPLACE INTO meta VALUES(?,?)',(sig,json.dumps(meta)))
                refs=counts[path] if scope.get('list') else len(index.refs.get(path,()))
                items.append(dict(path=path,size=size,count=counts[path],refs=refs,**meta))
            items.sort(key=rank, reverse=True)
            seconds=[r['seconds'] for r in items]
            if len(paths)>1 and paths[0] in exact and all(exact.get(p)==exact[paths[0]] for p in paths):
                proof='exact'
            else:
                proof=evidence(index,sound,paths)
            if min(seconds)<=0:
                proof='unknown'
            elif max(seconds)-min(seconds)>3:
                proof='different'
            title=original(items[0]['path'])
            inverted=len({fold(original(p)) for p in paths})>1
            rows.append(dict(id=ident,items=items,title=title,proof=proof,inverted=inverted,
                             manual=proof=='different' and max(seconds)-min(seconds)>3))
    return dict(total=len(groups),rows=rows,rev=rev,offset=offset)


def rewrite(index,key,doc,choices,disk,durations=None):
    entries,custom=index.parse(key,doc)
    hits=defaultdict(list)
    for row in entries:
        if row['kind']=='ok' and row['target'] in choices:
            hits[choices[row['target']]].append(row)
    lines=doc.text.split('\n')
    drop=set()
    used={}
    updated=0
    affected=set()
    for winner,rows in hits.items():
        if len(rows)==1 and rows[0]['target']==winner:
            continue
        require(not custom, f'{key} contiene directivas especiales. Revisa la lista manualmente.')
        affected.add(winner)
        first=rows[0]
        if first['target']!=winner:
            new=next((r['raw'] for r in rows if r['target']==winner),None)
            lines[first['line']-1]=new or entry_path(posix.relpath(winner,posix.dirname(key) or '.'))
            updated+=1
            if durations and first['meta']:
                i=first['meta']-1
                lines[i]=re.sub(r'(?i)^(\s*#EXTINF:\s*)-?\d+(?:\.\d+)?(?=\s*,)',
                                lambda m:m[1]+str(round(durations[winner])),lines[i])
        for r in rows[1:]:
            drop.add(r['line']-1)
            if r['meta']:
                drop.add(r['meta']-1)
        for r in rows:
            if r['target']!=winner:
                used[r['target']]=winner
    text='\n'.join(s for i,s in enumerate(lines) if i not in drop)
    return doc.encode(text), used, len([r for r in entries if r['line']-1 in drop]), updated, affected


def identity(path):
    st=path.lstat()
    require(stat.S_ISREG(st.st_mode),'Se esperaba un archivo normal.')
    return [st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns]


def fingerprint(path):
    return digest(read_regular(path))


def move(src,dst,expected):
    require(identity(src)==expected and src.lstat().st_nlink==1,'El audio ha cambiado o tiene enlaces físicos.')
    # El enlace nuevo debe existir antes de retirar la referencia anterior. Nunca sobrescribe.
    os.link(src,dst,follow_symlinks=False)
    require(identity(dst)==expected and identity(src)==expected,'Ha cambiado el audio durante el traslado.')
    src.unlink()


def old_rules(db,key):
    return db.execute('SELECT path,winner,sig,kept FROM rules WHERE playlist=?',(key,)).fetchall()


def candidates(index,body):
    scope=body['scope']
    groups,_,rev=scope_groups(index,scope)
    require(body.get('rev','')==rev,'La lista ha cambiado. Vuelve a abrir la comparación.')
    selection=body.get('selected')
    require(isinstance(selection,dict) and selection,'Selecciona al menos un grupo.')
    disk=body.get('disk') is True
    pairs={}
    for gid,keep in selection.items():
        require(gid in groups and keep in groups[gid],'Las copias han cambiado. Repite la búsqueda.')
        for name in groups[gid]:
            pairs[name]=keep
    return pairs,disk


def build(index,body):
    fresh=Index(index.root,index.data,index.aliases)
    fresh.walk()
    require(not fresh.incomplete,'Lectura incompleta. Revisa los permisos antes de limpiar.')
    pairs,disk=candidates(fresh,body)
    scope=body['scope']
    key=scope.get('list','')
    moves,plans=[],[]
    manual=body.get('manual')
    require(manual is None or (isinstance(manual,str) and list(body['selected'])==[manual]),
            'Las duraciones distintas requieren una decisión individual.')
    active=set()
    times={}
    changed_files=set()
    skipped=[]
    if disk:
        require(not fresh.warnings,'Hay avisos de lectura. Revisa la biblioteca antes de mover audio.')
    from acoustic import Acoustic
    with database(index.data) as db, closing(sqlite3.connect(Acoustic(index.data).path)) as sound:
        by_keep=defaultdict(list)
        for path,winner in pairs.items():
            by_keep[winner].append(path)
        exact={p:r['sha'] for r in index.summary.get('copies',[]) for p in r['paths']
               if p in fresh.audio and index.audio.get(p)==fresh.audio[p]}
        for winner,paths in by_keep.items():
            items=[]
            for path in paths:
                info=db.execute('SELECT info FROM meta WHERE sig=?',(fresh.audio[path][1],)).fetchone()
                require(info,'Faltan datos de audio. Abre otra vez la comparación.')
                items.append(json.loads(info[0]))
            durations=[i['seconds'] for i in items]
            require(min(durations)>0,'Falta información sobre la duración.')
            times[winner]=items[paths.index(winner)]['seconds']
            different=max(durations)-min(durations)>3
            if different:
                require(manual is not None,'Las duraciones no coinciden. Elige una copia de forma individual.')
            else:
                require(manual is None,'La revisión manual solo admite duraciones distintas.')
                proof=evidence(fresh,sound,paths)
                same=winner in exact and all(exact.get(p)==exact[winner] for p in paths)
                require(proof!='different' or same,'Huellas distintas. Revisa las versiones.')
                if disk and len(paths)>1:
                    require(same or proof=='sound','Primero ejecuta Duplicados → Huellas de audio o Verificar audio.')
        for path,winner in pairs.items():
            if disk and path!=winner:
                src=safe_path(fresh.root,path)
                require(src.lstat().st_nlink==1 and src.lstat().st_dev==fresh.root.stat().st_dev,
                        'No se mueven enlaces físicos ni archivos de otros volúmenes.')
                moves.append(dict(path=path,keep=winner,identity=identity(src)))
                active.add(winner)
        volume=0
        for playlist in sorted(fresh.lists if disk or not key else [key]):
            target=safe_path(fresh.root,playlist)
            try:
                raw=read_regular(target)
                doc=Document(raw)
                new,used,removed,updated,affected=rewrite(fresh,playlist,doc,pairs,disk,times)
            except (OSError,ValueError):
                if disk or key:
                    raise
                skipped.append(playlist)
                continue
            if (not used and not removed) or new==raw:
                continue
            require(target.lstat().st_nlink==1 and len(new)<=MAX_SIZE,'Lista demasiado grande o con enlaces físicos.')
            volume+=len(raw)
            require(volume<=64*1024*1024,'Divide los cambios en lotes más pequeños.')
            pref=[]
            changed_files.update(used)
            active.update(affected)
            if not disk:
                pref=[(p,w,fresh.audio[p][1],fresh.audio[w][1]) for p,w in used.items()]
            plans.append(dict(path=playlist,rev=doc.rev,after=digest(new),removed=removed,updates=updated,
                              mode=stat.S_IMODE(target.stat().st_mode)&0o777,raw=raw,new=new,
                              rules=pref,previous=old_rules(db,playlist) if pref else []))
    summary=dict(manual=manual,skipped=skipped,changedFiles=sorted(changed_files),
                 applied=[g for g,w in body['selected'].items() if w in active],
                 updates=sum(p['updates'] for p in plans),lists=[{k:p[k] for k in ('path','rev','after','removed','updates')} for p in plans],
                 files=moves,groups=len(body['selected']),disk=disk,removed=sum(p['removed'] for p in plans),
                 size=sum(m['identity'][2] for m in moves))
    summary['sign']=digest(json.dumps([summary,body['selected'],scope],sort_keys=True).encode())
    return summary,plans


def history(data):
    with database(data) as db:
        return [dict(id=i,at=t,state=s,**json.loads(info)) for i,t,s,info in db.execute(
            "SELECT id,at,state,summary FROM batches WHERE state!='cancelled' ORDER BY rowid DESC LIMIT 200")]


def trash_path(root,bid,number):
    require(re.fullmatch('[a-f0-9]{32}',bid),'Lote no válido.')
    return safe_path(root,f'{TRASH}/{bid}-{number}.bin')


def restore(index,bid,rollback=False):
    require(isinstance(bid,str) and re.fullmatch('[a-f0-9]{32}',bid),'Lote no válido.')
    with database(index.data) as db:
        row=db.execute('SELECT state,payload FROM batches WHERE id=?',(bid,)).fetchone()
        require(row and row[0] in ('saved','pending','restoring'),'Este lote ya no está disponible.')
        plan=json.loads(zlib.decompress(row[1]))
        partial=row[0]!='saved'
        for p in plan['lists']:
            current=fingerprint(safe_path(index.root,p['path']))
            require(current==p['after'] or (partial and current==p['rev']),
                    'Hay cambios posteriores en '+p['path']+'. Restaura primero los lotes más recientes.')
        for i,m in enumerate(plan['files']):
            src=trash_path(index.root,bid,i)
            target=safe_path(index.root,m['path'])
            require(not target.exists() or (partial and identity(target)==m['identity']),
                    'Ya hay un archivo en '+m['path']+'. Se conserva sin sobrescribir.')
            require((src.exists() and identity(src)==m['identity']) or
                    (partial and not src.exists() and target.exists()),'Falta una copia original en la papelera.')
        db.execute("UPDATE batches SET state='restoring' WHERE id=?",(bid,))
        db.commit()
        for i,m in enumerate(plan['files']):
            src=trash_path(index.root,bid,i)
            target=safe_path(index.root,m['path'])
            if src.exists():
                if target.exists() and identity(target)==identity(src)==m['identity']:
                    src.unlink()
                else:
                    move(src,target,m['identity'])
        for p in plan['lists']:
            dest=safe_path(index.root,p['path'])
            if fingerprint(dest)!=p['rev']:
                original=base64.b64decode(p['raw'])
                require(digest(original)==p['rev'],'Copia de lista dañada.')
                atomic(dest,original,p['after'],p['mode'])
            if p['rules']:
                db.execute('DELETE FROM rules WHERE playlist=?',(p['path'],))
                db.executemany('INSERT INTO rules VALUES(?,?,?,?,?)',[(p['path'],*r) for r in p['previous']])
        db.execute("UPDATE batches SET state=? WHERE id=?",('cancelled' if rollback else 'restored',bid))


def apply(index,body):
    with lock(index.data):
        if body.get('restore'):
            return restore(index,body['restore'])
        summary,plans=build(index,body)
        require(summary['sign']==body.get('sign'),'La vista previa ha cambiado. Vuelve a revisar la selección.')
        files=summary['files']
        require(plans or files,'La selección ya está al día. No se ha escrito ningún archivo.')
        require(not summary['manual'] or body.get('confirmDifferent') is True,
                'Confirma que has revisado las dos duraciones.')
        require(not files or body.get('confirmTrash') is True,'Confirma el traslado de los archivos.')
        if files:
            folder=safe_path(index.root,TRASH)
            folder.mkdir(mode=0o700,exist_ok=True)
            require(folder.is_dir() and not folder.is_symlink() and folder.stat().st_dev==index.root.stat().st_dev,
                    'No se puede utilizar la papelera en este volumen.')
        bid=secrets.token_hex(16)
        info=dict(lists=len(plans),files=len(files),size=summary['size'],groups=len(summary['applied']),
                  example=plans[0]['path'] if plans else files[0]['path'])
        changes=[p.pop('new') for p in plans]
        for p in plans:
            p['raw']=base64.b64encode(p['raw']).decode()
        payload=zlib.compress(json.dumps(dict(lists=plans,files=files)).encode(),1)
        with database(index.data) as db:
            db.execute("INSERT INTO batches VALUES(?,?,'pending',?,?)",(bid,stamp(),json.dumps(info),payload))
        try:
            with database(index.data) as db:
                for path in set(body['selected'].values()):
                    require(path in index.audio and signature(safe_path(index.root,path).lstat())==index.audio[path][1],
                            'La copia elegida ha cambiado.')
                for p,new in zip(plans,changes):
                    atomic(safe_path(index.root,p['path']),new,p['rev'],p['mode'])
                    db.executemany('DELETE FROM rules WHERE playlist=? AND path=?',
                                   [(p['path'],r[1]) for r in p['rules']])
                    db.executemany('INSERT OR REPLACE INTO rules VALUES(?,?,?,?,?)',
                                   [(p['path'],*r) for r in p['rules']])
                for i,m in enumerate(files):
                    winner=safe_path(index.root,m['keep'])
                    require(signature(winner.lstat())==index.audio[m['keep']][1],'La copia que se va a conservar ha cambiado.')
                    move(safe_path(index.root,m['path']),trash_path(index.root,bid,i),m['identity'])
                db.execute("UPDATE batches SET state='saved' WHERE id=?",(bid,))
        except Exception as exc:
            try:
                restore(index,bid,rollback=True)
            except Exception:
                raise ValueError('Operación interrumpida. Hay un lote pendiente en Duplicados → Papelera.') from exc
            raise
        return bid
