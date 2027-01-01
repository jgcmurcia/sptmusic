"""Verificación aislada del catálogo y los seguimientos."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from datetime import date

from aiohttp.test_utils import TestClient,TestServer
HERE=Path(__file__).resolve().parents[1]
APP=HERE/'app' if (HERE/'app/library.py').exists() else Path('/app')
sys.path.insert(0,str(APP))
from library import CAT,parse_catalog
from server import Service,make_app
from follows import Follows

URL='https://open.spotify.com/artist/AbcDe123'
CATALOG='Nombre local|https://open.spotify.com/intl-es/artist/AbcDe123?si=demo|Uno\n'


def sample():
    return {'release-groups':[{'id':'00000000-1111-2222-3333-444444444444',
        'artist-credit':[{'name':'Luz'}],'title':'Salida','first-release-date':date.today().isoformat()}]}


class Config(unittest.TestCase):
    def test_types_and_hosts(self):
        line='\n'*28+CATALOG
        item=parse_catalog(line)[0]
        self.assertEqual((item['kind'],item['url'],item['folder']),('artist',URL,'Uno'))
        for kind in ('album','track','playlist','artist'):
            pair=parse_catalog('A|'+URL.replace('artist',kind)+'\nB|'+URL.replace('artist',kind)+'/?si=demo')
            self.assertTrue(pair[1]['duplicate'])
            self.assertEqual(pair[0]['kind'],kind)
        for link in ['http://example.invalid/artist/Abc','https://open.spotify.com.evil.invalid/artist/Abc',
                     URL+'/otro',URL.replace('artist','show'),URL+'%2F',URL.replace('https','ftp')]:
            with self.assertRaises(ValueError):
                parse_catalog('X|'+link)

    def test_cli_mixed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data=root/'data'
            music=root/'music'
            data.mkdir()
            music.mkdir()
            path=data/'playlists.txt'
            path.write_text(CATALOG+'Disco|https://open.spotify.com/album/ID\nTema|https://open.spotify.com/track/ID\nLista|https://open.spotify.com/playlist/ABC\n')
            env=dict(os.environ,MUSIC_ROOT=str(music),STATE_ROOT=str(data),PLAYLIST_FILE=str(path),
                     REQUIRE_MOUNTPOINT='',MUSIC_READ_ONLY='true')
            out=subprocess.check_output(['bash',str(APP/'spotify_manager_v2.sh'),'--list'],env=env,text=True)
            self.assertEqual(out.count(' -> '),4)


class Following(unittest.IsolatedAsyncioTestCase):
    async def test_follow_and_stop(self):
        with tempfile.TemporaryDirectory() as base:
            data=Path(base)/'data'
            music=Path(base)/'music'
            data.mkdir()
            music.mkdir()
            (data/'playlists.txt').write_text(CATALOG)
            svc=Service(music,data,'dummy-test-password',[],False)
            async with TestClient(TestServer(make_app(svc))) as c:
                await svc.task
                h={'X-Compas':'1'}
                async def post(payload):
                    return await c.post('/api/follow',json=payload,headers=h)
                catalog=svc.snapshot()['catalog']
                body=dict(action='start',name='Luz',url=URL,rev=catalog['rev'],confirm=True)
                self.assertEqual((await post(body)).status,401)
                self.assertEqual((await c.post('/api/login',headers=h,json={'password':'dummy-test-password'})).status,200)
                with patch('discovery.fetch',return_value=sample()) as network:
                    for alt in [{'confirm':False},{'url':URL+'x'},{'rev':'old'},{'name':'https://example.invalid'}]:
                        self.assertEqual((await post({**body,**alt})).status,400)
                    network.assert_not_awaited()
                    self.assertFalse(await svc.follow.tick(catalog))
                    self.assertEqual((await post(body)).status,200)
                    watch=Follows(svc.discovery).snapshot(catalog)[URL]
                    self.assertEqual(watch['unread'],1)
                    self.assertEqual(watch['items'][0]['title'],'Salida')
                    self.assertEqual((await post(dict(body,action='check'))).status,200)
                    self.assertEqual((await post(dict(body,action='seen',last=watch['last']))).status,200)
                    self.assertEqual(svc.snapshot()['follows'][URL]['unread'],0)
                    self.assertFalse(await svc.follow.tick(catalog))
                    self.assertEqual((await post(dict(body,action='stop'))).status,200)
                    self.assertFalse(svc.snapshot()['follows'])
                    self.assertEqual((await post(body)).status,200)
                    network.assert_awaited_once()
                    self.assertEqual(network.await_args.args[0:2],('news','Luz'))
                    self.assertNotIn(URL,str(network.await_args))
                change=dict(mode='catalog',path=CAT,rev=catalog['rev'],text='')
                change['sign']=svc.editor().plan(change)[0]['sign']
                svc.start(change=change)
                await svc.task
                self.assertFalse(svc.follow.snapshot(catalog))

    async def test_new_release_and_failure(self):
        from discovery import Discovery
        with tempfile.TemporaryDirectory() as temp:
            d=Discovery(Path(temp))
            f=Follows(d)
            cat=dict(rows=parse_catalog(CATALOG),rev='x')
            with patch('discovery.fetch',return_value={'release-groups':[]}):
                await f.request(cat,dict(url=URL,action='start',rev='x',name='Luz',confirm=True))
            first=f.snapshot(cat)[URL]
            self.assertFalse(first['items'])
            with patch('follows.stamp',return_value=first['due']+1),patch.object(d,'cache',return_value={'at':first['due'],'items':[dict(title='Nueva',url='ejemplo')]}):
                self.assertTrue(f.due())
                self.assertTrue(await f.tick(cat))
                self.assertEqual(f.snapshot(cat)[URL]['unread'],1)
            with patch.object(d,'cache',return_value=None),patch.object(d,'lookup',side_effect=ValueError('Sin red')):
                await f.check(URL,'Luz')
            self.assertEqual(f.snapshot(cat)[URL]['error'],'Sin red')
            self.assertEqual(f.snapshot(cat)[URL]['unread'],1)
