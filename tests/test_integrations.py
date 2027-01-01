"""Dobles HTTP locales para comprobar protocolos y fallos sin enviar avisos reales."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

HERE = Path(__file__).resolve().parents[1]
APP = HERE/'app' if (HERE/'app/library.py').exists() else Path('/app')
sys.path.insert(0,str(APP))
from server import Service,make_app
from integrations import read_config


class Links(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.music = Path(tmp.name)/'music'
        self.data = Path(tmp.name)/'data'
        self.data.mkdir()
        self.music.mkdir()
        self.requests = []
        self.failure = None
        async def service(req):
            self.assertFalse(req.query_string)
            if req.path == '/message':
                self.requests.append((req.path, await req.json(),req.headers['X-Gotify-Key']))
                return web.json_response({'id':5})
            self.requests.append((req.path,dict(await req.post())))
            if self.failure=='redirect':
                raise web.HTTPFound('/message')
            if self.failure=='denied':
                return web.json_response({'subsonic-response':{'status':'failed','error':{'code':50}}})
            if self.failure=='proxy':
                return web.Response(text='secret-token')
            return web.json_response({'subsonic-response':{'status':'ok','scanStatus':{'scanning':True}}})
        fake = web.Application()
        fake.router.add_post('/{tail:.*}',service)
        self.stub = TestServer(fake)
        await self.stub.start_server()
        self.addAsyncCleanup(self.stub.close)
        self.url = str(self.stub.make_url('/'))
        for name in ('navidrome','gotify'):
            (self.data/(name+'.conf')).write_text(self.url+'\nsecret-token\n')
        (self.music/'Rock.m3u').write_text('First.mp3\nFirst.mp3\nSecond.mp3\n')
        self.s = Service(self.music,self.data,'dummy-test-password',[],True)
        self.client = TestClient(TestServer(make_app(self.s)))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)
        await self.s.task
        self.assertEqual(self.requests,[])

    async def post(self,path,**body):
        return await self.client.post('/api/'+path,headers={'X-Compas':'1'},json=body)

    async def test_authenticated_connection_and_redaction(self):
        self.assertEqual((await self.post('integration',name='gotify',mode='test')).status,401)
        await self.post('login',password='dummy-test-password')
        self.assertEqual((await self.post('integration',name='unknown',mode='test')).status,400)
        for name in ['navidrome','gotify']:
            r = await self.post('integration',name=name,mode='test',url='https://invalid.invalid/')
            self.assertTrue((await r.json())['ok'])
        nav,got = self.requests
        self.assertEqual(nav[0],'/rest/getScanStatus.view')
        self.assertEqual(nav[1]['apiKey'],'secret-token')
        self.assertNotIn('u',nav[1])
        self.assertEqual(got[2],'secret-token')
        state = await (await self.client.get('/api/state')).text()
        self.assertNotIn('secret-token',state)
        self.assertNotIn(self.url,state)

    async def test_classic_login_and_proxy_errors(self):
        (self.data/'navidrome.conf').write_text(self.url+'\nsecret-token\ndemo\n')
        result = await self.s.integrations.request('navidrome',scan=True)
        self.assertTrue(result['ok'])
        form = self.requests[0][1]
        self.assertEqual(form['u'],'demo')
        self.assertEqual(form['t'],hashlib.md5(('secret-token'+form['s']).encode(),usedforsecurity=False).hexdigest())
        self.assertNotIn('secret-token',json.dumps(form))
        for fault in ['redirect','proxy','denied']:
            self.failure = fault
            result = await self.s.integrations.request('navidrome',scan=True)
            self.assertFalse(result['ok'])
            self.assertNotIn('secret-token',str(result))
        self.assertEqual(len(self.requests),4)

    async def test_changes_only_and_failure_does_not_break_editor(self):
        self.s.start()
        await self.s.task
        self.assertEqual(self.requests,[])
        (self.music/'new.wav').write_bytes(b'test')
        self.s.start()
        await self.s.task
        self.assertEqual(self.requests[0][0],'/rest/startScan.view')
        self.failure='denied'
        item = self.s.editor().detail('Rock.m3u')
        body=dict(mode='clean',path='Rock.m3u',rev=item['rev'])
        plan,*_=self.s.editor().plan(body)
        self.s.start(change=dict(**body,sign=plan['sign']))
        await self.s.task
        self.assertEqual(self.s.error,'')
        self.assertEqual((self.music/'Rock.m3u').read_text().count('First.mp3'),1)
        self.assertFalse(self.s.snapshot()['integrations']['navidrome']['ok'])
        self.assertEqual(self.requests[-1][0],'/message')

    async def test_two_recoveries_one_notice_one_scan_idle_is_quiet(self):
        folder=self.data/'entrada'
        folder.mkdir()
        for f in ('First.mp3','Second.mp3'):
            (folder/f).write_bytes(b'test')
        for _ in range(2):
            self.s.start(job=('cron',None))
            await self.s.task
            self.assertFalse(self.s.error)
        self.assertEqual(len(self.requests),2)
        self.assertEqual(self.requests[0][0],'/rest/startScan.view')
        self.assertIn('Recuperadas 2',self.requests[1][1]['message'])
        self.assertNotIn('.mp3',str(self.requests))

    async def test_missing_and_invalid_credentials(self):
        (self.data/'navidrome.conf').unlink()
        self.assertIsNone(await self.s.integrations.request('navidrome'))
        for url in ['https://user:pw@example.org','file:///tmp','https://server/?token=visible']:
            (self.data/'gotify.conf').write_text(url+'\nsecret\n')
            with self.assertRaises(ValueError):
                read_config(self.data,'gotify')
            self.assertFalse(self.s.snapshot()['integrations']['gotify']['configured'])
        self.assertFalse(self.requests)

    async def test_audio_api_works_read_only(self):
        self.s.writable=False
        self.assertEqual((await self.post('acoustic')).status,401)
        await self.post('login',password='dummy-test-password')
        self.assertEqual((await self.post('acoustic')).status,202)
        await self.s.task
        self.assertTrue(self.s.snapshot()['acoustic']['at'])
        self.assertFalse(self.requests)
