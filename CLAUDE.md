# Avolition

Desktop exporter (Electron + Go core) that previews game rigs, animations and maps and exports them to
Cinema 4D/Octane through the Avolition Cinema 4D plugin (source: ..\stager, bundled into releases). Read AGENTS.md (architecture, rules for
changes) and HANDOFF.md (version history, "Version" lists every place to bump) before non-trivial work.

## Build, run, test
- Check everything (this is what the verify skill runs): `powershell -ExecutionPolicy Bypass -File scripts\check-all.ps1`
  (`-Quick` skips `go test`). Covers Go vet/test/build, Node + Python tests here and in ..\stager, the
  plugin junction check and the headless c4dpy check (`scripts\c4d_check.py`).
- Headless C4D check alone: `& "C:\Program Files\Maxon Cinema 4D 2026\c4dpy.exe" scripts\c4d_check.py`
- Build the portable app: `build.ps1 -ElectronArchive <electron-v44.4.3-win32-x64.zip>` (Go on PATH).
- Update the installed tool: `powershell -ExecutionPolicy Bypass -File scripts\deploy-app.ps1` refreshes ..\app
  (code, web UI, Go core, docs, source copy, Cinema 4D\Avolition plugin) via tools\update_app.py after
  check-all passes; previous files go to ..\_attic\app-previous. Run: ..\app\Avolition.exe.
- Python: `.venv\` (3.13, numpy 2.3.5, Pillow 12.3.0) for the reference tests and Go oracle tests.

## Layout
- gocore/ - the shipped backend (owio-core.exe). Behaviour changes go here.
- web/, desktop/ - renderer and Electron host.
- owpreview/ - Python reference; `c4d_*.py` (not c4d_export.py) are live export code inside the Cinema 4D
  plugin as `whitehound_c4d`: served from here in the workspace, copied in by tools/bundle_c4d_plugin.py.
- scripts/ - check-all.ps1, c4d_check.py.

## Connected to
..\stager is the one Cinema 4D plugin (Stager + export bridge, entry Avolition.pyp). Contract:
docs/CONTRACT.md. Any change to the mailbox, capabilities, user messages, the export's Stager calls or
Stager's registration API updates that file and the other side in the same task.

## Gotchas
- c4dpy turns any sys.exit (even 0) into exit code 1; a c4dpy script signals success by returning normally.
- `go test -race` needs cgo/gcc on Windows; check-all runs without -race.
- Go oracle tests (Go vs Python reference) assume Linux paths/errno; check-all skips them on Windows via
  AVOLITION_PYTHON. Run them under Linux/WSL when touching pycompat, oracle or a ported module.
- Some Go tests need TEMP on the same drive as the repo; check-all uses temp\go-test.
- Never commit app\library or app\toolchain content (game exports, official toolchain).
