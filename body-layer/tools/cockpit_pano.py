"""Stitch DCS cockpit snap-view screenshots (<azimuth>_<pitch>.png, 1280x720,
default 70 deg vertical FOV, rectilinear) into one azimuth/elevation panorama
with a 10 deg grid, for reading cockpit window limits by eye.

Usage: python3 cockpit_pano.py <folder-of-pngs> <out-prefix>
Needs ImageMagick (magick). Writes <out-prefix>.png (grid) and _raw.png.
"""

import glob
import math
import os
import re
import subprocess
import sys

W, H = 1280, 720
VFOV = 70.0
F = (H / 2) / math.tan(math.radians(VFOV / 2))


def load(p):
    return subprocess.run(
        ["magick", p, "-depth", "8", "rgb:-"], capture_output=True, check=True
    ).stdout


def main(folder, out, ppd=4, azr=(-125, 125), elr=(-65, 100)):
    views = []
    for p in sorted(glob.glob(folder + "/*.png")):
        m = re.match(r"([+-]?\d+)_([+-]?\d+)\.png", os.path.basename(p))
        A = math.radians(int(m[1]))
        P = math.radians(int(m[2]))
        views.append((A, P, load(p), os.path.basename(p)))
    fw = [
        (math.sin(A) * math.cos(P), math.sin(P), math.cos(A) * math.cos(P))
        for A, P, _, _ in views
    ]
    rt = [(math.cos(A), 0, -math.sin(A)) for A, P, _, _ in views]
    up = [
        (-math.sin(A) * math.sin(P), math.cos(P), -math.cos(A) * math.sin(P))
        for A, P, _, _ in views
    ]
    pw = (azr[1] - azr[0]) * ppd
    ph = (elr[1] - elr[0]) * ppd
    buf = bytearray(pw * ph * 3)
    for j in range(ph):
        el = math.radians(elr[1] - (j + 0.5) / ppd)
        ce = math.cos(el)
        se = math.sin(el)
        for i in range(pw):
            az = math.radians(azr[0] + (i + 0.5) / ppd)
            d = (math.sin(az) * ce, se, math.cos(az) * ce)
            best = None
            bz = 0.3
            for k in range(len(views)):
                z = d[0] * fw[k][0] + d[1] * fw[k][1] + d[2] * fw[k][2]
                if z <= bz:
                    continue
                x = d[0] * rt[k][0] + d[1] * rt[k][1] + d[2] * rt[k][2]
                y = d[0] * up[k][0] + d[1] * up[k][1] + d[2] * up[k][2]
                u = W / 2 + F * x / z
                v = H / 2 - F * y / z
                if 0 <= u < W and 0 <= v < H:
                    # prefer view where point is closest to centre
                    s = (u - W / 2) ** 2 * 0.5 + (v - H / 2) ** 2
                    if best is None or s < best[0]:
                        best = (s, k, int(u), int(v))
            if best:
                _, k, u, v = best
                o = (j * pw + i) * 3
                q = (v * W + u) * 3
                buf[o : o + 3] = views[k][2][q : q + 3]
    ppm = out + ".ppm"
    with open(ppm, "wb") as f:
        f.write(b"P6 %d %d 255\n" % (pw, ph) + bytes(buf))
    # grid
    dr = []
    for a in range(azr[0], azr[1] + 1, 10):
        x = (a - azr[0]) * ppd
        col = "red" if a == 0 else ("yellow" if a % 30 == 0 else "rgba(255,255,0,0.35)")
        dr += ["-stroke", col, "-draw", f"line {x},0 {x},{ph}"]
        if a % 10 == 0:
            dr += [
                "-stroke",
                "none",
                "-fill",
                "yellow",
                "-draw",
                f'text {x + 2},14 "{a}"',
            ]
    for e in range(elr[0], elr[1] + 1, 10):
        y = (elr[1] - e) * ppd
        col = "red" if e == 0 else ("cyan" if e % 30 == 0 else "rgba(0,255,255,0.35)")
        dr += ["-stroke", col, "-draw", f"line 0,{y} {pw},{y}"]
        if e % 10 == 0:
            dr += ["-stroke", "none", "-fill", "cyan", "-draw", f'text 2,{y - 2} "{e}"']
    subprocess.run(
        [
            "magick",
            ppm,
            "-font",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "-pointsize",
            "14",
        ]
        + dr
        + [out + ".png"],
        check=True,
    )
    subprocess.run(["magick", ppm, out + "_raw.png"], check=True)
    os.remove(ppm)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
