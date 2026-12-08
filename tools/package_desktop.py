"""Assemble portable Avolition from an official Electron runtime and frozen core."""
import argparse
import hashlib
import importlib.metadata as metadata
import json
from pathlib import Path
import shutil
import sys
import zipfile
from bundle_c4d_plugin import bundle as bundle_c4d_plugin


def stamp_windows_branding(target, source):
    from PyInstaller.utils.win32 import icon, versioninfo
    icon.CopyIcons_FromIco(str(target/'Avolition.exe'), [str(source/'web/assets/avolition.ico')])
    info = versioninfo.VSVersionInfo(
        ffi=versioninfo.FixedFileInfo(filevers=(0, 8, 40, 0), prodvers=(0, 8, 40, 0), fileType=1),
        kids=[versioninfo.StringFileInfo([versioninfo.StringTable('040904B0', [
            versioninfo.StringStruct(key, value) for key, value in {
                'FileDescription': 'Avolition', 'FileVersion': '0.8.40', 'InternalName': 'Avolition',
                'OriginalFilename': 'Avolition.exe', 'ProductName': 'Avolition', 'ProductVersion': '0.8.40'
            }.items()])]), versioninfo.VarFileInfo([versioninfo.VarStruct('Translation', [1033, 1200])])])
    versioninfo.write_version_info_to_executable(str(target/'Avolition.exe'), info)


def write_app_payload(source, target, *, go_core=None, python_core=None, stager=None, include_viewer_runtime=True):
    """Write everything Avolition ships except the Electron runtime, Windows branding and Python licenses.

    Used by main() for a full portable build and by tools/update_app.py to refresh an existing install in place.
    """
    app = target/'resources/app'
    app.mkdir(parents=True)
    for name in ('main.cjs', 'frames.cjs', 'preload.cjs', 'package.json'):
        shutil.copy2(source/'desktop'/name, app/name)
    shutil.copytree(source/'web', target/'resources/web')
    if go_core:
        # The Go core is the whole backend (gocore/README.md): no Python runtime ships.
        (target/'resources/backend').mkdir()
        shutil.copy2(go_core, target/'resources/backend/owio-core.exe')
    else:
        shutil.copytree(python_core, target/'resources/backend')
    for name in ('README.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'VALIDATION.md'):
        shutil.copy2(source/name, target/name)
    shutil.copytree(source/'owpreview', target/'owpreview', ignore=shutil.ignore_patterns('*.py', '__pycache__'))
    shutil.copytree(source/'tests/material-assets', target/'Example assets')
    (target/'library').mkdir(exist_ok=True)
    (target/'toolchain').mkdir(exist_ok=True)
    bundle_c4d_plugin(source, target/'Cinema 4D', stager, include_viewer_runtime=include_viewer_runtime)
    shutil.copytree(source, target/'source', ignore=shutil.ignore_patterns(
        '.git', '__pycache__', '*.pyc', '.build', 'node_modules', 'toolchain', 'library', 'Open in Browser.cmd',
        '.venv', 'temp', '*.exe'))
    licenses = target/'LICENSES'
    licenses.mkdir()
    shutil.copytree(source/'licenses', licenses, dirs_exist_ok=True)
    (target/'START HERE.txt').write_text(
        'Avolition 0.8.40\n\nExtract this entire folder, then double-click Avolition.exe.\n'
        'Keep Avolition.exe beside its resources, locales, and runtime files.\n'
        'Avolition opens its own desktop window. Preview needs no browser, Python, Cinema 4D, or internet.\n'
        'Optional C4D/Octane export and Stager need Cinema 4D and the included Cinema 4D/Avolition plugin 0.26.0 (export bridge and Stager in one).\n'
        'Remove older Avolition C4D Bridge and Avolition Stager plugin folders first; keep only one Avolition plugin installed.\n\n'
        'Toolchain: choose Overwatch Install and install the official Toolchain. Use its Animations or Maps tabs to choose an asset to extract.\n'
        'Output Directory defaults to library beside Avolition.exe. Use Library restores this default.\n'
        'Toolchain downloads and dependencies stay under toolchain beside Avolition.exe, separate from assets.\n'
        'Animations: paste an exported folder into Library source, then scan and load an entity.\n'
        'Browse models opens a searchable hero/skin browser with an interactive preview. Gameplay1P and Gameplay3P come first.\n'
        'Use its sort dropdown for most/fewest joints or largest/smallest source files within each hero and skin.\n'
        'File size excludes referenced models and textures. Hover an Entity/Model badge for its byte count.\n'
        'Bone counts beside browser names include attached models. A dash means the count is unavailable; hover for details.\n'
        'Select a row to preview it, then Load into Animations when ready. Browsing preserves the current animation setup.\n'
        'Viewport: POV cam follows the animated Camera joint in Gameplay1P rigs; it starts off and returns to your orbit view when unchecked.\n'
        'Matching weapon suggestions favor the duration of an assigned arms clip after joint compatibility.\n'
        'Each selected setup becomes one combined Motion Source named exactly with your nickname, on one shared skinned character.\n'
        'The Motion System sits on Joints. Scale keys are never created. Static model exports also name the primary skeleton Joints.\n'
        'Gameplay1P exports use a hero-named root and bake the clavicles directly below Joints; unused engine joints, empty helpers and camera-only HUD meshes are omitted.\n'
        'Each clavicle starts at local Y zero by subtracting its first-frame height from every Y key, preserving its animated vertical movement.\n'
        'Animation projects retain source FPS, with exact whole-frame keys and clip boundaries at 30/60 FPS.\n'
        'Static maps use 24 FPS and project/preview ranges 0 to 72 frames (3 seconds), with current time at frame zero.\n'
        'Search for clips in the library. Open Filters to change the selected object, sort order or visibility.\n'
        'In the Animation setup panel, choose the target for each clip. Choose the arms object and a clip, then the gun object and its clip. Both stay assigned.\n'
        'Enter an animation nickname and press Add to export. The Motion Source uses your exact nickname.\n'
        'Export Manager keeps the setup list, output folder, Bake textures and Export model without animation in one panel.\n'
        'Select several setups and click Create Stager rig to import one character into the active C4D project.\n'
        'Review the project, rig type and POV camera. Create the rig, then Refresh scene and assign Idle and controls in Stager.\n'
        'No role selection or Idle is required for import. Existing Stager assignments and artist-created clips survive re-import.\n'
        'Install the bundled Avolition C4D plugin 0.26.0 for this workflow; it includes Stager.\n'
        'Entries start unchecked and include the whole entity, even with one assigned clip. C4D is the only export format.\n'
        'Maps: scan an exported map folder, expand maps and variant folders, then choose an .owmap scene.\n'
        'Map textures cover the scene at adaptive preview resolution. C4D baking uses source-resolution textures.\n'
        'Engine collision meshes are omitted using the Blender importer material list. Source geometry keeps its original scale.\n'
        'Map C4D export requires the bundled Avolition C4D plugin 0.26.0. Map lights, sounds and effects are not included.\n'
        'Double-click scene, model or mesh names under Scene objects to rename them for future exports. Source files and joint names stay unchanged.\n'
        'Example assets contains a small synthetic rig for trying the controls.\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--build-root', required=True, type=Path)
    parser.add_argument('--electron', required=True, type=Path)
    parser.add_argument('--stager', type=Path, help='Avolition Stager source (default: ../stager beside --source)')
    parser.add_argument('--go-core', type=Path, help='Go owio-core.exe: the complete backend (no frozen Python core)')
    args = parser.parse_args()
    source, build = args.source.resolve(), args.build_root.resolve()
    target = build / 'dist' / 'Avolition'
    target.relative_to(build)
    if target.exists():
        raise SystemExit('Use a fresh BuildRoot: distribution folder already exists: ' + str(target))
    version = json.loads((source/'desktop/package.json').read_text())['devDependencies']['electron']
    if args.electron.name != f'electron-v{version}-win32-x64.zip':
        raise SystemExit('Electron archive version does not match desktop/package.json')
    manifest = args.electron.parent/'SHASUMS256.txt'
    if not manifest.is_file():
        raise SystemExit('Place the official release SHASUMS256.txt beside the Electron archive.')
    expected = next((line.split()[0] for line in manifest.read_text().splitlines()
                     if line.split()[-1].lstrip('*') == args.electron.name), None)
    with args.electron.open('rb') as runtime:
        actual = hashlib.file_digest(runtime, 'sha256').hexdigest()
    if not expected or actual != expected:
        raise SystemExit('Electron SHA256 checksum does not match the official manifest.')
    target.mkdir(parents=True)
    with zipfile.ZipFile(args.electron) as archive:
        for entry in archive.infolist():
            (target/entry.filename).resolve().relative_to(target.resolve())
        archive.extractall(target)
    (target/'electron.exe').rename(target/'Avolition.exe')
    (target/'LICENSE').rename(target/'LICENSE.electron')
    (target/'resources/default_app.asar').unlink(missing_ok=True)
    write_app_payload(source, target, go_core=args.go_core, python_core=None if args.go_core else build/'core/owio-core',
                      stager=args.stager)
    licenses = target/'LICENSES'
    # A Go-core build ships no Python runtime or Python packages.
    bundled = () if args.go_core else ('pyinstaller', 'pyinstaller-hooks-contrib', 'pillow', 'numpy', 'charset-normalizer')
    for candidate in () if args.go_core else (Path(sys.base_prefix)/'LICENSE.txt', Path(sys.base_prefix)/'LICENSE'):
        if candidate.is_file():
            shutil.copy2(candidate, licenses/'PYTHON-LICENSE.txt')
            break
    for name in bundled:
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue  # Optional Pillow dependencies vary by build environment.
        for entry in dist.files or []:
            item = Path(dist.locate_file(entry))
            if item.is_file() and any(word in item.name.lower() for word in ('license', 'copying', 'notice')):
                destination = licenses/name/Path(str(entry).replace('..', '_'))
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, destination)
    (target/'BUILD.json').write_text(json.dumps({'app': 'Avolition', 'version': '0.8.40',
        'electron': version, 'electronSHA256': actual,
        **({'backend': 'go'} if args.go_core else {'python': sys.version})}, indent=2), encoding='utf-8')
    stamp_windows_branding(target, source)
    print(target)


if __name__ == '__main__':
    main()
