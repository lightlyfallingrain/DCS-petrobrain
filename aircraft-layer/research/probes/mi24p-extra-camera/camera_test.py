#!/usr/bin/env python3
"""Install, check or restore the Mi-24P extra-camera test (DCS World video game add-on)."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
FOLDER = "PetrobrainCameraTest"
HOOK = "petrobrain-camera-test-hook.lua"
SCRIPTS = ["init.lua", "config.lua", "page.lua", "panel_init.lua", "panel_page.lua"]
ANCHOR = b"\nkneeboard_implementation"
ENTRY = (
    b"\n-- Petrobrain camera test: remove with camera_test.py restore\r\n"
    b'indicators[#indicators + 1] = {"ccGunCamera", '
    b'LockOn_Options.script_path.."PetrobrainCameraTest/init.lua", {{}}}\r\n'
    b'indicators[#indicators + 1] = {"ccIndicator", '
    b'LockOn_Options.script_path.."PetrobrainCameraTest/panel_init.lua"}\r\n\r'
)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dcs_running() -> bool:
    try:
        result = subprocess.run(["tasklist.exe"], capture_output=True, timeout=30, check=True)
    except (OSError, subprocess.SubprocessError):
        sys.exit("Cannot check whether DCS is running. Nothing changed.")
    return b"dcs.exe" in result.stdout.lower()


def option_value(saved: Path) -> str:
    path = saved / "Config/options.lua"
    text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    block = re.search(r'\["Mi-8MTV2"\] = \{(.*?)\n\t\t\}', text, re.S)
    value = re.search(r'\["gunCamera"\] = (\d)', block.group(1)) if block else None
    return {"0": "OFF", "1": "ONLY FOR TRACKS", "2": "ON"}.get(value.group(1), "?") if value else "not set"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "status", "restore"])
    parser.add_argument("--aim-test", action="store_true", help="second run: vary the elevation on every read")
    args = parser.parse_args()
    try:
        dcs, saved = Path(os.environ["DCS_INSTALL_PATH"]), Path(os.environ["DCS_SAVED_GAMES_PATH"])
    except KeyError as missing:
        sys.exit(f"{missing} is not set. Run this on the DCS machine.")

    scripts = dcs / "Mods/aircraft/Mi-24P/Cockpit/Scripts"
    target, folder, hook = scripts / "device_init.lua", scripts / FOLDER, saved / "Scripts/Hooks" / HOOK
    mask = dcs / "Mods/aircraft/Mi-8MTV2/Cockpit/IndicationTextures/gunCameraNoise.bmp"
    backup = saved / "petrobrain-camera-test-backup"
    record, original = backup / "record.json", backup / "device_init.lua"

    if args.action == "status":
        print("installed" if record.exists() else "not installed")
        print("Mi-8 Gun Camera option:", option_value(saved))
        return
    if dcs_running():
        sys.exit("DCS is running. Quit it first. Nothing changed.")

    if args.action == "install":
        if record.exists():
            sys.exit("Already installed. Run restore first.")
        data = target.read_bytes()
        if FOLDER.encode() in data or folder.exists() or hook.exists() or data.count(ANCHOR) != 1:
            sys.exit("The Mi-24P scripts are not as expected. Nothing changed.")
        if not mask.exists():
            sys.exit("The Mi-8 module's gunCameraNoise.bmp is missing. Nothing changed.")
        patched = data.replace(ANCHOR, ENTRY + ANCHOR)
        backup.mkdir(exist_ok=True)
        original.write_bytes(data)
        if original.read_bytes() != data:
            sys.exit("The backup could not be verified. The game files are unchanged.")
        record.write_text(json.dumps({"original": digest(data), "patched": digest(patched)}))
        folder.mkdir()
        for name in SCRIPTS:
            shutil.copyfile(HERE / FOLDER / name, folder / name)
        if args.aim_test:
            config = folder / "config.lua"
            config.write_text(re.sub(r"(AIM_TEST\s*=) false", r"\1 true", config.read_text()))
        shutil.copyfile(mask, folder / mask.name)
        shutil.copyfile(HERE / HOOK, hook)
        target.write_bytes(patched)
        print("Installed", "(aim test)." if args.aim_test else "(basic test).", "Backup:", backup)
        print("Mi-8 Gun Camera option:", option_value(saved), "(must be ON)")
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
    for path in [*(folder / name for name in SCRIPTS), folder / mask.name, hook]:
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
