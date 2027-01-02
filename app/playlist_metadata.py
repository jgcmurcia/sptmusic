"""Consulta paginada de títulos en el entorno aislado de spotDL 4.6."""
from argparse import Namespace
import json
from pathlib import Path
import re
import sys


def client():
    # Separar el motor del servidor web. No se inicializan descargadores de audio ni de letras.
    from spotdl.utils.config import create_settings
    from spotdl.utils.spotify import SpotifyClient
    options,_,_=create_settings(Namespace(config=False,max_retries=2))
    return SpotifyClient.init(**options)


def minimal(item):
    if not isinstance(item,dict):
        return {}
    track=item.get('track') or item.get('item')
    if not isinstance(track,dict) or track.get('type','track')!='track' or track.get('is_local'):
        return {}
    artists=track.get('artists')
    if not isinstance(artists,list) or not artists or not isinstance(artists[0],dict):
        return {}
    artist=artists[0].get('name')
    title=track.get('name')
    if not all(isinstance(s,str) and s.strip() for s in (artist,title)):
        return {}
    row=dict(name=title,artist=artist)
    if len(artists)>1:
        names=[a.get('name') for a in artists if isinstance(a,dict)]
        if len(names)==len(artists) and all(isinstance(n,str) and n.strip() for n in names):
            row['artists']=names
    ident=track.get('id')
    if isinstance(ident,str) and re.fullmatch('[a-zA-Z0-9]{22}',ident):
        row['song_id']=ident
    return row


def collect(api,url):
    kind=url.split('/')[-2]
    if kind=='track':
        return [minimal({'track':api.track(url)})]
    page=api.album_tracks(url) if kind=='album' else api.playlist_items(url)
    rows=[]
    seen=set()
    total=None
    while True:
        if not isinstance(page,dict) or not isinstance(page.get('items'),list):
            raise ValueError('incomplete_inventory')
        size=page.get('total')
        if type(size) is int and size>=0:
            if total is not None and total!=size:
                raise ValueError('incomplete_inventory')
            total=size
        rows.extend(minimal({'track':item} if kind=='album' else item) for item in page['items'])
        cursor=page.get('next')
        if not cursor:
            if total is not None and len(rows)!=total:
                raise ValueError('incomplete_inventory')
            return rows
        if not page['items'] or str(cursor) in seen or len(seen)>=1000:
            raise ValueError('incomplete_inventory')
        seen.add(str(cursor))
        page=api.next(page)


def main(url,output):
    if not re.fullmatch(r'https://open\.spotify\.com/(?:playlist|album|track)/[a-zA-Z0-9]{22}',url):
        raise ValueError('invalid_spotify_link')
    songs=collect(client(),url)
    with Path(output).open('x',encoding='utf-8') as file:
        json.dump(songs,file,ensure_ascii=False)


if __name__=='__main__':
    main(*sys.argv[1:])
