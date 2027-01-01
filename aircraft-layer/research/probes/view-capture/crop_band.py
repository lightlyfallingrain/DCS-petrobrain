"""Cut the wanted band out of each screenshot listed in a view-capture sidecar.

DCS World video game add-on: simulated aircraft only; nothing here controls real hardware.
Probe helper, not pipeline code. Companion of
aircraft-layer/dcs-export/probes/petrobrain-view-capture-probe-hook.lua, which saves whole frames
because Lua cannot crop. macOS only: uses the built-in `sips`, so no image library is needed.

Usage: python3 crop_band.py <sidecar.jsonl>   (screenshots next to it; writes <stem>_band.<ext>)
"""

import json
import subprocess
import sys
from pathlib import Path


def size(image: Path) -> tuple[int, int]:
    out = subprocess.run(
        ["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(image)],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    values = dict(line.split(":") for line in out.splitlines()[1:])
    return int(values["  pixelWidth"]), int(values["  pixelHeight"])


def crop(image: Path, band: dict[str, float]) -> Path:
    width, height = size(image)
    left, top = round(band["x"] * width), round(band["y"] * height)
    w, h = round(band["w"] * width), round(band["h"] * height)
    target = image.with_name(f"{image.stem}_band{image.suffix}")
    subprocess.run(
        [
            "sips",
            "--cropOffset",
            str(top),
            str(left),
            "-c",
            str(h),
            str(w),
            str(image),
            "--out",
            str(target),
        ],
        check=True,
        capture_output=True,
    )
    return target


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    sidecar = Path(sys.argv[1])
    for line in sidecar.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record.get("kind") != "shot":
            continue
        if not record.get("file"):
            print(f"shot {record['n']}: no file")
            continue
        image = sidecar.with_name(record["file"])
        if not image.exists():
            print(f"shot {record['n']}: {image.name} missing")
            continue
        print(f"shot {record['n']}: {crop(image, record['band']).name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
