#!/usr/bin/env python3
"""Score simple image filters on DCS World screenshots (video game add-on research, simulated units only).

Needs numpy, scipy and Pillow (the world-model venv has them). Usage: filter_test.py [output folder for marked pictures]
"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd
from scipy.signal import fftconvolve

HERE = Path(__file__).resolve().parent
MATCH_PX = 8  # a detection this close to a unit counts as that unit
CONFIRM_PX = 8  # search radius around an expected position
PASS_RANK = 10  # pass mark: the 10th best of the 14 units in the wide picture

# Unit positions were picked by eye before scoring. `markings` are sight markings: fixed overlay, masked out.
SMALL_X = [(929, 475), (946, 495), (1087, 491), (1067, 508), (973, 529), (1033, 535),
           (967, 590), (1027, 596), (933, 617), (913, 633), (1054, 629), (1071, 650)]
SCENES = {
    "9k113-wide": {
        "units": [(914, 734), (894.5, 753), (924, 792), (896, 816), (1136, 730), (1160, 782), (1187, 778),
                  (1204, 718), (1240.5, 690), (1272.5, 689), (1294, 763), (1298, 819), (1296, 831), (1137, 690)],
        "rows": (601, 1125),
        "markings": [(994, 705, 1006, 1110), (925, 700, 952, 730), (1012, 708, 1034, 744), (1066, 692, 1086, 726),
                     (1092, 676, 1112, 710), (1110, 658, 1134, 688), (1138, 610, 1168, 638), (965, 530, 1035, 600)],
    },
    "9k113-narrow": {
        "units": [(728, 566), (924, 556), (1064, 575), (1057, 622.5), (724.5, 947)],
        "rows": (201, 1085),
        "markings": [(x - 5, y - 5, x + 6, y + 6) for x, y in SMALL_X]
        + [(980, 545, 1021, 583), (815, 515, 870, 566), (994, 705, 1006, 1110), (803, 1003, 860, 1070),
           (1070, 1020, 1110, 1098), (1235, 958, 1266, 1036), (1304, 908, 1344, 984), (1364, 850, 1412, 920),
           (1440, 702, 1508, 758), (1455, 455, 1537, 488)],
    },
    "desert": {
        "units": [(872.5, 491), (907, 484), (917, 492.5), (955, 491), (983, 492), (1013, 489), (1026, 493),
                  (1074, 489), (1085, 492)],
        "areas": [(845, 400, 1175, 540), (20, 400, 180, 620), (1330, 480, 1640, 665)],  # ground without cockpit parts
        "markings": [],
    },
}


def to_lab(rgb):
    a = rgb / 255.0
    a = np.where(a > 0.04045, ((a + 0.055) / 1.055) ** 2.4, a / 12.92)
    matrix = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    x = a @ matrix.T / np.array([0.9505, 1, 1.089])
    f = np.where(x > 0.008856, np.cbrt(x), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def score_maps(rgb, ok, masked):
    """Filter scores in robust standard deviations of the searched area."""
    nearest = nd.distance_transform_edt(masked, return_distances=False, return_indices=True)
    lab = to_lab(rgb[nearest[0], nearest[1]])
    blur = nd.gaussian_filter

    def scaled(m):
        median = np.median(m[ok])
        return (m - median) / (np.median(abs(m[ok] - median)) * 1.4826)

    diff = [blur(lab[..., i], 2) - blur(lab[..., i], 8) for i in range(3)]
    light = blur(lab[..., 0], 0.6)
    edge = scaled(blur(np.hypot(nd.sobel(light, 0), nd.sobel(light, 1)), 2))
    contrast, colour = scaled(abs(diff[0])), scaled(np.hypot(diff[1], diff[2]))
    combined = np.minimum(edge, contrast) + np.clip(colour, 0, None)
    small_dark = scaled(blur(lab[..., 0], 4) - blur(lab[..., 0], 1))

    # Mean score 10 to 22 px away: busy surroundings such as tree lines count against a spot.
    radius = np.hypot(*np.mgrid[-22:23, -22:23])
    ring = ((radius >= 10) & (radius <= 22)).astype(float)
    ring /= ring.sum()

    def isolated(m, cap, floor):
        return m / (floor + np.clip(fftconvolve(np.clip(m, 0, cap), ring, mode="same"), 0, None))

    return {
        "edge": edge, "contrast": contrast, "colour": colour, "combined": combined,
        "combined, isolated": isolated(combined, 60, 3), "small dark": small_dark,
        "small dark, isolated": isolated(small_dark, 30, 2),
    }


def run(name, scene, marks, out):
    picture = Image.open(HERE / f"{name}.webp").convert("RGB")
    rgb, units = np.asarray(picture, float), np.array(scene["units"])
    yy, xx = np.mgrid[: rgb.shape[0], : rgb.shape[1]]
    ok = np.zeros(yy.shape, bool)
    if "areas" in scene:
        for x0, y0, x1, y1 in scene["areas"]:
            ok[y0:y1, x0:x1] = True
    else:
        ok = (np.hypot(xx - 1000, yy - 562) < 515) & (yy >= scene["rows"][0]) & (yy < scene["rows"][1])
    masked = np.zeros(ok.shape, bool)
    for x0, y0, x1, y1 in scene["markings"]:
        masked[y0:y1, x0:x1] = True
    ok &= ~masked
    spots = np.argwhere(ok)
    spots = spots[np.min([np.hypot(spots[:, 1] - x, spots[:, 0] - y) for x, y in units], 0) > 25]
    spots = spots[np.random.default_rng(1).choice(len(spots), 20000)]
    disc = np.hypot(*np.mgrid[-CONFIRM_PX : CONFIRM_PX + 1, -CONFIRM_PX : CONFIRM_PX + 1]) <= CONFIRM_PX

    print(f"\n{name}: {len(units)} units")
    print(f"  {'filter':21s} {'units over mark':>15s} {'random over mark':>17s}   false alarms before half / all units")
    for key, m in score_maps(rgb, ok, masked).items():
        m = np.where(ok, m, -1e9)
        peaks = sorted(((m[y, x], x, y) for y, x in np.argwhere((m == nd.maximum_filter(m, 11)) & ok)), reverse=True)
        found, false_alarms = {}, 0
        for _, x, y in peaks:
            distance = np.hypot(units[:, 0] - x, units[:, 1] - y)
            if distance.min() <= MATCH_PX:
                found.setdefault(int(distance.argmin()), false_alarms)
            else:
                false_alarms += 1
        order = sorted(found.values())
        best = nd.maximum_filter(m, footprint=disc)
        at_units = np.array([best[round(y), round(x)] for x, y in units])
        if name == "9k113-wide":
            marks[key] = np.sort(at_units)[::-1][PASS_RANK - 1]
        passed, chance = (at_units >= marks[key]).sum(), (best[spots[:, 0], spots[:, 1]] >= marks[key]).mean()
        every = order[-1] if len(order) == len(units) else "not all"
        print(f"  {key:21s} {passed:>10d}/{len(units):<4d} {100 * chance:>16.1f}%   {order[(len(units) + 1) // 2 - 1]} / {every}")
        if out and key.endswith("isolated"):
            marked = picture.copy()
            draw = ImageDraw.Draw(marked)
            for _, x, y in peaks[:30]:
                hit = np.hypot(units[:, 0] - x, units[:, 1] - y).min() <= MATCH_PX
                draw.rectangle((x - 9, y - 9, x + 9, y + 9), outline=(0, 255, 0) if hit else (255, 0, 0))
            marked.save(out / f"{name}-{key.replace(', ', '-').replace(' ', '-')}.png")


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if out:
        out.mkdir(parents=True, exist_ok=True)
    marks = {}
    for name, scene in SCENES.items():  # the wide picture comes first: it sets the pass marks for the others
        run(name, scene, marks, out)


if __name__ == "__main__":
    main()
