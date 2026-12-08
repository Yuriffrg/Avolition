# Avolition <-> Avolition Cinema 4D plugin contract

Avolition (this project, app 0.8.39) talks to one Cinema 4D plugin, **Avolition** 0.26.0, whose source is
..\stager (Stager and the export bridge in one). Every change to a channel below updates this file, both
sides and ..\stager\CONTRACT.md in the same task, and `scripts\check-all.ps1` must pass afterwards.

## 0. Who owns what
- Plugin entry and registration: ..\stager\Avolition.pyp; export bridge registration
  ..\stager\whitehound_camera\export_bridge.py (MessageData ID 1066202606); Stager IDs 1066202616/1066202617.
- Export code: `owpreview/c4d_*.py` here (except c4d_export.py). The plugin imports them as `whitehound_c4d`:
  bundled copies when packaged (`tools/bundle_c4d_plugin.py`), else ../avolition/owpreview in the workspace.
- Version: ..\stager\whitehound_camera\__init__.py `__version__` is the plugin version and `bridgeVersion`.

## 1. Avolition app -> plugin: file mailbox
- Directory: `%LOCALAPPDATA%\Whitehound\c4d-bridge` (old name kept so older installs still find each other).
- Owners: app side `gocore/internal/c4dbridge` (Go); C4D side `owpreview/c4d_bridge.py` (`BridgeService`,
  run on Cinema 4D's main thread from a 1 s timer). The Python reference must stay in step with Go.
- Files: `status-*.json` (one heartbeat per running Cinema 4D instance), `jobs/<uuid hex>/{payload,request,
  result}.json`, `processing`, `cancelled`, `tex/`, `scene.c4d`.
- Rules: compact UTF-8 JSON without ASCII escaping, written to a `.tmp` sibling and atomically replaced;
  readers cap file size. Status keys are passed through verbatim.
- Capabilities (`export_bridge.capabilities()`): bridgeVersion, bridgeName (`Avolition`), pluginPath,
  cinemaVersion, mapInstances, motionClips, skeletonMotionClips, combinedMotionClips, mapTiming24,
  exactFrameTimes, optimizedGameplay1P, povHeightZero, stagerRig, stagerSourceLibrary, octane. The app gates
  features on these keys (never on the version string), so never remove or rename one without updating both
  sides. User-facing messages name "the Avolition C4D plugin 0.26.0"; Go and Python texts must be identical.

## 2. Export code -> Stager: registration API (Python, inside the same plugin)
- Caller: `owpreview/c4d_stager.py` imports `whitehound_camera.registration` and `whitehound_camera.units`.
- `register_rig(doc, *, rig_id, kind, root, target, assignments, camera=None, root_motion=None,
  source_library=False, ...)`, called inside the export's Undo group after insertion; raising rolls back.
- `registered_rig(doc, rig_id)` returns root, target, kind and asset-id -> source links, or None.
- `REGISTRATION_SOURCE_LIBRARY_VERSION >= 1` is required while the plugin advertises `stagerSourceLibrary`.
- Field meanings and history: ..\stager\CONTRACT.md ("0.16.0", "0.25.1 registration compatibility", "0.26.0").

## 3. Shared on-disk locations
- Stager textures collected by the export: `%LOCALAPPDATA%\Avolition\Stager\textures`.
- Stager viewer preferences: `%LOCALAPPDATA%\WhitehoundCameraStudio\preferences`.
- Stager actor library: `library\` inside the plugin folder (artist data; never deleted by updates).

## How it is checked
`scripts\c4d_check.py` (c4dpy) loads the plugin from plugins\Avolition as Cinema 4D does, checks no older
Bridge/Stager folder is on the plugin path, loads the export bridge and asserts section 2, then runs Stager's
native self_test.py. tests/test_c4d_plugin_bundle.py and ..\stager\tests\test_export_bridge.py cover the
packaged and workspace entry; the Python/Go tests cover section 1.
