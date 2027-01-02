"""Vistas previas efímeras para enlaces de Spotify. El cliente solo elige filas del servidor."""
import re
import secrets
import time

from downloads import track_id
from library import Index, require, safe_path, valid_rel
import sources


class DirectLink:
    def __init__(self,owner,body,idx):
        raw=body.get('url')
        self.url=sources.canonical(raw.strip() if isinstance(raw,str) else '')
        self.kind=self.url.split('/')[-2] if self.url else ''
        require(self.kind in ('track','album','playlist'),
                'Usa el enlace de Spotify de una canción, álbum o playlist.')
        self.single=self.kind=='track'
        self.folder=body.get('folder')
        self.validate(idx)
        self.owner=owner
        self.ref=secrets.token_urlsafe(24)
        self.expires=time.monotonic()+sources.metadata_timeout()+600
        self.error=''
        self.view=None
        self.songs=[]

    def validate(self,idx):
        f=self.folder
        require(valid_rel(f) and not re.search(r'[/|:*?"<>]',f) and f==f.strip()
                and not f.startswith(('.','#','-','$')) and f!='@eaDir'
                and len(f.encode())<=255,'Elige una carpeta de primer nivel con un nombre válido.')
        target=safe_path(idx.root,f)
        require(not target.exists() or target.is_dir(),'El destino ya es un archivo.')
        require(not idx.incomplete,'La lectura de la biblioteca ha sido incompleta.')

    def cached(self,idx,cancel):
        ident=self.url.rsplit('/',1)[1]
        for item,entries,_ in sources.records(idx,[]):
            require(not cancel.is_set(),'Cancelado.')
            if not entries:
                continue
            if self.single:
                song=next((x for x in entries if isinstance(x,dict) and track_id(x)==ident),None)
                if song:
                    return [song]
            elif item['url']==self.url and item['source']=='Consulta':
                return entries
        return None

    def prepare(self,idx,downloads,cancel):
        cached=self.cached(idx,cancel)
        songs=cached or sources.read_metadata(idx,self.url,cancel)
        require(not cancel.is_set(),'Cancelado.')
        require(songs and len(songs)<=10000,'Revisa el enlace. Se admiten entre 1 y 10.000 referencias.')
        if self.single:
            require(len(songs)==1 and isinstance(songs[0],dict) and
                    track_id(songs[0])==self.url.rsplit('/',1)[1],
                    'El identificador recibido no coincide con la canción solicitada.')
        self.songs=songs
        fresh=Index(idx.root,idx.data,idx.aliases)
        fresh.run()
        self.validate(fresh)
        result=downloads.snapshot(fresh,self)
        data=result['manifests'][0]
        require(not cancel.is_set(),'Cancelado.')
        rows=[{k:r[k] for k in ('id','key','status','trackId','source','canConfirm','reason')}
              for r in result['rows']]
        self.expires=time.monotonic()+600
        self.view=dict(ref=self.ref,kind=self.kind,folder=self.folder,cached=bool(cached),
                       total=data['total'],found=data['found'],unknown=data['unknown'],
                       review=data['review'],rows=rows,limit=downloads.config['limit'])

    def check(self,owner,ref):
        require(owner==self.owner and ref==self.ref and time.monotonic()<self.expires,
                'La vista previa ha caducado o ha cambiado. Vuelve a revisar el enlace.')
        require(not self.error,self.error)

    def selection(self,body):
        require(self.view and body.get('confirm') is True,'Confirma la selección de la vista previa.')
        ids=body.get('ids')
        require(isinstance(ids,list) and 0<len(ids)<=self.view['limit'] and
                all(isinstance(i,str) for i in ids) and len(ids)==len(set(ids)),
                'Revisa el número de pistas seleccionadas.')
        by_id={r['id']:r for r in self.view['rows']}
        require(all(i in by_id for i in ids),'La pista no pertenece a esta vista previa.')
        if body.get('own') is True:
            row=by_id[ids[0]]
            require(self.single and len(ids)==1 and row['canConfirm'],
                    'Solo se admite una confirmación puntual para el enlace de una canción propia o de dominio público.')
            return dict(own=True,id=row['id'],track=row['trackId'])
        require(all(by_id[i]['status'] in ('ready','failed') for i in ids),
                'Selecciona solo pistas con copia local o permiso permanente.')
        return dict(folder=self.folder,ids=ids)
