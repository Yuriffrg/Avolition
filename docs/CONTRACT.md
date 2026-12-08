# Avolition <-> Avolition Stager contract

Two sides, three channels. Versions are independent: Avolition 0.8.39 / Bridge 0.7.16 / Stager 0.25.1.
Every change to a channel below updates this file, both sides and ..\stager\CONTRACT.md in the same task,
and `scripts\check-all.ps1` must pass afterwards.

## 1. Avolition app -> Bridge: file mailbox
- Directory: `%LOCALAPPDATA%\Whitehound\c4d-bridge` (old name kept so renamed installs still find each other).
- Owners: app side `gocore/internal/c4dbridge` (Go); C4D side `owpreview/c4d_bridge.py` (`BridgeService`,
  runs on Cinema 4D's main thread from a 1 s timer). The Python reference must stay in step with Go.
- Files: `status-*.json` (one heartbeat per running Cinema 4D instance), `jobs/<uuid hex>/{payload,request,
  result}.json`, `processing`, `cancelled`, `tex/`, `scene.c4d`.
- Rules: compact UTF-8 JSON without ASCII escaping, written to a `.tmp` sibling and atomically replaced;
  readers cap file size. Status keys are passed through verbatim.
- Capabilities: the Bridge advertises what it supports in its status (`capabilities()` in the .pyp:
  bridgeVersion, mapInstances, motionClips, stagerRig, stagerSourceLibrary, octane, ...). The app gates
  features on these keys, so never remove or rename one without updating both sides.

## 2. Bridge -> Stager: registration API (Python, inside Cinema 4D)
- Caller: `owpreview/c4d_stager.py` imports `whitehound_camera.registration` and `whitehound_camera.units`.
- `register_rig(doc, *, rig_id, kind, root, target, assignments, camera=None, root_motion=None,
  source_library=False, ...)`, called inside the Bridge's Undo group after insertion; raising rolls back.
- `registered_rig(doc, rig_id)` returns root, target, kind and asset-id -> source links, or None.
- `REGISTRATION_SOURCE_LIBRARY_VERSION >= 1` is required when the Bridge advertises `stagerSourceLibrary`.
- Full history and field meanings: ..\stager\CONTRACT.md ("0.16.0", "0.25.1 registration compatibility").

## 3. Shared on-disk locations
- Stager textures collected by the Bridge: `%LOCALAPPDATA%\Avolition\Stager\textures`.
- Stager viewer preferences: `%LOCALAPPDATA%\WhitehoundCameraStudio\preferences`.

## How it is checked
`scripts\c4d_check.py` (c4dpy) loads the Bridge entry and Stager exactly as Cinema 4D does, asserts the
interface in section 2, and runs Stager's native self_test.py. The Python/Go tests cover section 1.
