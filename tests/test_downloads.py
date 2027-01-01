"""Pruebas de la cola de descargas con un motor de prueba y archivos locales."""
from pathlib import Path
import tempfile
import sys
import os
import json
import subprocess
from datetime import datetime
import unittest
from unittest.mock import patch
from threading import Event
from zoneinfo import ZoneInfo
from aiohttp.test_utils import TestClient, TestServer

HERE = Path(__file__).resolve().parents[1]
APP = HERE/'app' if (HERE/'app/library.py').exists() else Path('/app')
sys.path.insert(0,str(APP))
from changes import lock
from downloads import Downloads, DEFAULT, last_logs, run_authorized
from schedule import Schedule
from library import Index
from server import Service, make_app

ID='A'*22

class Sandbox:
    def setup_data(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'music'
        self.data=Path(tmp.name)/'data'
        self.dir=self.root/'Prueba'
        self.dir.mkdir(parents=True)
        for folder in ('sync','importados','logs','entrada/Prueba'):
            (self.data/folder).mkdir(parents=True)
        self.sync=self.data/'sync/Prueba.spotdl'
        self.sync.write_text(json.dumps({'songs':[
            {'name':'Uno','artist':'Grupo','song_id':ID},
            {'name':'Dos','artists':['Grupo']},
            {'name':'Tres','artist':'Grupo'},
            {'name':None}
        ]}))
        (self.dir/'Dos - Grupo.flac').write_bytes(b'dos')
        (self.dir/'Prueba.m3u').write_text('#EXTM3U\nUno - Grupo.mp3\nUno - Grupo.mp3\nDos - Grupo.flac\nhttps://example.invalid/x.mp3\n../../fuera.mp3\n')
        self.helper=Downloads(self.data,True)
        self.target=self.dir/'Uno - Grupo.mp3'
        self.local=self.data/'entrada/Prueba/Uno - Grupo.mp3'
        self.scan()

    def scan(self):
        self.idx=Index(self.root,self.data,[])
        self.idx.run()
        return self.helper.snapshot(self.idx)

    def batch(self, which=None):
        self.helper.batch(self.idx, 'manual', which, lambda *_:None)


class Clock(unittest.TestCase):
    def test_numeric_cron(self):
        c=Schedule('*/10 3,6 * * 1-5','Europe/Madrid')
        self.assertTrue(c.slot(datetime(2027,1,1,3,10,tzinfo=c.tz).timestamp()))
        self.assertFalse(c.slot(datetime(2027,1,2,3,10,tzinfo=c.tz).timestamp()))
        self.assertFalse(c.slot(datetime(2027,1,1,3,11,tzinfo=c.tz).timestamp()))
        self.assertTrue(Schedule('0 4 15 * 7','Europe/Madrid').match(datetime(2027,1,3,4,0)))
        self.assertTrue(Schedule('0 4 15 * 7','Europe/Madrid').match(datetime(2027,1,15,4,0)))

    def test_reject_invalid(self):
        for expr in ('','0 25 * * *','*/0 * * * *','1-3/0 4 * * 1','* * * * 8','1 4 * * * touch bad'):
            with self.subTest(expr=expr),self.assertRaises(ValueError):
                Schedule(expr,'Europe/Madrid')

    def test_missing_hour_spring_forward(self):
        c=Schedule('30 2 * * *','Europe/Madrid')
        t=datetime(2027,3,28,1,31,tzinfo=c.tz).timestamp()
        nxt=datetime.fromtimestamp(c.next_time(int(t//60)),c.tz)
        self.assertEqual((nxt.day,nxt.hour,nxt.minute),(29,2,30))


class Queue(Sandbox,unittest.TestCase):
    def setUp(self):
        self.setup_data()

    def test_merge_manifest_and_m3u(self):
        snap=self.scan()
        self.assertEqual(len(snap['rows']),2)
        row=next(x for x in snap['rows'] if x['trackId'])
        self.assertEqual(len(row['origins']),2)
        self.assertEqual(snap['manifests'][0]['unknown'],1)
        self.assertEqual(snap['manifests'][0]['found'],1)
        self.assertEqual(snap['manifests'][0]['missing'],2)
        self.assertEqual(snap['counts'],{'blocked':2})

    def test_readonly_and_limits(self):
        d=Downloads(self.data,False)
        with self.assertRaises(ValueError):
            d.configure(dict(DEFAULT,enabled=True))
        self.local.write_bytes(b'prueba')
        with self.assertRaises(ValueError):
            d.batch(self.idx,'manual',None,lambda *_:None)
        for kw in [dict(attempts=0),dict(limit=51),dict(enabled='false'),dict(cron='0 9')]:
            with self.assertRaises(ValueError):
                self.helper.configure(dict(DEFAULT,**kw))
        self.assertFalse(self.target.exists())

    def test_duplicate_slot_after_restart_and_fall_back(self):
        d=self.helper
        d.configure(dict(DEFAULT,enabled=True,cron='30 2 * * *'))
        tz=ZoneInfo('Europe/Madrid')
        first=datetime(2027,10,31,2,30,tzinfo=tz,fold=0).timestamp()
        second=datetime(2027,10,31,2,30,tzinfo=tz,fold=1).timestamp()
        self.assertEqual(second-first,3600)
        self.assertTrue(d.claim(first))
        self.assertFalse(d.claim(first+5))
        self.assertFalse(Downloads(self.data,True).claim(second))

    def test_local_recovery_and_rescan(self):
        self.local.write_bytes(b'sintetico')
        self.batch()
        self.assertEqual(self.target.read_bytes(),b'sintetico')
        self.local.write_bytes(b'otro')
        self.batch()
        self.assertEqual(self.target.read_bytes(),b'sintetico')
        self.assertEqual(len(self.scan()['rows']),1)
        self.assertEqual([x['result'] for x in self.scan()['events']],['idle','ok'])

    def test_logs_redact_secrets_and_error_count(self):
        (self.data/'logs/20270101T103000_Prueba_spotdl_000.log').write_text('Downloaded a\nSkipping b\nError secret=topsecret')
        rows=last_logs(self.data)
        self.assertNotIn('topsecret',str(rows))
        self.assertEqual((rows[0]['errors'],rows[0]['done'],rows[0]['skipped']),(1,1,1))

    def test_attempts_and_manual_retry(self):
        self.local.write_bytes(b'sintetico')
        self.helper.configure(dict(DEFAULT,attempts=2))
        with patch('downloads.publish',side_effect=ValueError('fallo simulado')):
            for _ in range(3):
                self.batch()
        row=next(x for x in self.scan()['rows'] if x['trackId'])
        self.assertEqual((row['attempts'],row['status']),(2,'stopped'))
        self.batch(row['id'])
        self.assertEqual(self.target.read_bytes(),b'sintetico')

    def test_disabled_engine_and_untrusted_paths(self):
        with patch('downloads.shutil.which',return_value='/example/spotdl'),patch('downloads.subprocess.Popen') as shell:
            self.batch()
            shell.assert_not_called()
        self.local.symlink_to(self.dir/'Dos - Grupo.flac')
        self.batch()
        self.assertFalse(self.target.exists())
        with lock(self.data), self.assertRaises(ValueError):
            self.batch()

    def test_engine_with_synthetic_data_and_allowlist(self):
        from unittest.mock import MagicMock
        program=MagicMock()
        program.__enter__.return_value=program
        program.wait.return_value=0
        program.poll.return_value=0
        calls=[]
        def fake_process(args,**kw):
            calls.append(args)
            self.assertNotIn('shell',kw)
            (kw['cwd']/'archivo.mp3').write_bytes(b'test-only')
            return program
        (self.data/'permitidos.txt').write_text(ID)
        with patch('downloads.shutil.which',return_value='/test/spotdl'),patch('downloads.subprocess.Popen',side_effect=fake_process):
            self.batch()
            self.assertEqual(len(calls),1)
            self.assertTrue(calls[0][2].endswith('/'+ID))
            self.assertEqual(self.target.read_bytes(),b'test-only')
            with self.assertRaises(ValueError):
                run_authorized(self.data,'B'*22,self.dir/'otra.mp3',Event())
            self.assertEqual(len(calls),1)

    def test_cancelled_batch(self):
        self.local.write_bytes(b'test')
        self.helper.cancel.set()
        self.batch()
        self.assertFalse(self.target.exists())

    def test_invalid_sync(self):
        self.sync.write_text('{broken')
        snap=self.scan()
        self.assertTrue(snap['warnings'])
        self.assertEqual(len(snap['rows']),1)


class Api(Sandbox,unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.setup_data()
        self.s=Service(self.root,self.data,'dummy-test-password',['/archive'],True)
        self.c=TestClient(TestServer(make_app(self.s)))
        await self.c.start_server()
        self.addAsyncCleanup(self.c.close)
        await self.s.task
        self.headers={'X-Compas':'1'}
        for name in ('configure','retry','cancel'):
            self.assertEqual((await self.c.post('/api/'+name,json={},headers=self.headers)).status,401)
        self.assertEqual((await self.c.post('/api/login',json={'password':'dummy-test-password'},headers=self.headers)).status,200)

    async def test_config_persisted_and_manual_job(self):
        self.local.write_bytes(b'recovered')
        cfg=dict(DEFAULT,cron='15 4 * * *',enabled=True)
        self.assertEqual((await self.c.post('/api/configure',json=cfg,headers=self.headers)).status,200)
        self.assertEqual(Downloads(self.data,True).config,cfg)
        self.assertEqual((await self.c.post('/api/retry',json={},headers=self.headers)).status,202)
        await self.s.task
        self.assertFalse(self.s.error)
        result=await (await self.c.get('/api/state')).json()
        self.assertEqual(result['downloads']['events'][0]['result'],'ok')
        self.assertEqual(result['missing'],[])
        self.assertEqual(self.target.read_bytes(),b'recovered')
