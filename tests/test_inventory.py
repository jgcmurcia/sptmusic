"""Consultas lentas y listados paginados. Sin llamadas a Spotify."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from threading import Event
import time
import unittest
from unittest.mock import patch, Mock

from aiohttp.test_utils import TestClient,TestServer

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE/'app' if (HERE/'app/library.py').exists() else Path('/app')))
import sources
from server import Service,make_app

URL='https://open.spotify.com/playlist/'+'A'*22

def sample(n):
    return {'track' if n%2 else 'item':dict(name=f'Sol {n}',artists=[{'name':'Sur'}],
        type='track',id=str(n).zfill(22),lyrics='omit',album={'name':'omit'})}


class Queries(unittest.TestCase):
    def test_many_titles_no_extra_track_requests(self):
        from playlist_metadata import collect
        pages=[dict(items=[sample(i) for i in range(n,min(n+100,409))],total=409,
                    next=str(n+100) if n<400 else None) for n in range(0,409,100)]
        client=Mock(spec=['playlist_items','next'])
        client.playlist_items.return_value=pages[0]
        client.next.side_effect=pages[1:]
        songs=collect(client,URL)
        self.assertEqual(len(songs),409)
        self.assertEqual(songs[0],{'name':'Sol 0','artist':'Sur','song_id':'0'*22})
        self.assertEqual(songs[-1]['name'],'Sol 408')
        self.assertNotIn('omit',json.dumps(songs))
        client.playlist_items.assert_called_once_with(URL)
        self.assertEqual(client.next.call_count,4)

    def test_partial_or_looping_pages_rejected(self):
        from playlist_metadata import collect
        for following in (None,{'items':[],'next':'a'}, {'items':[sample(3)],'next':'a'},
                          {'items':[],'next':None}):
            client=Mock()
            client.playlist_items.return_value=dict(items=[sample(0)],total=3,next='a')
            client.next.return_value=following
            with self.assertRaises(ValueError):
                collect(client,URL)
            self.assertLessEqual(client.next.call_count,1)

    def test_unavailable_items_never_enter_queue(self):
        from playlist_metadata import collect
        c=Mock()
        c.playlist_items.return_value=dict(items=[sample(2),None,{'track':None},
            {'track':dict(name='Demo',type='episode')},{'track':dict(sample(3)['track'],is_local=True)}],next=False,total=5)
        songs=collect(c,URL)
        self.assertEqual(songs[1:],[{}]*4)

    def test_timeout_keeps_safe_reason_and_stops_child(self):
        with tempfile.TemporaryDirectory() as work:
            args=[sys.executable,'-c',"import time;print('HTTP 429 Too Many Requests key=PRIVATE',flush=True);time.sleep(30)"]
            initial=time.monotonic()
            with self.assertRaises(ValueError) as err:
                sources.process(args,Path(work),Event(),1)
            self.assertLess(time.monotonic()-initial,6)
            self.assertIn('429',str(err.exception))
            self.assertIn('1 s',str(err.exception))
            self.assertNotIn('PRIVATE',str(err.exception))

    def test_identifier_not_mistaken_for_http_error(self):
        with tempfile.TemporaryDirectory() as work:
            args=[sys.executable,'-c',"print('playlist/ABC429xyz')"]
            self.assertEqual(sources.process(args,Path(work),Event(),2),'')

    def test_timeout_setting_and_lean_command(self):
        with patch.dict(os.environ,SPOTDL_METADATA_TIMEOUT='450'):
            self.assertEqual(sources.metadata_timeout(),450)
        for override in ('0','-1','abc','999999'):
            with patch.dict(os.environ,SPOTDL_METADATA_TIMEOUT=override):
                self.assertEqual(sources.metadata_timeout(),300)
        args=sources.metadata_command('/opt/motor/bin/spotdl',URL,Path('out.spotdl'))
        self.assertTrue(args[1].endswith('playlist_metadata.py'))
        self.assertNotIn('save',args)
        args=sources.metadata_command('/opt/motor/bin/spotdl',URL.replace('playlist','artist'),Path('out.spotdl'))
        self.assertEqual(args[1],'save')
        self.assertEqual(args[-1],'--lyrics')


class Background(unittest.IsolatedAsyncioTestCase):
    async def test_old_state_and_local_tasks_work_while_waiting(self):
        with tempfile.TemporaryDirectory() as tmp:
            music=Path(tmp)/'music'
            data=Path(tmp)/'data'
            (music/'Mix').mkdir(parents=True)
            (data/'sync').mkdir(parents=True)
            (music/'Mix/url.txt').write_text(URL)
            old=data/'sync/Mix.spotdl'
            before=json.dumps([dict(name='Sol',artist='Sur')])
            old.write_text(before)
            svc=Service(music,data,'test-only-password',[],True)
            started=Event()
            def wait_for_cancel(idx,folder,url,cancel):
                started.set()
                if cancel.wait(6):
                    raise ValueError('Cancelado.')
                raise ValueError('Demasiada espera.')
            async with TestClient(TestServer(make_app(svc))) as c:
                await svc.task
                async def post(name,**kw):
                    return (await c.post('/api/'+name,headers={'X-Compas':'1'},json=kw)).status
                self.assertEqual(await post('stopInventory'),401)
                self.assertEqual(await post('login',password='test-only-password'),200)
                with patch('downloads.save_metadata',side_effect=wait_for_cancel):
                    req=dict(folder='Mix',url=URL,confirm=True)
                    self.assertEqual(await post('inventory',**req),202)
                    self.assertTrue(await asyncio.to_thread(started.wait,2))
                    try:
                        status=await (await c.get('/api/status')).json()
                        self.assertFalse(status['busy'])
                        self.assertEqual(status['inventory']['folder'],'Mix')
                        self.assertGreaterEqual(status['inventory']['elapsed'],0)
                        self.assertEqual(await post('inventory',**req),400)
                        self.assertEqual(await post('scan'),202)
                        await svc.task
                        self.assertEqual((await (await c.get('/api/state')).json())['downloads']['manifests'][0]['total'],1)
                        self.assertEqual(await post('stopInventory'),200)
                        await asyncio.wait_for(svc.inventory_task,2)
                    finally:
                        svc.downloads.cancel.set()
                    self.assertIsNone(svc.status()['inventory'])
                    self.assertEqual(old.read_text(),before)
                    self.assertEqual(svc.snapshot()['downloads']['events'][0]['result'],'cancel')
                    self.assertFalse(svc.error)
                    self.assertFalse((data/'referencias').exists())
