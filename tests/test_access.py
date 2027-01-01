"""Verifica los permisos reales, el modo protegido y la limpieza tras errores."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

HERE = Path(__file__).resolve().parents[1]
APP = HERE/'app' if (HERE/'app/library.py').exists() else Path('/app')
sys.path.insert(0,str(APP))
from access import configured_write, probe
from server import Service, make_app


class AccessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root/'Prueba').mkdir()
        (self.root/'Prueba/original.m3u').write_bytes(b'original')

    def test_write_default_and_explicit_readonly(self):
        with patch.dict(os.environ, clear=True):
            self.assertTrue(configured_write())
            os.environ['MUSIC_READ_ONLY'] = 'true'
            self.assertFalse(configured_write())
            os.environ['MUSIC_READ_ONLY'] = 'invalid'
            self.assertFalse(configured_write())

    def test_subfolder_and_cleanup(self):
        self.assertTrue(probe(self.root, 'Prueba', True)['ok'])
        self.assertEqual(list((self.root/'Prueba').iterdir()),[self.root/'Prueba/original.m3u'])
        self.assertEqual((self.root/'Prueba/original.m3u').read_bytes(),b'original')

    def test_readonly_never_creates_probes(self):
        with patch('access.os.open') as op:
            self.assertFalse(probe(self.root,'.',False)['ok'])
            op.assert_not_called()
        with patch('access.mount_allows_write',return_value=False):
            self.assertFalse(probe(self.root,'.',True)['ok'])

    def test_refuse_directory_escape_and_links(self):
        (self.root/'link').symlink_to(self.root/'Prueba',target_is_directory=True)
        for key in ['..','link','/tmp','Prueba/../../otra']:
            with self.assertRaises(ValueError):
                probe(self.root,key,True)

    def test_cleanup_if_replace_fails(self):
        with patch('access.os.replace',side_effect=PermissionError(13,'Denied')):
            ret=probe(self.root,'.',True)
            self.assertFalse(ret['ok'])
            self.assertIn('UID',ret['message'])
        self.assertFalse(list(self.root.glob('.spt-probe-*')))


class PermissionsAPI(unittest.IsolatedAsyncioTestCase):
    async def test_authenticated_indexed_folder_only(self):
        with tempfile.TemporaryDirectory() as path:
            music=Path(path)/'music'
            (music/'Discos').mkdir(parents=True)
            data=Path(path)/'data'
            service=Service(music,data,'dummy-test-password',[],True)
            async with TestClient(TestServer(make_app(service))) as client:
                await service.task
                headers={'X-Compas':'1'}
                async def check(folder):
                    return await client.post('/api/probe',headers=headers,json={'folder':folder})
                self.assertEqual((await check('.')).status,401)
                await client.post('/api/login',headers=headers,json={'password':'dummy-test-password'})
                self.assertEqual((await check('../data')).status,400)
                self.assertTrue((await (await check('Discos')).json())['ok'])
                self.assertFalse(list(music.rglob('.spt-probe-*')))
