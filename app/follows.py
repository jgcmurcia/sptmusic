"""Seguimiento opcional por nombre en MusicBrainz. No envía URL de Spotify ni pistas."""
import asyncio
from contextlib import closing
import json
import sqlite3

from discovery import DAY, clean
from library import digest, require, stamp


def artists(catalog):
    return {row['url'] for row in catalog['rows'] if row['kind']=='artist'}


class Follows:
    def __init__(self, discovery):
        self.discovery = discovery
        self.db = discovery.data/'seguimiento.sqlite3'
        self.gate = asyncio.Lock()
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS follow(
                url TEXT PRIMARY KEY, name TEXT NOT NULL, due INTEGER, last INTEGER,
                error TEXT, releases TEXT, seen TEXT)''')

    def reconcile(self,catalog):
        if catalog.get('error'):
            return
        current = artists(catalog)
        with closing(sqlite3.connect(self.db)) as db, db:
            obsolete = [(url,) for url, in db.execute('SELECT url FROM follow') if url not in current]
            db.executemany('DELETE FROM follow WHERE url=?',obsolete)

    def snapshot(self,catalog):
        current = artists(catalog)
        out = {}
        with closing(sqlite3.connect(self.db)) as db:
            for url,name,due,last,error,raw,seen in db.execute('SELECT * FROM follow ORDER BY due'):
                if url not in current:
                    continue
                history = set(json.loads(seen))
                results = [dict(x,new=x['url'] not in history) for x in json.loads(raw)]
                out[url] = dict(name=name,due=due,last=last,error=error,items=results,
                                unread=sum(x['new'] for x in results))
        return out

    async def check(self,url,name):
        source = self.discovery
        ident = digest(('news:'+name).encode())
        now = stamp()
        try:
            stored = source.cache(ident)
            if not stored:
                await source.lookup('news',ident,name,[],None,[])
                stored = source.cache(ident)
            require(stored,'No se han podido guardar las novedades.')
        except ValueError as exc:
            with closing(sqlite3.connect(self.db)) as db, db:
                db.execute('UPDATE follow SET due=?,error=? WHERE url=? AND name=?',
                           (now+3600,str(exc),url,name))
            return
        with closing(sqlite3.connect(self.db)) as db,db:
            db.execute("UPDATE follow SET due=?,last=?,error='',releases=? WHERE url=? AND name=?",
                       (stored['at']+DAY,stored['at'],json.dumps(stored['items']),url,name))

    async def request(self,catalog,body):
        action = body.get('action')
        url = body.get('url')
        require(isinstance(url,str) and url in artists(catalog) and catalog['rev']==body.get('rev'),
                'El artista ha cambiado. Actualiza el catálogo.')
        require(action in ('start','stop','check','seen'),'Operación de seguimiento no válida.')
        require(not self.gate.locked(),'Ya hay un seguimiento en curso. Espera un momento.')
        async with self.gate:
            current = self.snapshot(catalog).get(url)
            if action=='start':
                name = clean(body.get('name'))
                require(body.get('confirm') is True and name and name==body['name'] and
                        not any(c in name for c in ('\\','@','://','|','<','>')),
                        'Confirma un nombre de artista válido.')
                require(not current or name==current['name'],'Deja de seguir al artista antes de cambiar el nombre.')
                with closing(sqlite3.connect(self.db)) as db,db:
                    db.execute("INSERT OR IGNORE INTO follow VALUES(?,?,0,0,'','[]','[]')",(url,name))
                await self.check(url,name)
                return
            require(current,'El artista ya no está en seguimiento.')
            if action=='check':
                await self.check(url,current['name'])
                return
            with closing(sqlite3.connect(self.db)) as db,db:
                if action=='stop':
                    db.execute('DELETE FROM follow WHERE url=?',(url,))
                else:
                    require(body.get('last')==current['last'],'Revisa los lanzamientos nuevos antes de marcarlos.')
                    db.execute('UPDATE follow SET seen=? WHERE url=?',
                               (json.dumps([r['url'] for r in current['items']]),url))

    async def tick(self,catalog):
        if self.gate.locked() or self.discovery.remote.locked() or catalog.get('error'):
            return False
        async with self.gate:
            self.reconcile(catalog)
            for url,row in self.snapshot(catalog).items():
                if row['due']<=stamp():
                    await self.check(url,row['name'])
                    return True
        return False

    def due(self):
        with closing(sqlite3.connect(self.db)) as db:
            return db.execute('SELECT 1 FROM follow WHERE due<=? LIMIT 1',(stamp(),)).fetchone() is not None
