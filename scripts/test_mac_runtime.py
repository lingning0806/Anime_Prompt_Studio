"""No process or service is started. Run with python3 -B scripts/test_mac_runtime.py."""
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if os.name == 'posix':
    import studio_mac as mac


@unittest.skipUnless(os.name == 'posix', 'Uses POSIX locks')
class Launcher(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / 'run').mkdir()
        self.old = self.root / '原版 Studio'
        self.local = self.root / 'Studio'
        for folder in (self.old, self.local):
            (folder / 'config').mkdir(parents=True)
            (folder / 'Qwen_Prompt_Helper.py').touch()
        (self.root/'original.path').write_text(str(self.old))
        (self.local/'studio_mac.py').touch()
        self.engine = self.root/'本地引擎 test'
        self.engine.mkdir()
        (self.engine/'main.py').touch()
        self.python = self.root/'.venv/bin/python'
        self.python.parent.mkdir(parents=True)
        self.python.touch(mode=0o700)
        self.cfg = self.local/'config/studio_config.json'
        self.cfg.write_text(json.dumps({'port':20003, 'comfy_root':'../本地引擎 test',
                                       'comfy_url':'http://127.0.0.1:20004'}))
        env = patch.multiple(mac, ROOT=self.root.resolve(), REGISTRY=self.root/'user settings/runtime.path')
        env.start()
        self.addCleanup(env.stop)

    def test_profiles_are_opt_in(self):
        self.assertEqual(mac.profile(self.old), 'original')
        self.assertEqual(mac.profile(self.local), 'local')
        self.assertEqual(mac.profile(self.root), '')
        with self.assertRaises(ValueError):
            mac.launch('other')

    def test_registration_and_relocation(self):
        with patch.dict(os.environ, {"XINGYING_RUNTIME_ROOT": ""}):
            self.assertIsNone(mac.discover(self.old))
            mac.register(self.root)
            self.assertEqual(mac.discover(self.old), self.root)
            self.assertEqual(mac.discover(self.local), self.root)
            self.assertEqual(mac.local_port(), 20003)
            self.assertEqual(mac.comfy_port(), 20004)
            self.assertEqual(mac.engine_paths(mac.settings(self.local)), (self.engine, self.engine))
            self.assertEqual(mac.engine_paths({"comfy_root": "/stale/" + self.engine.name})[0], self.engine)
            self.assertIn(str(self.engine / "main.py"), mac.service_args("comfy", 20004))
            with patch.dict(os.environ, {"XINGYING_RUNTIME_ROOT":"../another"}):
                self.assertEqual(mac.discover(self.local), self.root/'another')
            (self.root/'original.path').write_text(self.old.name)
            self.assertEqual(mac.original(), self.old)

    def test_custom_ports_and_reject_remote(self):
        with patch.object(mac,'start') as start:
            self.assertEqual(mac.run("local"),"http://127.0.0.1:20003/workbench.html")
            self.assertEqual(start.call_args_list[0].args[:2],("comfy",20004))
            for url in ("http://example.org:8188", "http://127.0.0.1:20003"):
                self.cfg.write_text(json.dumps({"comfy_url":url,"port":20003}))
                with self.assertRaises((RuntimeError,ValueError)):
                    mac.launch("local")
            self.assertEqual(start.call_count,2)

    def test_switch_requires_local_origin(self):
        host = '127.0.0.1:18319'
        request = SimpleNamespace(client_address=('127.0.0.1', 51111),
            server=SimpleNamespace(server_port=18319, server_address=('127.0.0.1', 18319)),
            headers={'Host':host, 'Origin':'http://'+host, 'X-Studio-Switch':'1'})
        self.assertTrue(mac.allowed_switch(request))
        request.headers['Origin'] = 'http://127.0.0.1:8199'
        self.assertFalse(mac.allowed_switch(request))
        request.headers['Origin'] = 'http://'+host
        request.client_address = ('192.0.2.1', 51111)
        self.assertFalse(mac.allowed_switch(request))

    def test_process_identity(self):
        prefix='Sat Dec 12 13:04:39 2026'
        record = {'pid':1234,'identity':prefix+'     (python3.12)','port':8199}
        (self.root/'run/original.json').write_text(json.dumps(record))
        cmd = prefix + '     /Python.app/Contents/MacOS/Python -u ' + ' '.join(mac.service_args('original',8199))
        with patch.object(mac,'process_identity',return_value=cmd) as check:
            self.assertEqual(mac.owner('original'),1234)
            check.return_value = cmd.replace('13:04:39','13:04:40')
            self.assertIsNone(mac.owner('original'))
            check.return_value = cmd.replace('原版 Studio','other')
            self.assertIsNone(mac.owner('original'))

    def test_queue_protection(self):
        with patch.object(mac,'owner',return_value=1234), patch.object(mac,'listening',return_value=True), \
             patch.object(mac,'comfy_ready',return_value=True), patch.object(mac,'get') as query, \
             patch.object(mac.os,'kill') as kill:
            for key in ('queue_running','queue_pending'):
                query.return_value = {key:[1]}
                with self.assertRaisesRegex(RuntimeError,'任务'):
                    mac.stop()
            kill.assert_not_called()

    def test_existing_port(self):
        with patch.object(mac,'listening',return_value=True), patch.object(mac.subprocess,'Popen') as spawn:
            mac.start('local',18319,self.python,self.local,lambda:True)
            with self.assertRaisesRegex(RuntimeError,'占用'):
                mac.start('local',18319,self.python,self.local,lambda:False)
            spawn.assert_not_called()

    def test_new_profile_requires_base_but_not_optional_loras(self):
        config = {'port':18319,'comfy_url':'http://127.0.0.1:18318','comfy_root':'../本地引擎 test','checkpoint_name':'a',
                  'anima_qwen3_te_name':'b','anima_vae_name':'c'}
        path = self.local/'config/studio_config.json'
        path.write_text(json.dumps(config))
        with patch.object(mac,'start') as start:
            with self.assertRaisesRegex(RuntimeError,'模型缺失'):
                mac.launch('local')
            start.assert_not_called()
            for cat, f in [('diffusion_models','a'), ('text_encoders','b'), ('vae','c')]:
                d=self.engine/'models'/cat
                d.mkdir(parents=True)
                (d/f).write_bytes(b'fixture')
            self.assertEqual(mac.run('local'),'http://127.0.0.1:18319/workbench.html')
            self.assertEqual(start.call_count,2)
            self.assertEqual(json.loads(path.read_text()),config)


if __name__ == '__main__':
    unittest.main()
