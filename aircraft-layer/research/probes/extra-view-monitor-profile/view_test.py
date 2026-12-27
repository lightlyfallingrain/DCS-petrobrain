#!/usr/bin/env python3
"""Install, check or restore the extra-view monitor profile test (DCS World video game add-on)."""

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROFILE = "petrobrain-view-test"
HOOK = "petrobrain-view-test-hook.lua"


def dcs_running() -> bool:
    try:
        result = subprocess.run(["tasklist.exe"], capture_output=True, timeout=30, check=True)
    except (OSError, subprocess.SubprocessError):
        sys.exit("Cannot check whether DCS is running. Nothing changed.")
    return b"dcs.exe" in result.stdout.lower()


def selected_profile(saved: Path) -> str:
    path = saved / "Config/options.lua"
    text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    match = re.search(r'\["multiMonitorSetup"\] = "([^"]*)"', text)
    return match.group(1) if match else "unknown"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["install", "status", "restore"])
    action = parser.parse_args().action
    if "DCS_SAVED_GAMES_PATH" not in os.environ:
        sys.exit("DCS_SAVED_GAMES_PATH is not set. Run this on the DCS machine.")
    saved = Path(os.environ["DCS_SAVED_GAMES_PATH"])
    profile = saved / "Config/MonitorSetup" / f"{PROFILE}.lua"
    hook = saved / "Scripts/Hooks" / HOOK

    if action != "status" and dcs_running():
        sys.exit("DCS is running. Quit it first. Nothing changed.")
    if action == "install":
        profile.parent.mkdir(exist_ok=True)
        shutil.copyfile(HERE / profile.name, profile)
        shutil.copyfile(HERE / HOOK, hook)
        print("Installed.")
    elif action == "restore":
        if selected_profile(saved) == PROFILE:
            sys.exit("The test profile is still selected. Choose your old one in DCS (Options > System > Monitors), quit, retry.")
        profile.unlink(missing_ok=True)
        hook.unlink(missing_ok=True)
        print("Removed.")
    else:
        print("installed" if profile.exists() else "not installed")
    print("Selected monitor profile:", selected_profile(saved))


if __name__ == "__main__":
    main()
