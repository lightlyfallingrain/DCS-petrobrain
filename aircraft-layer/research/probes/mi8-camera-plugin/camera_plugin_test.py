#!/usr/bin/env python3
"""Install, check or restore the camera plugin test (DCS World video game add-on). Changes Saved Games only."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MOD = "PetrobrainCameraPlugin"
HOOK = "petrobrain-plugin-test-hook.lua"


def dcs_running() -> bool:
    try:
        result = subprocess.run(["tasklist.exe"], capture_output=True, timeout=30, check=True)
    except (OSError, subprocess.SubprocessError):
        sys.exit("Cannot check whether DCS is running. Nothing changed.")
    return b"dcs.exe" in result.stdout.lower()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "status", "restore"])
    parser.add_argument("--panel-only", action="store_true", help="without the plugin's own camera, if DCS crashes")
    args = parser.parse_args()
    if "DCS_SAVED_GAMES_PATH" not in os.environ:
        sys.exit("DCS_SAVED_GAMES_PATH is not set. Run this on the DCS machine.")
    saved = Path(os.environ["DCS_SAVED_GAMES_PATH"])
    mod, hook = saved / "Mods/tech" / MOD, saved / "Scripts/Hooks" / HOOK
    names = [path.relative_to(HERE / MOD) for path in sorted((HERE / MOD).rglob("*.lua"))]

    if args.action == "status":
        print("installed" if mod.exists() else "not installed")
        return
    if dcs_running():
        sys.exit("DCS is running. Quit it first. Nothing changed.")
    for name in names:  # only this test's own files
        (mod / name).unlink(missing_ok=True)
    hook.unlink(missing_ok=True)
    if args.action == "install":
        for name in names:
            (mod / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(HERE / MOD / name, mod / name)
        if args.panel_only:
            config = mod / "Cockpit/config.lua"
            config.write_text(config.read_text().replace("= true -- set to false", "= false -- set to false"))
        shutil.copyfile(HERE / HOOK, hook)
        print("Installed", "(panel only)." if args.panel_only else "(panel and own camera).", mod)
        return
    for folder in (mod / "Cockpit", mod):
        if folder.exists():
            if any(folder.iterdir()):
                sys.exit(f"Test files removed, but {folder} holds other files and was kept.")
            folder.rmdir()
    print("Removed.")


if __name__ == "__main__":
    main()
