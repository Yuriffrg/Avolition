"""tools/update_app.py refreshes an installed app folder without touching the runtime or user data."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE / 'tools'))
from update_app import MANAGED, update  # noqa: E402


@unittest.skipUnless((SOURCE.parent / 'stager' / 'Avolition.pyp').is_file(), 'sibling stager checkout not present')
class UpdateAppTests(unittest.TestCase):
    def test_update_replaces_shipped_parts_and_keeps_runtime_and_user_data(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            app, backup, core = temp/'app', temp/'backup', temp/'owio-core.exe'
            core.write_bytes(b'new core')
            for name, data in {'Avolition.exe': b'runtime', 'resources.pak': b'pak', 'library/hero/model.owmdl': b'asset',
                               'toolchain/active.json': b'{}', 'resources/backend/owio-core.exe': b'old core',
                               'resources/web/old.js': b'old', 'Cinema 4D/Avolition C4D Bridge/old.pyp': b'old',
                               'BUILD.json': json.dumps({'app': 'Avolition', 'version': '0.8.39', 'electron': '44.4.3'}).encode()}.items():
                (app/name).parent.mkdir(parents=True, exist_ok=True)
                (app/name).write_bytes(data)
            version = update(SOURCE, app, core, staging=temp/'stage', backup=backup, include_viewer_runtime=False)
            expected = json.loads((SOURCE/'desktop/package.json').read_text(encoding='utf-8'))['version']
            self.assertEqual(version, expected)
            for name, data in {'Avolition.exe': b'runtime', 'resources.pak': b'pak', 'library/hero/model.owmdl': b'asset',
                               'toolchain/active.json': b'{}', 'resources/backend/owio-core.exe': b'new core'}.items():
                self.assertEqual((app/name).read_bytes(), data, name)
            for name in MANAGED:
                self.assertTrue((app/name).exists(), name)
            self.assertEqual((app/'resources/web/index.html').read_bytes(), (SOURCE/'web/index.html').read_bytes())
            self.assertFalse((app/'resources/web/old.js').exists())
            self.assertFalse((app/'Cinema 4D/Avolition C4D Bridge').exists())
            self.assertTrue((app/'Cinema 4D/Avolition/Avolition.pyp').is_file())
            self.assertFalse((app/'source/.venv').exists() or (app/'source/temp').exists())
            info = json.loads((app/'BUILD.json').read_text(encoding='utf-8'))
            self.assertEqual((info['version'], info['electron'], info['backend']), (expected, '44.4.3', 'go'))
            self.assertEqual((backup/'resources/backend/owio-core.exe').read_bytes(), b'old core')
            self.assertTrue((backup/'Cinema 4D/Avolition C4D Bridge/old.pyp').is_file())
            self.assertFalse((temp/'stage').exists())

    def test_refuses_a_folder_that_is_not_an_install(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(SystemExit):
                update(SOURCE, temp, Path(temp)/'core.exe')


if __name__ == '__main__':
    unittest.main()
