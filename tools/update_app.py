"""Refresh an installed portable Avolition folder (e.g. F:\\Projects\\Avolition\\app) from this source tree.

Builds the same payload as a release (tools/package_desktop.write_app_payload) into a staging folder, then
swaps only the parts Avolition ships from source. The Electron runtime, Avolition.exe, library/ and toolchain/
are never touched. The replaced parts are kept as one rolling backup (--backup) so the previous build can be
restored by copying them back.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from package_desktop import write_app_payload  # noqa: E402

# Everything write_app_payload produces except library/ and toolchain/ (user data, never replaced).
MANAGED = ('resources/app', 'resources/web', 'resources/backend', 'owpreview', 'Example assets', 'Cinema 4D',
           'source', 'LICENSES', 'README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'VALIDATION.md', 'START HERE.txt')
PROTECTED = ('library', 'toolchain')


def _remove(path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def update(source, app, go_core, *, stager=None, backup=None, staging=None, include_viewer_runtime=True):
    source, app = Path(source).resolve(), Path(app).resolve()
    if not (app/'Avolition.exe').is_file() or not (app/'resources').is_dir():
        raise SystemExit(f'Not an Avolition install: {app}')
    version = json.loads((source/'desktop/package.json').read_text(encoding='utf-8'))['version']
    staging = Path(staging or source/'temp'/'app-update').resolve()
    _remove(staging)
    staging.mkdir(parents=True)
    write_app_payload(source, staging, go_core=go_core, stager=stager, include_viewer_runtime=include_viewer_runtime)
    for name in PROTECTED:  # created empty by the payload; the install keeps its own
        _remove(staging/name)
    if backup:
        backup = Path(backup).resolve()
        _remove(backup)
        backup.mkdir(parents=True)
    for name in MANAGED:
        current, fresh = app/name, staging/name
        if not fresh.exists():
            raise SystemExit(f'Payload is missing {name}; nothing was replaced after this point.')
        if current.exists():
            if backup:
                (backup/name).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(current), str(backup/name))
            else:
                _remove(current)
        current.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(fresh), str(current))
    build = app/'BUILD.json'
    info = json.loads(build.read_text(encoding='utf-8')) if build.is_file() else {'app': 'Avolition'}
    if backup and build.is_file():
        shutil.copy2(build, backup/'BUILD.json')
    info.update(version=version, backend='go')
    build.write_text(json.dumps(info, indent=2), encoding='utf-8')
    _remove(staging)
    return version


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--app', type=Path, required=True)
    parser.add_argument('--go-core', type=Path, required=True)
    parser.add_argument('--stager', type=Path)
    parser.add_argument('--backup', type=Path)
    args = parser.parse_args()
    print('Avolition', update(args.source, args.app, args.go_core, stager=args.stager, backup=args.backup),
          'installed in', args.app.resolve())
