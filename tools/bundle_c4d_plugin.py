"""Assemble the single Avolition Cinema 4D plugin: Avolition Stager plus the export bridge.

The plugin source is the Stager project (sibling folder `stager`, entry Avolition.pyp). The export bridge's
modules are Avolition's owpreview/c4d_*.py, copied into the plugin as the `whitehound_c4d` package
(its name stays stable so existing exports and mailbox discovery remain compatible).
"""
from pathlib import Path
import shutil

PLUGIN_FOLDER = 'Avolition'
EXPORT_MODULES = ('c4d_bridge.py', 'c4d_scene.py', 'c4d_octane.py', 'c4d_motion.py', 'c4d_pov.py',
                  'c4d_stager.py', 'c4d_cleanup.py')
LEGACY_FOLDERS = ('Whitehound C4D Bridge', 'Avolition C4D Bridge', 'Avolition Stager', 'Whitehound Camera Studio')
VIEWER_RUNTIME = Path('viewer') / 'Avolition Stager.exe'


def bundle(source, target, stager=None, *, include_viewer_runtime=True):
    source, target = Path(source), Path(target)
    stager = Path(stager) if stager else source.parent/'stager'
    if not (stager/'Avolition.pyp').is_file():
        raise ValueError(f'Avolition Stager source with Avolition.pyp not found at {stager}.')
    for legacy in LEGACY_FOLDERS:
        if (target/legacy).exists():
            raise ValueError(f'Use a fresh plugin bundle destination: it contains an older {legacy} folder.')
    destination = target/PLUGIN_FOLDER
    if destination.exists():
        raise ValueError('Use a fresh plugin bundle destination: it already contains an Avolition folder.')
    if include_viewer_runtime and not (stager/VIEWER_RUNTIME).is_file():
        raise ValueError(f'The prebuilt Stager viewer runtime is missing: {stager/VIEWER_RUNTIME}.')
    ignore = ['.git', '.gitignore', '.gitattributes', '__pycache__', '*.pyc', 'temp', 'library', 'node_modules',
              'CLAUDE.md', 'native-test-result.json']
    def skip(folder, names):
        skipped = set(shutil.ignore_patterns(*ignore)(folder, names))
        if not include_viewer_runtime and Path(folder).resolve() == (stager/'viewer').resolve():
            skipped |= {name for name in names if name != 'resources'}
        return skipped
    shutil.copytree(stager, destination, ignore=skip)
    library = destination/'whitehound_c4d'
    library.mkdir()
    (library/'__init__.py').write_text('"""Avolition native export modules."""\n', encoding='utf-8')
    for name in EXPORT_MODULES:
        shutil.copy2(source/'owpreview'/name, library/name)
    return destination


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--stager', type=Path)
    parser.add_argument('--target', type=Path, required=True)
    args = parser.parse_args()
    print(bundle(args.source, args.target, args.stager))
