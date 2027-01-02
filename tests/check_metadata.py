"""Prueba sin red dentro del entorno real de spotDL que se distribuye con Docker."""
import json
from pathlib import Path
import tempfile
from unittest.mock import patch,Mock
from spotdl.utils.spotify import FreeSpotify,SpotifyClient
from spotdl.utils.arguments import create_parser
from spotdl.utils.config import create_settings
import playlist_metadata

url='https://open.spotify.com/playlist/'+'X'*22
assert callable(FreeSpotify.playlist_items)
args=create_parser().parse_args(['save',url,'--save-file','test.spotdl','--threads','2','--max-retries','2','--lyrics'])
assert create_settings(args)[1]['lyrics_providers']==[]
with tempfile.TemporaryDirectory() as stage:
    output=Path(stage)/'out.spotdl'
    api=Mock(spec=['playlist_items'])
    api.playlist_items.return_value={'total':409,'next':False,
        'items':[dict(track=dict(artists=[dict(name='Sur')],name='Sol',id=str(i).zfill(22))) for i in range(409)]}
    with patch('spotdl.utils.spotify.FreeSpotify',return_value=api):
        playlist_metadata.main(url,str(output))
    api.playlist_items.assert_called_once_with(url)
    saved=json.loads(output.read_text())
    assert len(saved)==409 and saved[0]['name']=='Sol'
print('Motor integrado · 409 referencias sin audio, sin letras y sin conexiones externas.')
assert callable(FreeSpotify.track) and callable(FreeSpotify.album_tracks)
for kind in ('album','track'):
    link=url.replace('/playlist/',f'/{kind}/')
    song={'id':'X'*22,'name':'Viento','artists':[{'name':'Sur'}]}
    api=Mock(spec=['album_tracks','track'])
    api.track.return_value=song
    api.album_tracks.return_value={'items':[song],'total':1,'next':None}
    # En el servidor cada enlace se consulta en un proceso nuevo con su propio cliente.
    with tempfile.TemporaryDirectory() as stage, patch.object(SpotifyClient,'_instance',None), \
            patch('spotdl.utils.spotify.FreeSpotify',return_value=api):
        output=Path(stage)/'out.spotdl'
        playlist_metadata.main(link,str(output))
        assert json.loads(output.read_text())==[dict(name='Viento',artist='Sur',song_id='X'*22)]
        getattr(api,'track' if kind=='track' else 'album_tracks').assert_called_once_with(link)
print('Enlaces de canción y álbum comprobados sin conexión.')
