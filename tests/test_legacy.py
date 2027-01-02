"""Pruebas de bibliotecas anteriores. Ninguna consulta externa ni audio de terceros."""
from pathlib import Path
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE/'app' if (HERE/'app/library.py').exists() else Path('/app')))
from library import Index
from downloads import Downloads
import quality

ID='b'*22
URL='https://open.spotify.com/playlist/'+'A'*22
SONG=dict(name='Luna',artist='Sur',song_id=ID)
META=dict(codec='mp3',rate=128,seconds=172,bits=0,hz=44100,channels=2)


class Legacy(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name)
        self.old=home/'old'
        self.data=home/'data'
        self.music=home/'music'
        self.folder=self.music/'Mix'
        for d in [self.old,self.data/'sync',self.data/'importados',self.folder]:
            d.mkdir(parents=True)
        env=patch.dict(os.environ,LEGACY_SYNC=str(self.old))
        env.start()
        self.addCleanup(env.stop)
        self.manifest=self.old/'Mix.spotdl'
        self.manifest.write_text(json.dumps({'songs':[SONG]}))
        self.url=self.folder/'url.txt'
        self.url.write_text(URL+'?si=private\n')
        self.link=self.folder/'Mix.m3u'
        self.link.write_text('#EXTM3U\n')
        self.dl=Downloads(self.data,True)
        self.scan()

    def scan(self):
        self.idx=Index(self.music,self.data,[])
        self.idx.run()
        return self.dl.snapshot(self.idx)

    def test_inverted_three_files_and_undo(self):
        files=['Sur - Luna.mp3','Luna - Sur.mp3','Luna - Sur.flac']
        for f in files+['Luna - Directo - Sur.mp3','Otro - Luna.mp3']:
            (self.folder/f).write_bytes(b'prueba')
        original='#EXTM3U\n'+'\n'.join(files)+'\n'
        self.link.write_text(original)
        self.scan()
        def info(idx,path):
            return dict(META,codec='flac' if path.endswith('.flac') else 'mp3')
        scope={'list':'Mix/Mix.m3u'}
        with patch('quality.inspect_audio',side_effect=info):
            row,=quality.describe(self.idx,scope)['rows']
            self.assertTrue(row['inverted'])
            self.assertEqual(len(row['items']),3)
            self.assertEqual(row['items'][0]['path'],'Mix/Luna - Sur.flac')
            plan=dict(scope=scope,rev=quality.describe(self.idx,scope)['rev'],
                      selected={row['id']:row['items'][0]['path']},disk=False)
            view,_=quality.build(self.idx,plan)
            self.assertEqual(view['removed'],2)
            with self.assertRaises(ValueError):
                quality.build(self.idx,dict(plan,disk=True))
            batch=quality.apply(self.idx,dict(plan,sign=view['sign']))
            self.assertEqual(self.link.read_text(),'#EXTM3U\nLuna - Sur.flac\n')
            quality.restore(self.idx,batch)
            self.assertEqual(self.link.read_text(),original)
            self.link.write_text('Sur - Luna.mp3\n')
            self.assertEqual(len(quality.describe(self.idx,scope)['rows'][0]['items']),2)

    def test_same_folder_only(self):
        (self.folder/'Sur - Luna.flac').write_bytes(b'a')
        (self.music/'Luna - Sur.mp3').write_bytes(b'a')
        self.link.write_text('Luna - Sur.mp3\n')
        s=self.scan()
        self.assertEqual(s['manifests'][0]['found'],1)
        self.assertEqual(s['rows'][0]['status'],'blocked')
        self.assertEqual(self.idx.summary['missing'][0]['fix'],'Sur - Luna.flac')
        self.assertFalse(quality.scope_groups(self.idx,{})[0])

    def test_existing_reversed_files_not_retried(self):
        (self.folder/'Sur - Luna.mp3').write_bytes(b'a')
        s=self.scan()
        self.assertEqual(s['rows'],[])
        row,=s['manifests']
        self.assertEqual((row['found'],row['source'],row['files']),(1,'Anterior',1))
        self.assertNotIn('private',str(s))
        self.assertEqual(row['url'],URL)

    def test_source_priority_and_offline(self):
        old=self.manifest.read_bytes()
        (self.data/'importados/Mix.spotdl').write_text('[]')
        (self.data/'sync/Mix.spotdl').write_text(json.dumps([SONG,SONG]))
        with patch('subprocess.Popen') as popen:
            s=self.scan()
            popen.assert_not_called()
        self.assertEqual(len(s['manifests']),1)
        self.assertEqual(s['manifests'][0]['source'],'Sincronización')
        self.assertEqual(len(s['rows']),1)
        self.assertEqual(self.manifest.read_bytes(),old)

    def test_without_snapshot_no_invented_total(self):
        self.manifest.unlink()
        self.url.write_text(URL.replace('/playlist/','/intl-es/artist/'))
        row,=self.scan()['manifests']
        self.assertIsNone(row['total'])
        self.assertEqual((row['kind'],row['files']),('artist',0))
        self.assertTrue(row['emptyList'])
        self.url.write_text('http://127.0.0.1/test')
        self.assertFalse(self.scan()['manifests'][0]['url'])
        (self.data/'playlists.txt').write_text('Otra|'+URL+'|Mix')
        self.assertEqual(self.scan()['manifests'][0]['url'],URL)

    def test_metadata_saves_no_audio_and_stale_url_rejected(self):
        def fake(args,**kw):
            self.assertEqual(args[1:3],['save',URL])
            self.assertNotIn('shell',kw)
            Path(args[args.index('--save-file')+1]).write_text(json.dumps([SONG,dict(name='Mar',artist='Sur')]))
            child=MagicMock()
            child.__enter__.return_value=child
            child.wait.return_value=0
            child.poll.return_value=0
            return child
        initial=self.manifest.read_bytes()
        with patch('shutil.which',return_value='/test/spotdl'),patch('subprocess.Popen',side_effect=fake):
            self.dl.refresh(self.idx,'Mix',URL)
        row,=self.scan()['manifests']
        self.assertEqual((row['total'],row['source']),(2,'Consulta'))
        self.assertEqual(self.manifest.read_bytes(),initial)
        self.assertEqual(len(list(self.folder.iterdir())),2)
        with patch('subprocess.Popen') as popen:
            self.url.write_text(URL[:-1]+'X')
            with self.assertRaises(ValueError):
                self.dl.refresh(self.idx,'Mix',URL)
            popen.assert_not_called()
        self.assertNotEqual(self.scan()['manifests'][0]['source'],'Consulta')

    def test_bad_inventory_does_not_replace_state(self):
        def fake(args,**kw):
            Path(args[args.index('--save-file')+1]).write_text('[]')
            child=MagicMock()
            child.__enter__.return_value=child
            child.wait.return_value=0
            child.poll.return_value=0
            return child
        with patch('shutil.which',return_value='/test/spotdl'),patch('subprocess.Popen',side_effect=fake):
            with self.assertRaisesRegex(ValueError,'ninguna pista'):
                self.dl.refresh(self.idx,'Mix',URL)
        row,=self.scan()['manifests']
        self.assertEqual(row['source'],'Anterior')
        self.assertEqual(row['total'],1)
        self.assertFalse((self.data/'referencias').exists())

    def test_folder_batch_excludes_other_folders_and_rechecks_snapshot(self):
        (self.data/'sync/Other.spotdl').write_text(self.manifest.read_text())
        for folder in ('Mix','Other'):
            p=self.data/'entrada'/folder
            p.mkdir(parents=True)
            (p/'Luna - Sur.mp3').write_bytes(b'local')
        snap=self.scan()
        row=next(r for r in snap['rows'] if r['key'].startswith('Mix/'))
        call=lambda value:self.dl.batch(self.idx,'manual',value,lambda *_:None)
        with self.assertRaises(ValueError):
            call(dict(folder='Other',ids=[row['id']]))
        call(dict(folder='Mix',ids=[row['id']]))
        self.assertTrue((self.folder/'Luna - Sur.mp3').exists())
        self.assertFalse((self.music/'Other').exists())
        with self.assertRaises(ValueError):
            call(dict(folder='Mix',ids=[row['id']]))

    def test_authorized_once_is_exact_and_never_used_for_cron(self):
        with patch.dict(os.environ,WEB_OWN_TRACKS='true'),patch('shutil.which',return_value='/test/spotdl'):
            snap=self.scan()
            row,=snap['rows']
            self.assertTrue(row['canConfirm'])
            self.assertEqual(row['status'],'blocked')
            grant=dict(own=True,id=row['id'],track=ID)
            def call(request,origin='manual'):
                return self.dl.batch(self.idx,origin,request,lambda *_:None)
            with patch('downloads.run_authorized') as engine:
                call(None,'cron')
                for bad in (dict(grant,own=False),dict(grant,track='x'*22),dict(grant,id='0'*64)):
                    with self.assertRaises(ValueError):
                        call(bad)
                with self.assertRaises(ValueError):
                    call(grant,'cron')
                engine.assert_not_called()
                call(grant)
                engine.assert_called_once()
            self.assertFalse((self.data/'permitidos.txt').exists())
            self.assertEqual(self.scan()['rows'][0]['status'],'blocked')

    def test_source_links_and_cancellation(self):
        self.url.write_text('https://open.spotify.com.evil.example/track/'+ID)
        self.assertFalse(self.scan()['manifests'][0]['url'])
        self.url.unlink()
        self.url.symlink_to(self.manifest)
        self.assertFalse(self.scan()['manifests'][0]['url'])
        self.url.unlink()
        self.url.write_text(URL)
        self.dl.cancel.set()
        with patch('subprocess.Popen') as popen:
            with self.assertRaises(ValueError):
                self.dl.refresh(self.idx,'Mix',URL)
            popen.assert_not_called()

    def test_no_automatic_recovery_from_ambiguous_alternatives(self):
        self.link.write_text('Luna - Sur.ogg\n')
        for ext in ('flac','mp3'):
            (self.folder/('Sur - Luna.'+ext)).write_bytes(b'local')
        source=self.data/'entrada/Mix/Luna - Sur.ogg'
        source.parent.mkdir(parents=True)
        source.write_bytes(b'original')
        row,=self.scan()['rows']
        self.assertEqual(row['status'],'blocked')
        self.assertFalse(self.idx.summary['missing'][0]['fix'])


    def test_one_known_link_in_sync(self):
        self.url.unlink()
        self.manifest.write_text(json.dumps({'query':[URL+'?si=no'],'songs':[SONG]}))
        row,=self.scan()['manifests']
        self.assertEqual(row['url'],URL)
        self.assertEqual(row['via'],'.spotdl')
        self.manifest.write_text(json.dumps({'query':['/etc/passwd',URL],'songs':[SONG]}))
        self.assertFalse(self.scan()['manifests'][0]['url'])

    def test_newer_old_state_can_update_imported_copy(self):
        imported=self.data/'importados/Mix.spotdl'
        imported.write_text('[]')
        os.utime(imported,(1,1))
        row,=self.scan()['manifests']
        self.assertEqual(row['total'],1)
        self.assertEqual(row['source'],'Anterior')


class LegacyAPI(unittest.IsolatedAsyncioTestCase):
    async def test_authenticated_inventory_and_single_use_transfer(self):
        from aiohttp.test_utils import TestClient,TestServer
        from server import Service,make_app
        with tempfile.TemporaryDirectory() as work, patch.dict(os.environ,WEB_OWN_TRACKS='true'):
            root=Path(work)/'music'
            data=Path(work)/'data'
            (root/'Mix').mkdir(parents=True)
            (root/'Mix/url.txt').write_text(URL+'?si=no')
            svc=Service(root,data,'test-only-password',[],True)
            h={'X-Compas':'1'}
            async with TestClient(TestServer(make_app(svc))) as client:
                await svc.task
                async def post(path,body):
                    return (await client.post('/api/'+path,headers=h,json=body)).status
                for path in ('inventory','download'):
                    self.assertEqual(await post(path,{}),401)
                self.assertEqual(await post('login',{'password':'test-only-password'}),200)
                for path in ('inventory','download'):
                    self.assertEqual(await post(path,{}),400)
                calls=[]
                def mock(args,**kw):
                    calls.append(args[1])
                    if args[1]=='save':
                        self.assertEqual(args[2],URL)
                        Path(args[args.index('--save-file')+1]).write_text(json.dumps([SONG]))
                    else:
                        self.assertEqual(args[1],'download')
                        self.assertEqual(args[2].rsplit('/',1)[1],ID)
                        (kw['cwd']/'archivo.mp3').write_bytes(b'test-asset')
                    proc=MagicMock()
                    proc.__enter__.return_value=proc
                    proc.wait.return_value=0
                    proc.poll.return_value=0
                    return proc
                with patch('shutil.which',return_value='/test/spotdl'),patch('sources.subprocess.Popen',side_effect=mock):
                    self.assertEqual(await post('inventory',dict(folder='Mix',url=URL,confirm=True)),202)
                    await svc.inventory_task
                    self.assertFalse(svc.error)
                    row,=(await (await client.get('/api/state')).json())['downloads']['rows']
                    self.assertTrue(row['canConfirm'])
                    grant=dict(own=True,confirm=True,id=row['id'],track=ID)
                    self.assertEqual(await post('download',grant),202)
                    await svc.task
                    self.assertFalse(svc.error)
                    self.assertEqual((root/'Mix/Luna - Sur.mp3').read_bytes(),b'test-asset')
                    self.assertEqual(svc.snapshot()['downloads']['rows'],[])
                    self.assertEqual(await post('download',grant),202)
                    await svc.task
                    self.assertTrue(svc.error)
                    self.assertEqual(calls,['save','download'])
