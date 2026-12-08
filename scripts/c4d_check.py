"""Headless Cinema 4D check for the Avolition C4D Bridge and Avolition Stager.

Run with c4dpy (no Cinema 4D window needed):
    c4dpy.exe scripts/c4d_check.py [--stager DIR] [--bridge DIR] [--report FILE]

Defaults load both plugins from the Cinema 4D 2026 plugins folder when the
junctions exist there (proving C4D sees the project folders), else from the
workspace folders. Exit code 0 only when every check passes.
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
AVOLITION = HERE.parent
WORKSPACE = AVOLITION.parent
PLUGINS = Path(os.environ.get("APPDATA", "")) / "Maxon" / "Maxon Cinema 4D 2026_1ABCDC12" / "plugins"


def _default(installed, workspace):
    return installed if installed.exists() else workspace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bridge", type=Path,
                        default=_default(PLUGINS / "Avolition C4D Bridge", AVOLITION / "c4d-plugin" / "Avolition C4D Bridge"))
    parser.add_argument("--stager", type=Path, default=_default(PLUGINS / "Avolition Stager", WORKSPACE / "stager"))
    parser.add_argument("--report", type=Path, default=Path(tempfile.gettempdir()) / "avolition-c4d-check.json")
    args = parser.parse_args([a for a in sys.argv[1:] if a])

    results = []

    def check(name, fn):
        try:
            detail = fn()
            results.append((name, True, detail))
        except Exception:
            results.append((name, False, traceback.format_exc().strip().splitlines()[-1]))

    print("Cinema 4D", c4d.GetC4DVersion(), "| bridge:", args.bridge, "| stager:", args.stager)
    sys.path.insert(0, str(args.stager))
    state = {}

    def stager_import():
        import whitehound_camera
        from whitehound_camera import registration
        state["registration"] = registration
        return "Stager {} from {}".format(whitehound_camera.__version__, Path(whitehound_camera.__file__).resolve().parent)

    def bridge_load():
        # run_name != '__main__' loads the entry exactly as C4D does, minus plugin registration.
        entry = runpy.run_path(str(args.bridge / "Avolition C4D Bridge.pyp"), run_name="avolition_bridge_check")
        caps = entry["capabilities"]()
        state["caps"] = caps
        bridge_module = sys.modules["whitehound_c4d.c4d_bridge"]
        return "Bridge {} serving modules from {}".format(caps["bridgeVersion"], Path(bridge_module.__file__).resolve().parent)

    def bridge_stager_link():
        # The Bridge advertises stagerSourceLibrary and imports these names from Stager.
        registration = state["registration"]
        assert state["caps"]["stagerSourceLibrary"] is True, "Bridge no longer advertises stagerSourceLibrary"
        assert getattr(registration, "REGISTRATION_SOURCE_LIBRARY_VERSION", 0) >= 1, "Stager lacks source_library registration"
        for name in ("register_rig", "registered_rig"):
            assert callable(getattr(registration, name, None)), "Stager registration lacks " + name
        import importlib
        importlib.import_module("whitehound_c4d.c4d_stager")
        return "register_rig/registered_rig present, source library v{}".format(registration.REGISTRATION_SOURCE_LIBRARY_VERSION)

    def stager_native():
        test = runpy.run_path(str(args.stager / "self_test.py"), run_name="stager_self_test")
        report = test["run"](report_path=str(args.report), show_dialog=False)
        if report["failed"]:
            raise AssertionError("{} native failures: {}".format(
                len(report["failed"]), ", ".join(f["name"] for f in report["failed"])))
        return "{} passed, {} skipped".format(len(report["passed"]), len(report["skipped"]))

    check("stager import", stager_import)
    check("bridge load", bridge_load)
    if len(state) == 2:
        check("bridge <-> stager interface", bridge_stager_link)
    check("stager native self-test", stager_native)

    for name, ok, detail in results:
        print("{:4}  {:28} {}".format("PASS" if ok else "FAIL", name, detail))
    failed = [r for r in results if not r[1]]
    print("c4d_check: {} passed, {} failed".format(len(results) - len(failed), len(failed)))
    with open(str(args.report) + ".summary.json", "w", encoding="utf-8") as handle:
        json.dump([{"name": n, "ok": o, "detail": d} for n, o, d in results], handle, indent=1)
    # c4dpy maps any sys.exit (even 0) to exit code 1; only a normal return gives 0.
    if failed or len(results) < 4:
        raise SystemExit("c4d_check failed")


if __name__ == "__main__":
    main()
