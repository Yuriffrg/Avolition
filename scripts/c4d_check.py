"""Headless Cinema 4D check for the single Avolition plugin (Stager + export bridge).

Run with c4dpy (no Cinema 4D window needed):
    c4dpy.exe scripts/c4d_check.py [--plugin DIR] [--report FILE]

By default it loads the plugin from Cinema 4D 2026's plugins folder (plugins\\Avolition, a junction to the
stager project) when present, else from the workspace stager folder. Exit code 0 only when every check passes.
"""
import argparse
import json
import os
import runpy
import sys
import tempfile
import traceback
from pathlib import Path

import c4d

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent.parent
PLUGINS = Path(os.environ.get("APPDATA", "")) / "Maxon" / "Maxon Cinema 4D 2026_1ABCDC12" / "plugins"
LEGACY = ("Avolition C4D Bridge", "Whitehound C4D Bridge", "Avolition Stager", "Whitehound Camera Studio")


def main():
    parser = argparse.ArgumentParser()
    installed = PLUGINS / "Avolition"
    parser.add_argument("--plugin", type=Path, default=installed if installed.exists() else WORKSPACE / "stager")
    parser.add_argument("--report", type=Path, default=Path(tempfile.gettempdir()) / "avolition-c4d-check.json")
    args = parser.parse_args([a for a in sys.argv[1:] if a])
    root = str(args.plugin)

    results, state = [], {}

    def check(name, fn):
        try:
            results.append((name, True, fn()))
        except Exception:
            results.append((name, False, traceback.format_exc().strip().splitlines()[-1]))

    print("Cinema 4D", c4d.GetC4DVersion(), "| plugin:", root)
    sys.path.insert(0, root)

    def single_copy():
        legacy = [name for name in LEGACY if (PLUGINS / name).exists()]
        assert not legacy, "older plugin folders still on the plugin path: " + ", ".join(legacy)
        return "no older Bridge/Stager folders in plugins"

    def stager_import():
        import whitehound_camera
        state["version"] = whitehound_camera.__version__
        return "Avolition {} from {}".format(whitehound_camera.__version__, Path(whitehound_camera.__file__).resolve().parent)

    def export_load():
        from whitehound_camera import export_bridge
        export_bridge.load(root)  # exactly what the entry does, minus plugin registration
        state["caps"] = export_bridge.capabilities()
        module = sys.modules["whitehound_c4d.c4d_bridge"]
        assert state["caps"]["bridgeVersion"] == state.get("version"), "bridgeVersion differs from the plugin version"
        return "export bridge {} serving modules from {}".format(state["caps"]["bridgeVersion"], Path(module.__file__).resolve().parent)

    def export_stager_link():
        from whitehound_camera import registration
        assert state["caps"]["stagerSourceLibrary"] is True, "export bridge no longer advertises stagerSourceLibrary"
        assert getattr(registration, "REGISTRATION_SOURCE_LIBRARY_VERSION", 0) >= 1, "Stager lacks source_library registration"
        for name in ("register_rig", "registered_rig"):
            assert callable(getattr(registration, name, None)), "Stager registration lacks " + name
        import importlib
        importlib.import_module("whitehound_c4d.c4d_stager")
        return "register_rig/registered_rig present, source library v{}".format(registration.REGISTRATION_SOURCE_LIBRARY_VERSION)

    def stager_native():
        test = runpy.run_path(str(args.plugin / "self_test.py"), run_name="stager_self_test")
        report = test["run"](report_path=str(args.report), show_dialog=False)
        if report["failed"]:
            raise AssertionError("{} native failures: {}".format(
                len(report["failed"]), ", ".join(f["name"] for f in report["failed"])))
        return "{} passed, {} skipped".format(len(report["passed"]), len(report["skipped"]))

    check("single plugin copy", single_copy)
    check("plugin import", stager_import)
    check("export bridge load", export_load)
    if "caps" in state:
        check("export <-> stager interface", export_stager_link)
    check("stager native self-test", stager_native)

    for name, ok, detail in results:
        print("{:4}  {:28} {}".format("PASS" if ok else "FAIL", name, detail))
    failed = [r for r in results if not r[1]]
    print("c4d_check: {} passed, {} failed".format(len(results) - len(failed), len(failed)))
    with open(str(args.report) + ".summary.json", "w", encoding="utf-8") as handle:
        json.dump([{"name": n, "ok": o, "detail": d} for n, o, d in results], handle, indent=1)
    # c4dpy maps any sys.exit (even 0) to exit code 1; only a normal return gives 0.
    if failed or len(results) < 5:
        raise SystemExit("c4d_check failed")


if __name__ == "__main__":
    main()
