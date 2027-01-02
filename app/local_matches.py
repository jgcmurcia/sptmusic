"""Coincidencias adicionales para inventarios. No se usan para editar M3U ni para borrar audio."""
from collections import defaultdict
from contextlib import closing
import json
import posixpath
import re
import sqlite3

from library import fold


def normalized(value):
    return ' '.join(fold(value).split())


def file_part(value):
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', '-', value.strip())


def split_credits(value):
    return tuple(s for part in re.split(r',\s+|;|\s+(?:feat|ft)\.?\s+',normalized(value))
                 if (s := part.strip()))


def artists_of(song, primary):
    names = song.get('artists')
    if isinstance(names, list):
        names = [entry.get('name') if isinstance(entry,dict) else entry for entry in names]
        if names and all(isinstance(s,str) and s.strip() for s in names):
            names = tuple(normalized(file_part(s)) for s in names)
            if names[0] == normalized(primary):
                return names
    return split_credits(primary)


def filename_pairs(stem):
    # Probar el artista en cada extremo. El resto del título se mantiene íntegro.
    first, sep, title = stem.partition(' - ')
    if sep and first and title:
        yield title,first
    title, sep, last = stem.rpartition(' - ')
    if sep and last and title:
        yield title,last


def stored_tags(idx):
    db = idx.data/'descubrir.sqlite3'
    if db.is_symlink() or not db.is_file():
        return {}
    wanted = {sig for size,sig,_ in idx.audio.values() if size}
    known = {}
    try:
        with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro', uri=True, timeout=.25)) as con:
            for sig,raw in con.execute('SELECT sig,payload FROM tags'):
                if sig not in wanted:
                    continue
                try:
                    meta = json.loads(raw)
                except (ValueError,TypeError,RecursionError):
                    continue
                if isinstance(meta,dict) and all(isinstance(meta.get(k),str) and meta[k].strip()
                                                 for k in ('title','artist')):
                    known[sig] = file_part(meta['title']),file_part(meta['artist'])
    except (OSError, sqlite3.Error):
        # La caché es opcional, el análisis local debe funcionar sin ella.
        return {}
    return known


class LocalMatches:
    """Índice por carpeta, título completo e intérprete principal. Solo usa archivos con datos."""
    def __init__(self,idx):
        self.by_title = defaultdict(dict)
        tags = stored_tags(idx)
        for path,(size,sig,_) in idx.audio.items():
            if not size:
                continue
            folder,name = posixpath.split(path)
            stem = posixpath.splitext(name)[0]
            pairs = list(filename_pairs(stem))
            for title,artist in pairs:
                self.index(folder,title,artist,path,'Nombre')
            if sig in tags:
                title,artist = tags[sig]
                # Una etiqueta abreviada no debe convertir «Sol - Directo» en «Sol».
                if not pairs or any(normalized(t)==normalized(title) for t,_ in pairs):
                    self.index(folder,title,artist,path,'Etiquetas')

    def index(self,folder,title,artist,path,via):
        credits = split_credits(artist)
        if credits:
            key = folder,normalized(title),credits[0]
            previous = self.by_title[key].get(path)
            # Algunas etiquetas solo guardan el primer artista del nombre de archivo.
            if not previous or len(credits)>len(previous[0]):
                self.by_title[key][path] = credits,via

    def find(self,folder,title,credits):
        if not credits:
            return None
        candidates = self.by_title.get((folder,normalized(title),credits[0]))
        if not candidates:
            return None
        choices = {c for c,_ in candidates.values()}
        if len(credits)>1:
            if credits not in choices:
                return dict(review=True)
            selected = credits
        elif len(choices)==1:
            selected = next(iter(choices))
        else:
            return dict(review=True)
        paths = sorted(p for p,(c,_) in candidates.items() if c==selected)
        return dict(path=paths[0], via=candidates[paths[0]][1], copies=len(paths))

    def possible(self,path):
        folder,name = posixpath.split(path)
        return any(self.find(folder,title,split_credits(artist))
                   for title,artist in filename_pairs(posixpath.splitext(name)[0]))
