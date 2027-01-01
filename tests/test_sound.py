"""Señales sintéticas de ruido. No se usa música para estas pruebas."""
from pathlib import Path
import os
import random
import shutil
import subprocess
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
APP = HERE/'app' if (HERE/'app/library.py').exists() else Path('/app')
sys.path.insert(0,str(APP))
from acoustic import Acoustic, extract, similarity
from library import Index, signature


class Sound(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.root = self.data/'music'
        self.root.mkdir()
        self.store = Acoustic(self.data)
        self.stop = Event()
        self.sample = random.Random(42).randbytes(1024)
        self.progress = lambda *_:None

    def index(self):
        idx = Index(self.root, self.data, [])
        idx.run()
        return idx

    def test_alignment(self):
        self.assertEqual(similarity(self.sample,bytes(12)+self.sample),100)
        self.assertLess(similarity(self.sample,random.Random(45).randbytes(1024)),65)

    def test_cache_hardlinks_change_and_duration(self):
        for name in ['a.flac','b.mp3','other.mp3']:
            (self.root/name).write_bytes(b'demo')
        os.link(self.root/'a.flac',self.root/'c.flac')
        idx = self.index()
        with patch('acoustic.extract',side_effect=lambda _,name,sig: (210 if name=='other.mp3' else 192,self.sample)) as fp:
            self.store.scan(idx,self.progress,self.stop)
            self.store.scan(idx,self.progress,self.stop)
            self.assertEqual(fp.call_count,3)
        info = self.store.snapshot(idx)
        self.assertEqual(info['done'],3)
        self.assertEqual(len(info['rows']),1)
        (self.root/'b.mp3').write_bytes(b'changed')
        info = self.store.snapshot(self.index())
        self.assertFalse(info['rows'])
        self.assertEqual(info['done'],2)

    def test_pause_resume(self):
        for name in ['a.flac','b.mp3','c.flac']:
            (self.root/name).write_bytes(b'demo')
        idx=self.index()
        with patch('acoustic.extract',return_value=(60,self.sample)) as fp:
            self.store.scan(idx,lambda *_:self.stop.set(),self.stop)
            self.assertTrue(self.store.snapshot(idx)['paused'])
            self.stop.clear()
            self.store.scan(idx,self.progress,self.stop)
            self.assertFalse(self.store.snapshot(idx)['paused'])
            self.assertEqual(fp.call_count,3)
            self.assertEqual(len(self.store.snapshot(idx)['rows']),2)

    def test_reject_links_or_stale_signature(self):
        p = self.root/'track.mp3'
        p.write_bytes(b'X'*2048)
        (self.root/'link.mp3').symlink_to(p)
        with self.assertRaises(ValueError):
            extract(self.root,'link.mp3',signature(p.stat()))
        with self.assertRaises(ValueError):
            extract(self.root,p.name,'stale')

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'Necesita FFmpeg')
    def test_chromaprint_with_two_encodings_unrelated_noise_and_silence(self):
        for file,src in [('a.flac','anoisesrc=seed=231:color=pink'),('b.mp3','anoisesrc=seed=231:color=pink'),
                         ('c.mp3','anoisesrc=seed=719:color=pink'),('d.flac','anullsrc')]:
            subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i',src,'-t','26',
                            '-threads','1',str(self.root/file)],check=True)
        idx = self.index()
        self.store.scan(idx,self.progress,self.stop)
        info = self.store.snapshot(idx)
        self.assertEqual(info['skipped'],1,info)
        self.assertEqual(len(info['rows']),1)
        row = info['rows'][0]
        self.assertEqual({row['a'],row['b']},{'a.flac','b.mp3'})
        self.assertGreaterEqual(row['score'],90)
