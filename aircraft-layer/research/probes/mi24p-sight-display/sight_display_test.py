#!/usr/bin/env python3
"""Install, check or restore the Mi-24P 9K113 display test (DCS World video game add-on)."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FOLDER = "PetrobrainSightTest"
HOOK = "petrobrain-sight-test-hook.lua"
OTHER_HOOKS = ["petrobrain-view-test-hook.lua", "petrobrain-camera-test-hook.lua"]
SCRIPTS = ["draw.lua", "panel_init.lua", "panel_page.lua", "sight_init.lua", "sight_page.lua"]
ANCHOR = b"\nkneeboard_implementation"
ENTRY = (
    b"\n-- Petrobrain sight test: remove with sight_display_test.py restore\r\n"
    b'indicators[#indicators + 1] = {"ccIndicator", '
    b'LockOn_Options.script_path.."PetrobrainSightTest/panel_init.lua"}\r\n'
    b'indicators[#indicators + 1] = {"ccIndicator", '
    b'LockOn_Options.script_path.."PetrobrainSightTest/sight_init.lua", devices.I9K113, {{}, {}, 2}}\r\n\r'
)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dcs_running() -> bool:
    try:
        result = subprocess.run(["tasklist.exe"], capture_output=True, timeout=30, check=True)
    except (OSError, subprocess.SubprocessError):
        sys.exit("Cannot check whether DCS is running. Nothing changed.")
    return b"dcs.exe" in result.stdout.lower()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "status", "restore"])
    args = parser.parse_args()
    try:
        dcs, saved = Path(os.environ["DCS_INSTALL_PATH"]), Path(os.environ["DCS_SAVED_GAMES_PATH"])
    except KeyError as missing:
        sys.exit(f"{missing} is not set. Run this on the DCS machine.")

    scripts = dcs / "Mods/aircraft/Mi-24P/Cockpit/Scripts"
    target, folder, hook = scripts / "device_init.lua", scripts / FOLDER, saved / "Scripts/Hooks" / HOOK
    backup = saved / "petrobrain-sight-test-backup"
    record, original = backup / "record.json", backup / "device_init.lua"

    if args.action == "status":
        print("installed" if record.exists() else "not installed")
        return
    if dcs_running():
        sys.exit("DCS is running. Quit it first. Nothing changed.")

    if args.action == "install":
        if record.exists():
            sys.exit("Already installed. Run restore first.")
        for other in OTHER_HOOKS:
            if (hook.parent / other).exists():
                sys.exit(f"Another test is still installed ({other}). Restore it first. Nothing changed.")
        data = target.read_bytes()
        if FOLDER.encode() in data or folder.exists() or hook.exists() or data.count(ANCHOR) != 1:
            sys.exit("The Mi-24P scripts are not as expected. Nothing changed.")
        patched = data.replace(ANCHOR, ENTRY + ANCHOR)
        backup.mkdir(exist_ok=True)
        original.write_bytes(data)
        if original.read_bytes() != data:
            sys.exit("The backup could not be verified. The game files are unchanged.")
        record.write_text(json.dumps({"original": digest(data), "patched": digest(patched)}))
        folder.mkdir()
        for name in SCRIPTS:
            shutil.copyfile(HERE / FOLDER / name, folder / name)
        shutil.copyfile(HERE / HOOK, hook)
        target.write_bytes(patched)
        print("Installed. Backup:", backup)
        return

    if not record.exists():
        sys.exit("Not installed. Nothing to restore.")
    hashes, saved_copy, current = json.loads(record.read_text()), original.read_bytes(), target.read_bytes()
    if digest(saved_copy) != hashes["original"]:
        sys.exit("The backup is damaged. Nothing changed. Use the DCS repair tool.")
    if digest(current) == hashes["patched"]:
        target.write_bytes(saved_copy)
    elif FOLDER.encode() in current:
        sys.exit(f"device_init.lua was edited after install. Nothing changed. Restore it by hand from {original}")
    # Otherwise the entry is already gone (DCS update or repair), so the newer file is kept.
    for path in [*(folder / name for name in SCRIPTS), hook]:
        path.unlink(missing_ok=True)
    if folder.exists():
        folder.rmdir()
    matches = digest(target.read_bytes()) == hashes["original"]
    record.unlink()
    original.unlink()
    backup.rmdir()
    print("Restored." if matches else "Test removed. device_init.lua is newer than the backup and was kept.")


if __name__ == "__main__":
    main()
