#!/usr/bin/env python3
"""Install, check or restore the camera blink test (DCS World video game add-on). One hook file in Saved Games."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HOOK = "petrobrain-blink-test-hook.lua"


def dcs_running() -> bool:
    try:
        result = subprocess.run(["tasklist.exe"], capture_output=True, timeout=30, check=True)
    except (OSError, subprocess.SubprocessError):
        sys.exit("Cannot check whether DCS is running. Nothing changed.")
    return b"dcs.exe" in result.stdout.lower()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "status", "restore"])
    action = parser.parse_args().action
    if "DCS_SAVED_GAMES_PATH" not in os.environ:
        sys.exit("DCS_SAVED_GAMES_PATH is not set. Run this on the DCS machine.")
    hook = Path(os.environ["DCS_SAVED_GAMES_PATH"]) / "Scripts/Hooks" / HOOK
    if action == "status":
        print("installed" if hook.exists() else "not installed")
        return
    if dcs_running():
        sys.exit("DCS is running. Quit it first. Nothing changed.")
    if action == "install":
        shutil.copyfile(Path(__file__).resolve().parent / HOOK, hook)
        print("Installed.", hook)
    else:
        hook.unlink(missing_ok=True)
        print("Removed.")


if __name__ == "__main__":
    main()
