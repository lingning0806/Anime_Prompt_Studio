"""Offline regression tests for the three release formats. No user data is packed."""
import hashlib
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_release_packages as build


class ReleasePackages(unittest.TestCase):
    def put(self, rel, content=b'fixture'):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        mock = patch.object(build, 'REPO_ROOT', str(self.root))
        mock.start()
        self.addCleanup(mock.stop)
        for rel in build.COMMON | build.FULL | build.WINDOWS | build.MACOS | {'studio_web/'+x for x in build.WEB}:
            content = b'{}' if rel.endswith('.json') else b'example\r\nline\n'
            self.put(rel,content)
        public = {
            'data/角色预设库.json': b'{"categories":[]}',
            'data/selected_tags.csv': b'tag,value\n',
            'assets/char_previews/demo.jpg': b'public',
            'config/studio_config.example.json': b'{}',
        }
        entries = []
        for rel, data in public.items():
            self.put(rel,data)
            entries.append(hashlib.sha256(data).hexdigest()+'  '+rel)
        self.put(build.CATALOG, ('\n'.join(entries)+'\n').encode())
        for rel in ('share_releases/v1.2.3/latest.json','share_releases/v1.2.3/old.zip',
                    'dist/nested/previous.zip','archives/old/readme.txt','previous.zip','_backup/data.json',
                    'config/studio_config.json','studio_state.json','characters.json','config/api_key.json',
                    'config/original.path','config/profile.local.json','.env','sessions/a.sqlite',
                    'data/custom.json','Studio/user.json','models/loras/hidden.safetensors',
                    'assets/char_previews/other.jpg','assets/pose_atlas/thumbs/private.png',
                    'packs/private/data.json','packs/_example_pack/secret.bin','unknown.command',
                    'studio_web/static/old.zip','studio_web/extra.js','nested/run.BAT','scripts/work.sh'):
            self.put(rel,b'NEVER_INCLUDE')

    def test_announcement_notes(self):
        item = {"id": "v1.2.3-release", "body": "本次更新", "body_en": "Changes", "body_ja": "変更点"}
        path = self.put("data/announcements.json", json.dumps({"announcements": [item]}).encode())
        notes = build.release_notes("1.2.3")
        for key in ("body", "body_en", "body_ja"):
            self.assertIn(item[key], notes)
        with self.assertRaises(ValueError):
            build.release_notes("1.2.4")
        path.write_text(json.dumps({"announcements": [item, item]}), encoding="utf-8")
        with self.assertRaises(ValueError):
            build.release_notes("1.2.3")

    def test_formats_and_integrity(self):
        for mode in ('windows','macos','patch'):
            with self.subTest(mode=mode):
                out = self.root/'share_releases/v9'/f'{mode}.zip'
                out.parent.mkdir(exist_ok=True)
                n, digest = build.write_zip(str(out),mode)
                self.assertEqual(hashlib.sha256(out.read_bytes()).hexdigest(),digest)
                with zipfile.ZipFile(out) as z:
                    self.assertIsNone(z.testzip())
                    self.assertEqual(n,len(z.namelist()))
                    names = {x.split('/',1)[1] for x in z.namelist()}
                    self.assertEqual(len(names),n)
                    self.assertIn('data/角色预设库.json',names)
                    self.assertEqual('assets/char_previews/demo.jpg' in names,mode!='patch')
                    self.assertEqual('data/selected_tags.csv' in names,mode!='patch')
                    self.assertEqual(names & build.WINDOWS,build.WINDOWS if mode=='windows' else set())
                    self.assertEqual(names & build.MACOS,build.MACOS if mode=='macos' else set())
                    for entry in z.infolist():
                        raw=z.read(entry)
                        self.assertNotIn(b'NEVER_INCLUDE',raw)
                        executable=entry.filename.endswith(('.command','.sh'))
                        self.assertEqual(bool(entry.external_attr>>16 & stat.S_IXUSR),executable)
                        if executable:
                            self.assertNotIn(b'\r',raw)
                        if entry.filename.endswith('.bat'):
                            self.assertNotIn(b'\n',raw.replace(b'\r\n',b''))
                self.assertEqual(build.write_zip(str(out),mode),(n,digest))

    def test_customized_preset_never_published(self):
        rel='data/角色预设库.json'
        public=(self.root/rel).read_bytes()
        self.put(rel,b'{"categories":["private"]}')
        out=self.put('existing.zip',b'old archive')
        with self.assertRaisesRegex(ValueError,'Unreviewed'):
            build.write_zip(str(out),'patch')
        self.assertEqual(out.read_bytes(),b'old archive')
        self.put('.release-base/'+rel,public)
        build.write_zip(str(out),'patch')
        with zipfile.ZipFile(out) as z:
            self.assertEqual(z.read(build.TOP_PREFIX+'/'+rel),public)

    def test_filled_in_example_rejected(self):
        self.put('config/studio_config.example.json',b'{"api_key":"NEVER_INCLUDE"}')
        with self.assertRaisesRegex(ValueError,'Unreviewed'):
            build.write_zip(str(self.root/'bad.zip'),'windows')

    def test_symlink_and_changed_preview_rejected(self):
        path=self.put('assets/char_previews/demo.jpg',b'private')
        with self.assertRaisesRegex(ValueError,'Unreviewed'):
            build.write_zip(str(self.root/'bad.zip'),'macos')
        path.unlink()
        try:
            path.symlink_to(self.root/'.env')
        except OSError:
            self.skipTest('Missing OS symlink support')
        with self.assertRaisesRegex(ValueError,'Symlink'):
            build.write_zip(str(self.root/'bad.zip'),'windows')

    def test_manifest_cannot_add_archives_or_models(self):
        for rel in ('../config/studio_config.json','share_releases/old.zip','models/model.pt','assets/private/one.safetensors'):
            self.put(build.CATALOG,('0'*64+'  '+rel).encode())
            with self.assertRaises(ValueError):
                list(build.iter_repo_files('patch'))


if __name__ == '__main__':
    unittest.main()
