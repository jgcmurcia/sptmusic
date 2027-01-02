"""Pruebas de nombres y etiquetas. Los ficheros de prueba no contienen música."""
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE/'app' if (HERE/'app/library.py').exists() else Path('/app')))
from downloads import Downloads, run_authorized
from library import Index
from playlist_metadata import minimal
from sources import diagnostic

ID = 'A'*22

def ref(title='+', artist='Norte', **more):
    return dict(name=title, artist=artist, song_id=ID, **more)


class Matches(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=Path(tmp.name)
        self.data=home/'data'
        self.folder=home/'music'/'Mix'
        self.folder.mkdir(parents=True)
        (self.data/'sync').mkdir(parents=True)
        self.dl=Downloads(self.data,True)

    def put(self,name):
        path=self.folder/name
        path.write_bytes(b'local')
        return path

    def scan(self,*songs):
        (self.data/'sync/Mix.spotdl').write_text(json.dumps(list(songs)))
        self.idx=Index(self.folder.parent,self.data,[])
        self.idx.run()
        return self.dl.snapshot(self.idx)

    def test_primary_artist_in_both_orders_and_edition(self):
        self.put('+ - Norte, Sur Y Oeste.flac')
        self.put('Uno, Dos - Vuelta (feat. Dos) - Radio Edit.mp3')
        songs=[ref(),ref('Vuelta (feat. Dos) - Radio Edit','Uno')]
        for old in (True,False):
            if not old:
                songs[0]['artists']=['Norte','Sur Y Oeste']
                songs[1]['artists']=[{'name':'Uno'},{'name':'Dos'}]
            out=self.scan(*songs)
            self.assertEqual(out['rows'],[])
            m=out['manifests'][0]
            self.assertEqual((m['found'],m['missing'],len(m['matches'])),(2,0,2))
            self.assertEqual(m['matches'][0]['path'],'Mix/+ - Norte, Sur Y Oeste.flac')
        self.assertFalse(self.scan(ref('Vuelta (feat. Dos) - Radio Edit','Uno'))['rows'])
        self.assertEqual(len(self.scan(ref('Vuelta (feat. Dos)','Uno'))['rows']),1)

    def test_full_title_and_exact_artist_only(self):
        self.put('Norte - Sol - Directo.mp3')
        self.put('Sol - Nortes, Sur.flac')
        self.put('Sol - Otro, Norte.flac')
        self.put('Sol - Norte, Sur.ogg').write_bytes(b'')
        (self.folder.parent/'Otra').mkdir()
        (self.folder.parent/'Otra/Sol - Norte, Sur.flac').write_bytes(b'x')
        out=self.scan(ref('Sol'),ref('Sol - Maqueta'),ref('Sol - Directo'))
        self.assertEqual([x['key'] for x in out['rows']],['Mix/Sol - Maqueta - Norte.mp3','Mix/Sol - Norte.mp3'])

    def test_ambiguous_collaborations_never_enter_a_batch(self):
        self.put('+ - Norte, Sur.flac')
        self.put('Norte, Otro - +.mp3')
        (self.data/'permitidos.txt').write_text(ID)
        with patch.dict(os.environ,WEB_OWN_TRACKS='true'),patch('shutil.which',return_value='/test/spotdl'),patch('downloads.run_authorized') as engine:
            snap=self.scan(ref())
            m=snap['manifests'][0]
            self.assertEqual((m['found'],m['missing'],m['review']),(0,0,1))
            self.assertFalse(snap['rows'][0]['canConfirm'])
            self.assertEqual(snap['rows'][0]['status'],'blocked')
            self.dl.batch(self.idx,'cron',None,lambda *_:None)
            engine.assert_not_called()
            self.assertFalse(self.scan(ref(artists=['Norte','Sur']))['rows'])
            self.assertEqual(self.scan(ref(artists=['Norte','Este']))['manifests'][0]['review'],1)

    def test_recheck_before_job_after_file_appears(self):
        (self.data/'permitidos.txt').write_text(ID)
        with patch('shutil.which',return_value='/test/spotdl'),patch('downloads.run_authorized') as engine:
            row=self.scan(ref())['rows'][0]
            self.put('+ - Norte, Sur.flac')
            with self.assertRaises(ValueError):
                self.dl.batch(self.idx,'manual',row['id'],lambda *_:None)
            self.dl.batch(self.idx,'cron',None,lambda *_:None)
            engine.assert_not_called()

    def test_broken_m3u_does_not_create_another_copy(self):
        audio=self.put('+ - Norte, Sur.flac')
        m3u=self.put('Mix.m3u')
        m3u.write_text('#EXTM3U\n+ - Norte.mp3\n')
        incoming=self.data/'entrada/Mix/+ - Norte.mp3'
        incoming.parent.mkdir(parents=True)
        incoming.write_bytes(b'incoming')
        out=self.scan(ref())
        self.assertEqual(out['manifests'][0]['found'],1)
        self.assertEqual(out['rows'][0]['status'],'blocked')
        self.dl.batch(self.idx,'manual',None,lambda *_:None)
        self.assertFalse((self.folder/'+ - Norte.mp3').exists())
        self.assertEqual(audio.read_bytes(),b'local')
        self.assertIn('+ - Norte.mp3',m3u.read_text())
        self.assertFalse(self.idx.summary['missing'][0]['fix'])

    def test_matching_reads_only_current_cached_tags(self):
        path=self.put('0007.flac')
        self.scan(ref())
        sig=self.idx.audio['Mix/0007.flac'][1]
        with sqlite3.connect(self.data/'descubrir.sqlite3') as con:
            con.execute('CREATE TABLE tags(sig TEXT PRIMARY KEY, payload TEXT)')
            con.execute('INSERT INTO tags VALUES(?,?)',(sig,json.dumps({'title':'+','artist':'Norte;Sur'})))
        with patch('subprocess.Popen') as shell:
            out=self.scan(ref())
            self.assertEqual(out['rows'],[])
            self.assertEqual(out['manifests'][0]['matches'][0]['via'],'Etiquetas')
            path.write_bytes(b'changed')
            self.assertEqual(len(self.scan(ref())['rows']),1)
            shell.assert_not_called()

    def test_shortened_tags_do_not_merge_alternate_versions(self):
        self.put('Sol - Directo - Norte, Sur.flac')
        self.put('Sol - Radio Edit - Norte, Sur.mp3')
        self.scan(ref('Sol'))
        with sqlite3.connect(self.data/'descubrir.sqlite3') as con:
            con.execute('CREATE TABLE tags(sig TEXT PRIMARY KEY, payload TEXT)')
            for _,sig,_ in self.idx.audio.values():
                con.execute('INSERT INTO tags VALUES(?,?)',(sig,json.dumps({'title':'Sol','artist':'Norte'})))
        result=self.scan(ref('Sol'),ref('Sol - Directo'),ref('Sol - Radio Edit'))
        self.assertEqual(result['manifests'][0]['found'],2)
        self.assertEqual([r['key'] for r in result['rows']],['Mix/Sol - Norte.mp3'])

    def test_manual_failure_survives_expired_permission(self):
        self.dl.record('Mix/+ - Norte.mp3','error','manual','Fallo de prueba')
        with patch.dict(os.environ,WEB_OWN_TRACKS='true'),patch('shutil.which',return_value='/test/spotdl'):
            row=next(r for r in self.scan(ref('Alba'),ref())['rows'] if r['attempts'])
            self.assertEqual(row['lastError'],'Fallo de prueba')
            self.assertEqual((row['attempts'],row['status'],row['canConfirm']),(1,'blocked',True))
            self.assertEqual(row['reason'],'Sin origen autorizado')

    def test_tracks_retain_all_named_credits(self):
        song=minimal(dict(track=dict(name='Sol',artists=[dict(name='Uno'),dict(name='Dos')])))
        self.assertEqual(song['artist'],'Uno')
        self.assertEqual(song['artists'],['Uno','Dos'])

    def test_count_output_and_hide_details(self):
        for count in (0,2):
            def fake(args,stage,*unused):
                for i in range(count):
                    (stage/f'private{i}.mp3').write_bytes(b'demo')
                return ''
            with patch('downloads.process',side_effect=fake),patch('shutil.which',return_value='/test/spotdl'),patch.dict(os.environ,WEB_OWN_TRACKS='true'):
                with self.assertRaises(ValueError) as err:
                    run_authorized(self.data,ID,self.folder/'Demo.mp3',Event(),once=ID)
                self.assertIn(str(count)+' archivos',str(err.exception))
                self.assertNotIn('private',str(err.exception))
        self.assertNotIn('proveedor',diagnostic(b'File not found'))
        self.assertIn('404',diagnostic(b'HTTP 404 Not Found'))
        self.assertIn('resultados',diagnostic(b'No results found'))
