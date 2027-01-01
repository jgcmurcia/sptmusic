"""Pruebas sin Internet. Solo se usan datos sintéticos en directorios temporales."""
import io
import zipfile
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

HERE = Path(__file__).resolve().parents[1]
APP = HERE / 'app' if (HERE / 'app' / 'library.py').exists() else Path('/app')
sys.path.insert(0, str(APP))
from library import CAT, Document, Index, parse_catalog
from changes import Changes, lock
from server import Service, make_app


class Sandbox:
    def prepare(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'music'
        self.data = self.root.parent / 'data'
        self.root.mkdir()
        self.data.mkdir()
        self.put('Rock/Uno.mp3', b'abc')
        self.put('Pop/Dos.flac', b'xyz')
        self.put('Pop/Tres.m4a', b'cuatro')
        self.put('Rock/Mi lista.m3u8', '#EXTM3U\n#EXTINF:3,Uno\nUno.mp3\n#EXTINF:3,Uno\n./Uno.mp3\n../Pop/Dos.flac\n')

    def put(self, rel, content):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        return path

    def scan(self, deep=False):
        self.idx = Index(self.root, self.data, ['/old/audio', 'X:/Music'])
        result = self.idx.run(deep)
        self.edit = Changes(self.idx, True)
        return result

    def operation(self, action, key='Rock/Mi lista.m3u8', **other):
        body = dict(mode=action, path=key, **other)
        if action in ('fix', 'clean', 'prune', 'manual', 'catalog'):
            body['rev'] = self.edit.detail(key)['rev']
        view, _, _ = self.edit.plan(body)
        body['sign'] = view['sign']
        return body, view


class Files(Sandbox, unittest.TestCase):
    def setUp(self):
        self.prepare()

    def test_duplicates_keep_first_and_extinf_and_restore(self):
        s = self.scan()
        self.assertEqual(len(s['repeats']), 1)
        self.assertEqual(s['repeats'][0]['first'], 3)
        body, preview = self.operation('clean')
        p = self.root / body['path']
        before = p.read_bytes()
        self.assertEqual(preview['after'], '#EXTM3U\n#EXTINF:3,Uno\nUno.mp3\n../Pop/Dos.flac\n')
        self.assertEqual(preview['removed'], 2)
        record = self.edit.apply(body)
        self.assertEqual(p.read_text(), preview['after'])
        restore, _ = self.operation('restore', id=record['id'])
        self.edit.apply(restore)
        self.assertEqual(p.read_bytes(), before)
        self.assertEqual(len(self.edit.history()), 2)
        self.assertEqual((self.root/'Rock/Uno.mp3').read_bytes(), b'abc')

    def test_cache_size_filter_hardlinks_and_content(self):
        self.put('Pop/También.mp3', b'abc')
        os.link(self.root/'Rock/Uno.mp3', self.root/'Pop/enlace.mp3')
        self.assertEqual(self.scan()['pending'], 4)
        s = self.scan(True)
        self.assertEqual(s['pending'], 0)
        self.assertEqual(len(s['copies']), 1)
        group = s['copies'][0]
        self.assertEqual((group['extra'],group['links']), (3,1))
        self.assertEqual(group['sha'], hashlib.sha256(b'abc').hexdigest())
        with patch('library.file_hash', side_effect=AssertionError):
            self.assertEqual(self.scan(True)['copies'], s['copies'])
        self.put('Pop/También.mp3', b'new')
        self.assertEqual(self.scan()['pending'], 1)
        self.assertEqual(self.scan(True)['copies'][0]['extra'], 0)

    def test_path_aliases_windows_and_file_uri(self):
        self.put('Pop/Con tilde á.mp3', b'otro')
        self.put('Pop/Prueba.M3U', 'X:\\Music\\Rock\\Uno.mp3\n/old/audio/Rock/Uno.mp3\n'
                 'file:///music/Pop/Con%20tilde%20%C3%A1.mp3\nCon%20tilde%20%C3%A1.mp3\n'
                 '/etc/passwd\nhttps://invalid.local/Uno.mp3\n../../escape.mp3\n')
        self.scan()
        entries = self.edit.detail('Pop/Prueba.M3U')['entries']
        self.assertEqual([x['kind'] for x in entries], ['ok']*4+['external','url','external'])
        self.assertEqual([x['first'] for x in entries], [None,1,None,3,None,None,None])
        body, view = self.operation('clean', 'Pop/Prueba.M3U')
        self.assertIn('https://invalid.local/Uno.mp3', view['after'])
        self.assertIn('../../escape.mp3', view['after'])

    def test_old_path_fix_and_ambiguous_names(self):
        self.put('Rap/Uno.mp3', b'otra')
        self.put('nueva.m3u', 'antiguo/Uno.mp3\nantes/Dos.flac\nPop/tres.M4A\nsin.wav\n')
        s = self.scan()
        self.assertEqual([x['fix'] for x in s['missing']], ['', 'Pop/Dos.flac','Pop/Tres.m4a',''])
        body, view = self.operation('fix', 'nueva.m3u')
        self.assertEqual(view['missing'],2)
        self.edit.apply(body)
        _, view = self.operation('prune', 'nueva.m3u')
        self.assertEqual(view['after'], 'Pop/Dos.flac\nPop/Tres.m4a\n')

    def test_playlist_equality_by_order_and_sharing(self):
        self.put('Prueba.m3u','Rock/Uno.mp3\nPop/Dos.flac\n')
        self.put('Pop/Orden.m3u','Dos.flac\n../Rock/Uno.mp3\n')
        self.put('Pop/otra.m3u','Dos.flac\n')
        self.put('Pop/otra.local.m3u','./Dos.flac\n')
        s = self.scan()
        self.assertEqual(sorted(g['ordered'] for g in s['same']),[False,True])
        self.assertEqual(len(s['shared']),2)
        self.assertEqual(len(s['repeats']),1)

    def test_merge_and_inventory(self):
        self.put('Pop/Extra.m3u', 'Dos.flac\nTres.m4a')
        self.put('Pop/#pista.mp3', b'z')
        self.scan()
        body, view = self.operation('merge','Pop/unida.m3u8',paths=['Rock/Mi lista.m3u8','Pop/Extra.m3u'])
        self.assertEqual(view['after'], '#EXTM3U\n#EXTINF:3,Uno\n../Rock/Uno.mp3\nDos.flac\nTres.m4a\n')
        self.edit.apply(body)
        with self.assertRaises(ValueError):
            self.edit.apply(body)
        _, v = self.operation('inventory','Pop/Pop.local.m3u')
        self.assertIn('./#pista.mp3', v['after'])
        self.assertEqual(v['entries'],3)
        _, v = self.operation('inventory','Biblioteca.local.m3u')
        self.assertEqual(v['entries'],4)
        with self.assertRaises(ValueError):
            self.operation('inventory','Pop/Extra.m3u')

    def test_legacy_encodings_and_endings(self):
        for k, enc in enumerate(['cp1252','utf-8-sig','utf-8']):
            text = '#EXTM3U\r\n# Canción\r\nRock/Uno.mp3\r\nRock/Uno.mp3\r\n'
            p = self.put(f'lista{k}.m3u', text.encode(enc))
            self.scan()
            body, _ = self.operation('clean',p.name)
            self.edit.apply(body)
            self.assertEqual(p.read_bytes(), text[:-len('Rock/Uno.mp3\r\n')].encode(enc))

    def test_hls_ignored_and_nonstandard_tags_protected(self):
        self.put('stream.m3u8','#EXTM3U\n#EXT-X-VERSION:3\nsegment.ts\n')
        self.put('custom.m3u','#EXTM3U\n#EXTVLCOPT:test\nRock/Uno.mp3\nRock/Uno.mp3\n')
        result = self.scan()
        self.assertEqual(len(result['warnings']),1)
        self.assertEqual(len(result['docs']),2)
        with self.assertRaises(ValueError):
            self.operation('clean','custom.m3u')

    def test_symlinks_paths_non_lists(self):
        outside = self.root.parent/'outside.m3u'
        outside.write_text('no cambiar')
        (self.root/'enlace.m3u').symlink_to(outside)
        (self.root/'dir').symlink_to(self.data,target_is_directory=True)
        s = self.scan()
        self.assertEqual(len(s['docs']),1)
        for key in ['dir/x.m3u','enlace.m3u','../outside.m3u','/abs.m3u','Rock/Uno.mp3','x\\p.m3u',
                    'Rock//bad.m3u','@catalog','../data/clave']:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.operation('create',key,text='cambio')
        self.assertEqual(outside.read_text(),'no cambiar')

    def test_ro_stale_revision_lock_and_tamper(self):
        self.scan()
        body, _ = self.operation('clean')
        with self.assertRaises(ValueError):
            Changes(self.idx, False).apply(body)
        with lock(self.data), self.assertRaises(ValueError):
            self.edit.apply(body)
        with self.assertRaises(ValueError):
            self.edit.apply(dict(body, sign='otro'))
        p = self.put(body['path'], 'cambio desde fuera')
        with self.assertRaises(ValueError):
            self.edit.apply(body)
        self.assertEqual(p.read_text(),'cambio desde fuera')

    def test_catalog_crlf_comments_and_cli_compatibility(self):
        rows = parse_catalog((APP/'defaults.txt').read_text())
        self.assertEqual(len(rows),0)
        self.scan()
        catalog='# test\r\nGimnasio|https://open.spotify.com/playlist/AB123|Rock\r\n'
        body, _ = self.operation('catalog', CAT, text=catalog)
        Changes(self.idx,False).apply(body)
        self.assertEqual(self.edit.detail(CAT)['rows'][0]['folder'],'Rock')
        env=dict(os.environ, MUSIC_ROOT=str(self.root), STATE_ROOT=str(self.data),
                 PLAYLIST_FILE=str(self.data/'playlists.txt'), REQUIRE_MOUNTPOINT='',MUSIC_READ_ONLY='false')
        cli=['bash',str(APP/'spotify_manager_v2.sh')]
        self.assertIn('Gimnasio',subprocess.check_output(cli+['--list'],env=env,text=True))
        subprocess.run(cli+['--m3u-all'],env=env,check=True,capture_output=True)
        self.assertIn('Uno.mp3',(self.root/'Rock/Rock.local.m3u').read_text())
        self.assertEqual((self.root/'Rock/Mi lista.m3u8').read_text().count('Uno.mp3'),2)

    def test_reject_bad_config(self):
        for line in ['Uno|https://example.com','a|https://open.spotify.com/playlist/x|../b',
                     'nohayurl','a|https://open.spotify.com/playlist/xyz|a|x',
                     'a|https://open.spotify.com/playlist/x\nb|https://open.spotify.com/playlist/b|a']:
            with self.assertRaises(ValueError):
                parse_catalog(line)

    def test_zip_contains_only_corrected_lists(self):
        self.put('Pop/Bien.m3u','Dos.flac')
        self.put('Pop/Especial.m3u','#EXTVLCOPT:test\nDos.flac\nDos.flac')
        self.scan()
        raw=Changes(self.idx,False).cleaned_zip()
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            self.assertEqual(z.namelist(), ['Rock/Mi lista.m3u8'])
            self.assertEqual(z.read(z.namelist()[0]).count(b'Uno.mp3'),1)
        self.assertEqual((self.root/'Rock/Mi lista.m3u8').read_bytes().count(b'Uno.mp3'),2)

    def test_restored_file_during_preview_is_not_pruned(self):
        self.put('antes.m3u', 'Rock/nueva.mp3\nRock/Uno.mp3\n')
        self.scan()
        body, preview = self.operation('prune','antes.m3u')
        self.assertEqual(preview['removed'],1)
        self.put('Rock/nueva.mp3', b'abc')
        with self.assertRaises(ValueError):
            self.edit.apply(body)
        self.assertIn('nueva.mp3',(self.root/'antes.m3u').read_text())

    def test_changed_inventory_after_preview(self):
        self.scan()
        body, _ = self.operation('inventory','Rock/Rock.local.m3u')
        self.put('Rock/mas.wav',b'mas')
        with self.assertRaises(ValueError):
            self.edit.apply(body)
        self.assertFalse((self.root/'Rock/Rock.local.m3u').exists())

    def test_linked_audio_not_pruned(self):
        (self.root/'Rock/enlace.mp3').symlink_to(self.root/'Rock/Uno.mp3')
        self.put('prueba.m3u','Rock/enlace.mp3\n')
        self.scan()
        _, view=self.operation('prune','prueba.m3u')
        self.assertEqual(view['external'],1)
        self.assertFalse(view['changed'])

    def test_restore_detects_bad_backup(self):
        self.scan()
        body, _ = self.operation('clean')
        rec = self.edit.apply(body)
        (self.data/'backups'/(rec['id']+'.bak')).write_bytes(b'damaged')
        with self.assertRaises(ValueError):
            self.operation('restore',id=rec['id'])


class HTTP(Sandbox, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.prepare()
        self.s = Service(self.root,self.data,'dummy-test-password',['/old/audio'],True)
        self.c = TestClient(TestServer(make_app(self.s)))
        await self.c.start_server()
        self.addAsyncCleanup(self.c.close)
        await self.s.task
        self.headers={'X-Compas':'1'}

    async def login(self):
        res=await self.c.post('/api/login',json={'password':'dummy-test-password'},headers=self.headers)
        self.assertEqual(res.status,200)
        self.assertTrue(res.cookies['compas']['httponly'])

    async def test_access(self):
        self.assertEqual((await self.c.get('/api/state')).status,401)
        self.assertEqual((await self.c.get('/healthz')).status,200)
        for url in ('/','/app.js','/app.css','/mark.svg'):
            self.assertEqual((await self.c.get(url)).status,200)
        self.assertEqual((await self.c.get('/server.py')).status,404)
        self.assertEqual((await self.c.post('/api/login', json={'password':'x'})).status,400)
        self.assertEqual((await self.c.post('/api/login', json={'password':'x'}, headers=self.headers)).status,401)
        await self.login()
        self.assertEqual((await self.c.post('/api/scan', json={}, headers={**self.headers,'Origin':'https://example.org'})).status,400)
        self.assertEqual((await self.c.post('/api/logout', json={}, headers=self.headers)).status,200)
        self.assertEqual((await self.c.get('/api/status')).status,401)

    async def test_http_flow(self):
        await self.login()
        state=await (await self.c.get('/api/state')).json()
        self.assertEqual(len(state['repeats']),1)
        z = await self.c.get('/api/clean.zip')
        self.assertEqual(z.content_type,'application/zip')
        self.assertTrue(zipfile.is_zipfile(io.BytesIO(await z.read())))
        entry=state['docs'][0]
        detail=await (await self.c.get('/api/detail',params={'path':entry['path']})).json()
        body=dict(mode='clean',path=entry['path'],rev=detail['rev'])
        preview=await (await self.c.post('/api/preview',json=body,headers=self.headers)).json()
        self.assertTrue(preview['changed'])
        body['sign']=preview['sign']
        self.assertEqual((await self.c.post('/api/apply',json=body,headers=self.headers)).status,200)
        state=await (await self.c.get('/api/state')).json()
        self.assertEqual(len(state['repeats']),0)
        self.assertEqual(len(state['history']),1)
        self.assertEqual((await self.c.post('/api/apply',json=body,headers=self.headers)).status,409)
        self.assertEqual((await self.c.post('/api/scan',json={'deep':True},headers=self.headers)).status,202)
        await self.s.task
        self.assertFalse(self.s.error)
        self.assertEqual(self.s.idx.summary['pending'],0)


if __name__ == '__main__':
    unittest.main()
