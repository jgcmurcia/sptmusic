"""Enlaces puntuales con inventarios sintéticos y motor simulado. Sin acceso a Internet."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from threading import Event

from aiohttp.test_utils import TestClient,TestServer

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE/'app' if (HERE/'app/library.py').exists() else Path('/app')))
from server import Service,make_app

ID='A'*22
OTHER='B'*22
URL='https://open.spotify.com/track/'+ID
LIST='https://open.spotify.com/playlist/'+'C'*22
SONG=dict(name='Sol - Maqueta',artist='Sur',song_id=ID)
LOGIN='test-only-password'


class OneOff(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name)
        self.root=home/'music'
        self.data=home/'data'
        self.folder=self.root/'Mix'
        self.folder.mkdir(parents=True)
        (self.data/'sync').mkdir(parents=True)
        self.old=self.data/'sync/Mix.spotdl'
        self.old.write_text(json.dumps({'songs':[SONG]}))
        self.env=patch.dict(os.environ,WEB_OWN_TRACKS='true')
        self.env.start()
        self.addCleanup(self.env.stop)
        self.which=patch('shutil.which',return_value='/test/spotdl')
        self.which.start()
        self.addCleanup(self.which.stop)
        self.s=Service(self.root,self.data,LOGIN,[],True)
        self.c=TestClient(TestServer(make_app(self.s)))
        await self.c.start_server()
        self.addAsyncCleanup(self.c.close)
        await self.s.task
        self.assertEqual((await self.post('linkPreview',url=URL,folder='Mix')),401)
        self.assertEqual(await self.post('login',password=LOGIN),200)

    async def post(self,action,**kw):
        r=await self.c.post('/api/'+action,headers={'X-Compas':'1'},json=kw)
        self.answer=await r.json()
        return r.status

    async def preview(self,url=URL,folder='Mix'):
        self.assertEqual(await self.post('linkPreview',url=url,folder=folder),202,self.answer)
        ref=self.answer['ref']
        await asyncio.wait_for(self.s.inventory_task,3)
        r=await self.c.get('/api/linkPreview',params={'ref':ref})
        view=await r.json()
        self.assertEqual(r.status,200,view)
        return view

    async def test_preview_uses_local_and_rechecks_when_file_appears(self):
        raw=self.old.read_bytes()
        with patch('subprocess.Popen') as shell:
            view=await self.preview(URL.replace('/track/','/intl-es/track/')+'?si=private')
            self.assertNotIn('private',str(view))
            self.assertTrue(view['rows'][0]['canConfirm'])
            self.assertEqual(view['total'],1)
            (self.folder/'Sur, Norte - Sol - Maqueta.flac').write_bytes(b'test')
            self.assertEqual(await self.post('linkApply',ref=view['ref'],ids=[view['rows'][0]['id']],own=True,confirm=True),202)
            await self.s.task
            self.assertTrue(self.s.error)
            again=await self.preview()
            self.assertEqual((again['found'],again['rows']),(1,[]))
            shell.assert_not_called()
        self.assertEqual(self.old.read_bytes(),raw)

    async def test_no_catalog_needed_and_once_does_not_grant_cron(self):
        self.old.unlink()
        data_before=(self.data/'playlists.txt').read_bytes() if (self.data/'playlists.txt').exists() else None
        with patch('sources.read_metadata',return_value=[SONG]) as get,patch('downloads.run_authorized') as engine:
            def fake(data,tid,dest,cancel,*,once):
                self.assertEqual((tid,once),(ID,ID))
                dest.write_bytes(b'local demo')
            engine.side_effect=fake
            view=await self.preview(folder='Mis pruebas')
            get.assert_called_once()
            self.assertFalse((self.root/'Mis pruebas').exists())
            row,=view['rows']
            body=dict(ref=view['ref'],ids=[row['id']],confirm=True)
            self.assertEqual(await self.post('linkApply',**body),400)
            self.assertEqual(await self.post('linkApply',**dict(body,ids=['x']),own=True),400)
            self.assertEqual(await self.post('linkApply',**dict(body,confirm=False),own=True),400)
            engine.assert_not_called()
            self.assertEqual(await self.post('linkApply',**body,own=True),202)
            await self.s.task
            engine.assert_called_once()
            self.assertFalse(self.s.error)
            self.assertEqual((self.root/'Mis pruebas/Sol - Maqueta - Sur.mp3').read_bytes(),b'local demo')
            self.assertEqual(await self.post('linkApply',**body,own=True),400)
        self.assertEqual(data_before,(self.data/'playlists.txt').read_bytes() if (self.data/'playlists.txt').exists() else None)
        self.assertFalse((self.data/'permitidos.txt').exists())
        self.assertFalse((self.data/'referencias').exists())
        self.assertEqual(self.s.snapshot()['downloads']['rows'],[])

    async def test_invalid_folders_urls_and_no_session_leaks(self):
        (self.root/'alias').symlink_to(self.folder)
        for folder in ('../bad','.', 'Otra/Carpeta','alias','.sptmusic-trash','#recycle','', 'A\nB','a'*260):
            self.assertEqual(await self.post('linkPreview',folder=folder,url=URL),400,folder)
        for url in (URL.replace('.com/','.com.invalid/'),URL[:-1],URL.replace('track','artist'),'file:///tmp/x','http://localhost'):
            self.assertEqual(await self.post('linkPreview',folder='Mix',url=url),400,url)
        view=await self.preview()
        await self.post('login',password=LOGIN)
        self.assertEqual((await self.c.get('/api/linkPreview',params={'ref':view['ref']})).status,400)
        self.assertEqual(await self.post('linkApply',ref=view['ref'],ids=[view['rows'][0]['id']],own=True,confirm=True),400)

    async def test_list_only_selected_from_input_or_allowlist(self):
        second=dict(name='Mar',artist='Sol',song_id=OTHER)
        src=self.data/'entrada/Mix/Mar - Sol.mp3'
        src.parent.mkdir(parents=True)
        src.write_bytes(b'local')
        with patch('sources.read_metadata',return_value=[SONG,second,second]),patch('downloads.run_authorized') as engine:
            view=await self.preview(LIST)
            self.assertEqual(len(view['rows']),2)
            local,= [r for r in view['rows'] if r['source']=='local']
            other,= [r for r in view['rows'] if r['id']!=local['id']]
            self.assertFalse(other['canConfirm'])
            bad=dict(ref=view['ref'],ids=[other['id']],confirm=True)
            self.assertEqual(await self.post('linkApply',**bad,own=True),400)
            self.assertEqual(await self.post('linkApply',**bad),400)
            self.assertEqual(await self.post('linkApply',ref=view['ref'],ids=[local['id']],confirm=True),202)
            await self.s.task
            self.assertEqual((self.folder/src.name).read_bytes(),b'local')
            engine.assert_not_called()
        self.assertEqual(json.loads(self.old.read_text())['songs'],[SONG])

    async def test_declined_id_and_expired_preview(self):
        self.old.unlink()
        with patch('sources.read_metadata',return_value=[dict(SONG,song_id=OTHER)]):
            self.assertEqual(await self.post('linkPreview',url=URL,folder='Mix'),202)
            ref=self.answer['ref']
            await self.s.inventory_task
            self.assertEqual((await self.c.get('/api/linkPreview',params={'ref':ref})).status,400)
        with patch('sources.read_metadata',return_value=[SONG]):
            view=await self.preview()
            self.s.direct.expires=0
            self.assertEqual(await self.post('linkApply',ref=view['ref'],ids=[view['rows'][0]['id']],confirm=True,own=True),400)

    async def test_discard_and_readonly(self):
        view=await self.preview()
        body=dict(ref=view['ref'],ids=[view['rows'][0]['id']],confirm=True,own=True)
        self.assertEqual(await self.post('linkDiscard',ref=view['ref']),200)
        self.assertEqual(await self.post('linkApply',**body),400)
        self.s.downloads.writable=False
        self.s.writable=False
        another=await self.preview()
        self.assertFalse(another['rows'][0]['canConfirm'])
        self.assertEqual(await self.post('linkApply',**dict(body,ref=another['ref'])),400)

    async def test_server_permissions_rechecked_on_apply(self):
        path=self.data/'permitidos.txt'
        path.write_text(ID)
        with patch('sources.read_metadata',return_value=[SONG]), patch('downloads.run_authorized') as engine:
            view=await self.preview(LIST)
            row,=view['rows']
            self.assertEqual(row['source'],'spotDL')
            path.write_text('')
            self.assertEqual(await self.post('linkApply',ref=view['ref'],ids=[row['id']],confirm=True),202)
            await self.s.task
            self.assertTrue(self.s.error)
            engine.assert_not_called()

    async def test_stop_and_lock(self):
        self.old.unlink()
        started=Event()
        def waiting(idx,url,cancel):
            started.set()
            cancel.wait(5)
            raise ValueError('Cancelado.')
        with patch('sources.read_metadata',side_effect=waiting):
            self.assertEqual(await self.post('linkPreview',url=URL,folder='Mix'),202)
            ref=self.answer['ref']
            self.assertTrue(await asyncio.to_thread(started.wait,1))
            self.assertEqual(await self.post('linkPreview',url=URL,folder='Mix'),400)
            self.assertEqual(await self.post('retry'),400)
            self.assertEqual((await self.c.get('/api/linkPreview',params={'ref':ref})).status,202)
            self.assertEqual(await self.post('stopInventory'),200)
            await self.s.inventory_task
            self.assertEqual((await self.c.get('/api/linkPreview',params={'ref':ref})).status,400)
