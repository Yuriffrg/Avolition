"""The packaged Avolition Cinema 4D plugin (Stager + export bridge) without native Cinema APIs."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from bundle_c4d_plugin import EXPORT_MODULES, bundle

SOURCE = Path(__file__).resolve().parents[1]
STAGER = SOURCE.parent / 'stager'
EXPORT_ID = 1066202606


@unittest.skipUnless((STAGER / 'Avolition.pyp').is_file(), 'sibling stager checkout not present')
class C4DPluginBundleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.target = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def make(self):
        return bundle(SOURCE, self.target, STAGER, include_viewer_runtime=False)

    def test_bundle_is_one_plugin_with_export_modules_and_stager(self):
        output = self.make()
        self.assertEqual(output.name, 'Avolition')
        self.assertEqual([p.name for p in output.glob('*.pyp')], ['Avolition.pyp'])
        self.assertTrue((output / 'whitehound_camera' / 'export_bridge.py').is_file())
        self.assertTrue((output / 'viewer' / 'resources' / 'app' / 'main.cjs').is_file())
        self.assertTrue((output / 'LICENSE').is_file() and (output / 'EXPORT_BRIDGE.txt').is_file())
        for name in EXPORT_MODULES:
            self.assertEqual((output / 'whitehound_c4d' / name).read_bytes(), (SOURCE / 'owpreview' / name).read_bytes())
        for private in ('.git', 'CLAUDE.md', 'temp', 'library', '.gitignore'):
            self.assertFalse((output / private).exists(), private)

    def test_bundle_refuses_legacy_folders_without_deleting_them(self):
        for legacy in ('Whitehound C4D Bridge', 'Avolition C4D Bridge', 'Avolition Stager'):
            with self.subTest(legacy=legacy), tempfile.TemporaryDirectory() as temp:
                folder = Path(temp) / legacy
                folder.mkdir()
                (folder / 'keep.txt').write_text('existing user content', encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'older ' + legacy):
                    bundle(SOURCE, temp, STAGER, include_viewer_runtime=False)
                self.assertEqual((folder / 'keep.txt').read_text(encoding='utf-8'), 'existing user content')

    def test_bundle_requires_the_viewer_runtime_for_releases(self):
        with tempfile.TemporaryDirectory() as stager:
            (Path(stager) / 'Avolition.pyp').write_text('', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'viewer runtime is missing'):
                bundle(SOURCE, self.target, stager)

    def test_packaged_entry_registers_export_bridge_from_bundled_modules(self):
        output = self.make()
        registered = []
        def register(ident, *args):
            registered.append(ident)
            return True
        fake = SimpleNamespace(GetC4DVersion=lambda: 2026302, MSG_TIMER=100, PLUGINTYPE_MATERIAL=3, PLUGINTYPE_ANY=0,
            plugins=SimpleNamespace(MessageData=object, FindPlugin=lambda *a: object(), RegisterMessagePlugin=register))
        stager_part = SimpleNamespace(plugin_message=lambda *a: False, register=lambda root: True)
        saved = {k: v for k, v in sys.modules.items() if k.startswith(('whitehound_c4d', 'whitehound_camera'))}
        for key in saved:
            del sys.modules[key]
        try:
            with patch.dict(sys.modules, {'c4d': fake, 'whitehound_camera.plugin': stager_part}), \
                    patch.object(sys, 'path', list(sys.path)), redirect_stdout(StringIO()) as stdout:
                entry = runpy.run_path(str(output / 'Avolition.pyp'), run_name='__main__')
                bridge = sys.modules['whitehound_camera.export_bridge']
                loaded = Path(sys.modules['whitehound_c4d.c4d_bridge'].__file__).resolve()
                caps = bridge.capabilities()
                version = sys.modules['whitehound_camera'].__version__
        finally:
            for key in [k for k in sys.modules if k.startswith(('whitehound_c4d', 'whitehound_camera'))]:
                del sys.modules[key]
            sys.modules.update(saved)
        self.assertEqual(registered, [EXPORT_ID])
        self.assertTrue(entry['_export_registered'])
        self.assertEqual(loaded, (output / 'whitehound_c4d' / 'c4d_bridge.py').resolve())
        self.assertEqual((caps['bridgeVersion'], caps['bridgeName'], caps['pluginPath']), (version, 'Avolition', str(output)))
        self.assertTrue(caps['octane'] and caps['stagerRig'] and caps['stagerSourceLibrary'])
        self.assertEqual(stdout.getvalue(), '')


if __name__ == '__main__':
    unittest.main()
