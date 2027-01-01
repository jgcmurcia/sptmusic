"""Limpieza por grupos con listas locales y señales sintéticas."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
import os
import subprocess
from threading import Event
from aiohttp.test_utils import TestClient,TestServer

HERE = Path(__file__).resolve().parents[1]
APP = HERE/'app' if (HERE/'app/library.py').exists() else Path('/app')
sys.path.insert(0,str(APP))
import quality
from acoustic import Acoustic
from library import Index
from changes import Changes
from server import Service,make_app


def metadata(index,path):
    flac=path.endswith('.flac')
    rate=900 if flac else 320 if '(1)' in path else 128
    return dict(codec='flac' if flac else 'mp3',rate=rate,seconds=172,bits=16 if flac else 0,hz=44100,channels=2)


class Collection:
    def library(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'music'
        self.data=Path(tmp.name)/'data'
        self.data.mkdir()
        self.folder=self.root/'Mix'
        self.folder.mkdir(parents=True)
        self.list='Mix/Mix.local.m3u'
        self.path=self.root/self.list
        self.content=('#EXTM3U\r\n#EXTINF:172,Sol\r\nSol.mp3\r\n# comentario\r\n'
                      'Sol - Maqueta.flac\r\n#EXTINF:172,Otro\r\nSol.flac\r\nSol - Maqueta.mp3\r\n'
                      'Sol - Remix.mp3\r\nSol - Remix (1).mp3\r\nhttps://example.invalid/foo\r\n')
        self.original=self.content.encode('utf-8-sig')
        self.path.write_bytes(self.original)
        for name in ['Sol.mp3','Sol.flac','Sol - Maqueta.flac','Sol - Maqueta.mp3','Sol - Remix.mp3','Sol - Remix (1).mp3']:
            (self.folder/name).write_bytes(b'identical-sample')
        self.other=self.root/'Otra.m3u8'
        self.other.write_text('#EXTM3U\nMix/Sol.mp3\n')
        self.scan()
        fake=patch('quality.inspect_audio',side_effect=metadata)
        fake.start()
        self.addCleanup(fake.stop)
        self.fake=fake

    def scan(self,deep=False):
        self.idx=Index(self.root,self.data,[])
        self.idx.run(deep)

    def plan(self,only=None,disk=False,scope=None):
        scope={'list':self.list} if scope is None else scope
        rows=quality.describe(self.idx,scope)
        chosen={r['id']:r['items'][0]['path'] for r in rows['rows'] if only is None or r['title']==only}
        return dict(scope=scope,selected=chosen,rev=rows['rev'],disk=disk)

    def confirm(self,body):
        summary,_=quality.build(self.idx,body)
        return quality.apply(self.idx,dict(**body,confirmTrash=True,sign=summary['sign']))


class Groups(Collection,unittest.TestCase):
    def setUp(self):
        self.library()

    def test_partition_ranking_and_scope(self):
        (self.root/'Sol.flac').write_bytes(b'other')
        self.scan()
        groups=quality.describe(self.idx,{'folder':'Mix'})
        best={r['title']:r['items'][0]['path'] for r in groups['rows']}
        self.assertEqual(best,{'Sol':'Mix/Sol.flac','Sol - Maqueta':'Mix/Sol - Maqueta.flac',
                               'Sol - Remix':'Mix/Sol - Remix (1).mp3'})
        self.assertFalse(quality.describe(self.idx,{'folder':'.'})['rows'])

    def test_single_preserves_order_encoding_comments_and_local_inventory_choice(self):
        bid=self.confirm(self.plan('Sol'))
        after=self.path.read_bytes()
        self.assertTrue(after.startswith(b'\xef\xbb\xbf'))
        self.assertIn(b'#EXTINF:172,Sol\r\nSol.flac\r\n# comentario',after)
        self.assertNotIn(b'#EXTINF:172,Otro',after)
        self.assertIn(b'Sol - Maqueta.mp3',after)
        self.assertIn(b'Mix/Sol.mp3',self.other.read_bytes())
        self.assertTrue((self.folder/'Sol.mp3').exists())
        self.assertNotIn('Sol.mp3',Changes(self.idx,True).inventory(self.list))
        self.assertIn('Sol - Maqueta.mp3',Changes(self.idx,True).inventory(self.list))
        quality.apply(self.idx,dict(restore=bid))
        self.assertEqual(self.path.read_bytes(),self.original)
        self.assertIn('Sol.mp3',Changes(self.idx,True).inventory(self.list))

    def test_batch_and_override(self):
        req=self.plan()
        gid=next(i for i,w in req['selected'].items() if w=='Mix/Sol.flac')
        req['selected'][gid]='Mix/Sol.mp3'
        self.confirm(req)
        self.assertIn('Sol.mp3',self.path.read_text())
        self.assertNotIn('Sol.flac',self.path.read_text())
        self.assertIn('Sol - Remix (1).mp3',self.path.read_text())
        self.assertNotIn('Sol - Maqueta.mp3',self.path.read_text())
        self.assertIn('https://example.invalid/foo',self.path.read_text())

    def test_validation_and_stale_preview(self):
        req=self.plan('Sol')
        with self.assertRaises(ValueError):
            quality.apply(self.idx,dict(**req,sign='forged'))
        with self.assertRaises(ValueError):
            quality.build(self.idx,dict(req,selected={next(iter(req['selected'])):'../outside'}))
        with self.assertRaises(ValueError):
            quality.build(self.idx,dict(req,disk=True))
        self.path.write_bytes(self.original+b'new\n')
        with self.assertRaises(ValueError):
            quality.build(self.idx,req)
        self.assertEqual(self.path.read_bytes(),self.original+b'new\n')

    def test_stale_audio_and_symlinks(self):
        req=self.plan('Sol')
        (self.folder/'Sol.mp3').unlink()
        (self.folder/'Sol.mp3').symlink_to(self.other)
        with self.assertRaises(ValueError):
            quality.build(self.idx,req)
        self.assertEqual(self.path.read_bytes(),self.original)

    def test_disk_confirmation_all_lists_and_restore(self):
        self.scan(True)
        req=self.plan('Sol',disk=True)
        view,_=quality.build(self.idx,req)
        self.assertEqual(len(view['lists']),2)
        with self.assertRaises(ValueError):
            quality.apply(self.idx,dict(req,sign=view['sign']))
        bid=self.confirm(req)
        self.assertIn('Mix/Sol.flac',self.other.read_text())
        self.assertFalse((self.folder/'Sol.mp3').exists())
        self.assertEqual(len(list((self.root/quality.TRASH).glob('*.bin'))),1)
        self.scan()
        self.assertEqual(len(self.idx.audio),5)
        self.assertNotIn(quality.TRASH,self.idx.folders)
        quality.apply(self.idx,dict(restore=bid))
        self.assertTrue((self.folder/'Sol.mp3').exists())
        self.assertEqual(self.path.read_bytes(),self.original)
        self.assertIn('Mix/Sol.mp3',self.other.read_text())
        self.assertEqual(quality.history(self.data)[0]['state'],'restored')

    def test_changed_playlist_blocks_disk_and_overwrite_on_restore(self):
        self.scan(True)
        req=self.plan('Sol',disk=True)
        view,_=quality.build(self.idx,req)
        self.other.write_bytes(b'new\nMix/Sol.mp3\n')
        with self.assertRaises(ValueError):
            quality.apply(self.idx,dict(req,sign=view['sign'],confirmTrash=True))
        bid=self.confirm(req)
        (self.folder/'Sol.mp3').write_bytes(b'new')
        with self.assertRaises(ValueError):
            quality.apply(self.idx,dict(restore=bid))
        self.assertEqual((self.folder/'Sol.mp3').read_bytes(),b'new')

    def test_failed_second_move_restores_everything(self):
        self.scan(True)
        original=quality.move
        count=0
        def fail_second(*args):
            nonlocal count
            count+=1
            if count==2:
                raise OSError('simulado')
            return original(*args)
        with patch('quality.move',side_effect=fail_second),self.assertRaises(OSError):
            self.confirm(self.plan(disk=True))
        self.assertEqual(self.path.read_bytes(),self.original)
        self.assertIn('Mix/Sol.mp3',self.other.read_text())
        self.assertEqual(len(list(self.folder.glob('*.mp3'))),4)
        self.assertFalse(quality.history(self.data))

    def test_different_durations_and_unreadable_audio_blocked(self):
        with patch('quality.inspect_audio',side_effect=lambda idx,path:dict(metadata(idx,path),seconds=30 if path.endswith('flac') else 40)):
            self.assertEqual(quality.describe(self.idx,{'list':self.list})['rows'][0]['proof'],'different')
            with self.assertRaises(ValueError):
                quality.build(self.idx,self.plan('Sol'))

    def test_singleton_neighbor_in_one_list(self):
        self.other.write_text('#EXTM3U\n#EXTINF:172,Sol\nMix/Sol.mp3\n')
        original=self.other.read_bytes()
        req=self.plan(scope={'list':'Otra.m3u8'})
        self.assertEqual(list(req['selected'].values()),['Mix/Sol.flac'])
        report,_=quality.build(self.idx,req)
        self.assertEqual((len(report['lists']),report['updates'],report['removed'],report['files'],report['size']),(1,1,0,[],0))
        bid=self.confirm(req)
        self.assertEqual(self.other.read_bytes(),original.replace(b'.mp3',b'.flac'))
        self.assertEqual(self.path.read_bytes(),self.original)
        self.assertTrue((self.folder/'Sol.mp3').exists())
        quality.restore(self.idx,bid)
        self.assertEqual(self.other.read_bytes(),original)

    def test_only_singletons_and_unchanged_preview(self):
        self.path.write_text('#EXTM3U\nSol.flac\n')
        self.scan()
        req=self.plan('Sol',scope={})
        bid=self.confirm(req)
        self.assertEqual(self.other.read_text(),'#EXTM3U\nMix/Sol.flac\n')
        second=self.plan('Sol',scope={})
        result,_=quality.build(self.idx,second)
        self.assertEqual((result['applied'],result['lists'],result['updates']),([],[],0))
        with self.assertRaises(ValueError):
            quality.apply(self.idx,{**second,'sign':result['sign']})
        self.assertEqual(len(quality.history(self.data)),1)
        quality.restore(self.idx,bid)

    def test_manual_singleton_not_allowed_in_batch(self):
        with patch('quality.inspect_audio',side_effect=lambda idx,path:dict(metadata(idx,path),seconds=176 if path.endswith('flac') else 185)):
            full=self.plan()
            entry=self.plan('Sol')
            gid=next(iter(entry['selected']))
            self.assertTrue(quality.describe(self.idx,entry['scope'])['rows'][0]['manual'])
            with self.assertRaises(ValueError):
                quality.build(self.idx,dict(full,manual=gid))
            with self.assertRaises(ValueError):
                quality.build(self.idx,entry)
            entry['manual']=gid
            report,_=quality.build(self.idx,entry)
            req=dict(entry,sign=report['sign'])
            with self.assertRaises(ValueError):
                quality.apply(self.idx,req)
            bid=quality.apply(self.idx,dict(req,confirmDifferent=True))
            self.assertIn('#EXTINF:176,Sol',self.path.read_text())
            self.assertTrue((self.folder/'Sol.mp3').is_file())
            quality.restore(self.idx,bid)
            entry['disk']=True
            report,_=quality.build(self.idx,entry)
            self.assertEqual(report['size'],(self.folder/'Sol.mp3').stat().st_size)
            req=dict(entry,sign=report['sign'])
            for flag in ['confirmDifferent','confirmTrash']:
                with self.assertRaises(ValueError):
                    quality.apply(self.idx,{**req,flag:True})
            bid=quality.apply(self.idx,dict(req,confirmDifferent=True,confirmTrash=True))
            self.assertFalse((self.folder/'Sol.mp3').exists())
            quality.restore(self.idx,bid)
            self.assertTrue((self.folder/'Sol.mp3').exists())
            self.assertEqual(self.path.read_bytes(),self.original)

    def test_repeat_and_flac_replacement(self):
        self.other.write_text('Mix/Sol.mp3\nMix/Sol.mp3\n')
        self.confirm(self.plan(scope={'list':'Otra.m3u8'}))
        self.assertEqual(self.other.read_text(),'Mix/Sol.flac\n')

    def test_repeat_one_path(self):
        (self.folder/"Sol.flac").unlink()
        self.scan()
        self.other.write_text('Mix/Sol.mp3\nMix/Sol.mp3\n')
        self.confirm(self.plan(scope={'list':'Otra.m3u8'}))
        self.assertEqual(self.other.read_text(),'Mix/Sol.mp3\n')

    def test_real_format_and_acoustic_pair(self):
        self.fake.stop()
        for ext in ['mp3','flac']:
            subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','anoisesrc=seed=423:color=pink',
                            '-t','23','-threads','1',str(self.folder/('Sol.'+ext))],check=True)
        self.scan()
        Acoustic(self.data).scan(self.idx,lambda *_:None,Event())
        row=quality.describe(self.idx,{'list':self.list})['rows'][0]
        self.assertEqual(row['items'][0]['codec'],'flac')
        self.assertEqual(row['proof'],'sound')
        self.confirm(self.plan('Sol',disk=True))
        self.assertTrue((self.folder/'Sol.flac').exists())
        self.assertFalse((self.folder/'Sol.mp3').exists())


class QualityAPI(Collection,unittest.IsolatedAsyncioTestCase):
    async def test_access_and_apply(self):
        self.library()
        svc=Service(self.root,self.data,'dummy-test-password',[],False)
        async with TestClient(TestServer(make_app(svc))) as client:
            await svc.task
            async def post(name,body):
                return await client.post('/api/'+name,headers={'X-Compas':'1'},json=body)
            req=self.plan('Sol')
            self.assertEqual((await post('compare',req)).status,401)
            await post('login',{'password':'dummy-test-password'})
            result=await (await post('compare',req)).json()
            self.assertEqual(result['total'],3)
            req['sign']=(await (await post('qualityPreview',req)).json())['sign']
            self.assertEqual((await post('qualityApply',req)).status,400)
            svc.writable=True
            self.assertEqual((await post('qualityApply',req)).status,200)
            self.assertEqual(len(svc.snapshot()['batches']),1)
