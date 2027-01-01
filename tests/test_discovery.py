"""Pruebas sin Internet. Las respuestas externas solo contienen datos ficticios."""
import asyncio
from datetime import date
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch, AsyncMock

from aiohttp.test_utils import TestClient, TestServer

app = Path(__file__).resolve().parents[1]/'app'
if not app.exists():
    app=Path('/app')
sys.path.insert(0,str(app))
from changes import Changes
from discovery import Discovery, releases, prompt, credentials, suggestions, tags
from library import Index, signature
from server import Service, make_app


class Check(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'music'
        self.data=Path(tmp.name)/'data'
        self.data.mkdir()
        (self.root/'Privada').mkdir(parents=True)
        for name in ['Uno - Luna.mp3','Uno - Luna.flac','Dos - Luna, Sur.mp3','Tres - Mar.mp3','Oculto.mp3']:
            (self.root/'Privada'/name).write_bytes(b'test')
        (self.root/'Cuatro - Norte.wav').write_bytes(b'test')
        self.file=self.root/'Temas.m3u8'
        self.file.write_bytes(b'#EXTM3U\r\nPrivada/Uno - Luna.mp3\r\nCuatro - Norte.wav\r\n')
        self.idx=Index(self.root,self.data,[])
        self.idx.run()
        self.ds=Discovery(self.data)
        self.request=lambda **kw:self.ds.request(self.idx,kw)

    def conf(self):
        p=self.data/'openrouter.json'
        p.write_text(json.dumps({'model':'test/model','key':'secret-sample-01234567'}))
        p.chmod(0o600)
        return p

    async def test_local_group_and_mix(self):
        with patch('discovery.fetch',new_callable=AsyncMock) as remote:
            v=await self.request(name='Luna')
            self.assertEqual(v['focus']['count'],2)
            self.assertEqual(v['related'][0]['name'],'Sur')
            self.assertIn('Norte',[p['name'] for p in v['related']])
            self.assertIn('Luna.flac',v['mix'])
            self.assertNotIn('Luna.mp3',v['mix'])
            self.assertEqual((await self.request(query='nOr'))['matches'],1)
            self.assertFalse(self.ds.share.exists())
            remote.assert_not_awaited()

    async def test_archive_and_restore(self):
        edit=Changes(self.idx,True)
        path=self.file.name
        original=self.file.read_bytes()
        body=dict(mode='archive',path=path,rev=edit.detail(path)['rev'],confirmArchive=True)
        preview=edit.plan(body)[0]
        body.update(sign=preview['sign'])
        with self.assertRaises(ValueError):
            Changes(self.idx,False).apply(body)
        with self.assertRaises(ValueError):
            edit.apply({**body,'confirmArchive':False})
        self.assertTrue(self.file.exists())
        rec=edit.apply(body)
        self.assertFalse(self.file.exists())
        self.assertTrue((self.root/'Privada/Uno - Luna.mp3').exists())
        restore=dict(path=path,mode='restore',id=rec['id'])
        restore.update(sign=edit.plan(restore)[0]['sign'])
        self.file.write_text('otro')
        with self.assertRaises(ValueError):
            edit.apply(restore)
        self.assertEqual(self.file.read_text(),'otro')
        self.file.unlink()
        edit.apply(restore)
        self.assertEqual(self.file.read_bytes(),original)

    async def test_archive_scope(self):
        ed=Changes(self.idx,True)
        for path in ('@catalog','../Temas.m3u8','Cuatro - Norte.wav',self.file.name):
            with self.assertRaises(ValueError):
                ed.plan(dict(mode='archive',path=path,rev='bad'))

    async def test_labels(self):
        path=self.root/'Cuatro - Norte.wav'
        path.unlink()
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','anullsrc','-t','0.15',
                        '-metadata','artist=Sol','-metadata','title=Nueva',str(path)],check=True)
        self.assertEqual(tags(self.root,path.name,signature(path.stat()))['artist'],'Sol')
        self.idx=Index(self.root,self.data,[])
        self.idx.run()
        with patch('discovery.tags',return_value={'artist':'Sol','composer':'Autora','title':'Nueva'}) as read:
            self.ds.scan(self.idx,lambda *a:None,threading.Event())
            self.ds.scan(self.idx,lambda *a:None,threading.Event())
            self.assertEqual(read.call_count,len(self.idx.audio))
        self.assertEqual((await self.request(name='Autora'))['songs'],['Nueva'])

    async def test_musicbrainz(self):
        item={'artist-credit':[{'artist':{'name':'Luna'}}],'id':'ed717123-9023-4996-a547-a28321b7a827',
              'title':'Nuevo','first-release-date':'2026-02-01'}
        for bad in [{'first-release-date':'2027-01-01'},{'first-release-date':'2026'},{'id':'../aaa'},
                    {'artist-credit':[]},{'first-release-date':'2025-01-01'}]:
            self.assertEqual(releases({'release-groups':[{**item,**bad}]},'Luna',date(2026,2,20)),[])
        self.assertEqual(len(releases({'release-groups':[item,item]},'Luna',date(2026,2,20))),1)
        with patch('discovery.fetch',return_value={'release-groups':[]}) as remote:
            for body in [dict(action='news',name='Luna'),dict(action='news',name='Inventado',confirm=True,context=['Inventado'])]:
                with self.assertRaises(ValueError):
                    await self.request(**body)
            remote.assert_not_awaited()
            for _ in range(2):
                await self.request(name='Luna',action='news',confirm=True,context=['Luna'])
            remote.assert_awaited_once()

    async def test_ai_privacy_quota(self):
        p=self.conf()
        p.chmod(0o644)
        with self.assertRaises(ValueError):
            credentials(self.data)
        p.chmod(0o600)
        v=await self.request(name='Luna')
        payload=prompt(v['model'],v['context'])
        self.assertEqual(payload['provider']['data_collection'],'deny')
        self.assertNotIn('Privada',str(payload))
        self.assertNotIn('secret-sample',str(v))
        body=dict(action='ai',name='Luna',context=v['context'],model=v['model'],confirm=True)
        rows=[{'name':name,'why':'Ritmo'} for name in ('Luna','Nuevo','nuevo','<html>')]
        ans={'choices':[{'message':{'content':json.dumps({'artists':rows})}}]}
        with patch('discovery.fetch',return_value=ans) as remote:
            for override in ({'confirm':False},{'model':'otro'},{'context':['exterior']}):
                with self.assertRaises(ValueError):
                    await self.request(**{**body,**override})
            remote.assert_not_awaited()
            for _ in range(2):
                res=await self.request(**body)
                self.assertEqual(res['ai']['items'],[{'name':'Nuevo','why':'Ritmo'}])
            remote.assert_awaited_once()
        with self.assertRaises(ValueError):
            self.ds.reserve('ai')
        for _ in range(5):
            Discovery(self.data).reserve('ai')
        with self.assertRaises(ValueError):
            Discovery(self.data).reserve('ai')

    async def test_stdio(self):
        self.conf()
        v=await self.request(name='Luna')
        messages=[('initialize',{'protocolVersion':'2025-11-25'}),('notifications/initialized',{}),('tools/list',{}),
                  ('tools/call',{'name':'perfil_musical'}),('tools/call',{'name':'perfil_musical','arguments':{'path':'clave'}}),
                  ('tools/call',{'name':'delete'}),('tools/call',{'name':'novedades'})]
        raw=''.join(json.dumps(dict(jsonrpc='2.0',method=method,params=params,**({} if i==1 else {'id':i})))+'\n'
                    for i,(method,params) in enumerate(messages))
        def run():
            output=subprocess.check_output([sys.executable,'-I',str(app/'music_mcp.py')],
                text=True,input=raw,env={**os.environ,'STATE_ROOT':str(self.data)})
            self.assertNotIn('Privada',output)
            self.assertNotIn('secret-sample',output)
            return list(map(json.loads,output.splitlines()))
        self.assertTrue(run()[2]['result']['isError'])
        await self.request(action='share',confirm=True,context=v['context'],name='Luna')
        replies=run()
        self.assertEqual(len(replies[1]['result']['tools']),3)
        self.assertIn('Luna',replies[2]['result']['content'][0]['text'])
        self.assertTrue('error' in replies[3] and 'error' in replies[4])
        self.assertTrue(replies[5]['result']['isError'])
        await self.request(action='unshare',confirm=True)
        self.assertTrue(run()[2]['result']['isError'])

    async def test_web(self):
        self.conf()
        svc=Service(self.root,self.data,'dummy-test-password',[],False)
        async with TestClient(TestServer(make_app(svc))) as c:
            await svc.task
            h={'X-Compas':'1'}
            async def post(body,headers=h):
                return await c.post('/api/discover',json=body,headers=headers)
            self.assertEqual((await post({})).status,401)
            self.assertEqual((await c.post('/api/login',json={'password':'dummy-test-password'},headers=h)).status,200)
            self.assertEqual((await post({},{**h,'Sec-Fetch-Site':'cross-site'})).status,400)
            self.assertEqual((await post({'name':'a'*10000})).status,413)
            self.assertEqual((await post({'action':'ai'})).status,400)
            self.assertEqual((await c.get('/openrouter.json')).status,404)
            self.assertEqual((await c.get('/mcp-resumen.json')).status,404)
            res=await post({'name':'Luna'})
            self.assertEqual(res.status,200)
            self.assertNotIn('secret-sample',await res.text())

    async def test_real_http_with_local_providers(self):
        from aiohttp import web
        sent=[]
        self.conf()
        async def handler(request):
            self.assertIn('SPTMusic',request.headers['User-Agent'])
            if request.path=='/mb':
                self.assertNotIn('Authorization',request.headers)
                self.assertIn('artistname:"Luna" AND firstreleasedate:',request.query['query'])
                self.assertNotIn('Privada',str(request.rel_url))
                sent.append('news')
                return web.json_response({'release-groups':[{'title':'Azul','id':'0c915010-373b-4bb3-93ca-d35360597b76',
                    'artist-credit':[{'name':'Luna'}],'primary-type':'Single','first-release-date':date.today().isoformat()}]})
            self.assertEqual(request.headers['Authorization'],'Bearer secret-sample-01234567')
            data=await request.json()
            self.assertNotIn('Privada',str(data))
            self.assertNotIn('secret-sample',str(data))
            self.assertEqual(json.loads(data['messages'][1]['content']),context)
            sent.append('ai')
            reply={'artists':[{'name':'Estrella','why':'Voces similares'}]}
            return web.json_response({'choices':[{'message':{'content':json.dumps(reply)}}]})
        live=web.Application()
        live.router.add_get('/mb',handler)
        live.router.add_post('/router',handler)
        context=(await self.request(name='Luna'))['context']
        async with TestServer(live) as server:
            with patch('discovery.MB',str(server.make_url('/mb'))),patch('discovery.ROUTER',str(server.make_url('/router'))):
                for _ in range(2):
                    for op in ('news','ai'):
                        view=await self.request(action=op,context=['Luna'] if op=='news' else context,
                                                name='Luna',model='test/model',confirm=True)
                        self.assertEqual(len(view[op]['items']),1)
                self.assertEqual(sent,['news','ai'])

    async def test_expired_sharing_and_revision(self):
        import music_mcp
        v=await self.request(name='Luna')
        with self.assertRaises(ValueError):
            await self.request(name='Luna',action='share',confirm=True,context=['Sol'])
        await self.request(name='Luna',action='share',confirm=True,context=v['context'])
        with patch('music_mcp.time.time',return_value=10**11):
            with self.assertRaises(ValueError):
                music_mcp.read_summary(self.ds.share,'perfil_musical')
