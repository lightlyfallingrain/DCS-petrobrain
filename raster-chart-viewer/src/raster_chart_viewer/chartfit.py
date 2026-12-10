"""The runtime half of a chart <-> DCS fit (plan Stage 2/3, [[RC-4]]).

A `ChartFit` maps DCS x/z (metres, DCS-authoritative, `.miz`'s 2-D `x`
north / `y` east, with `y` renamed `z` once in `sheets.py`'s
`api_point_to_xz`) to chart px and back, for one (terrain, tier). It
holds no lat/lon and imports neither `pyproj` nor `dcs_coords` -- the
runtime viewer's one dependency stays Pillow (plan "Settled by this
plan": "the runtime viewer does not import the shared library"). Lat/lon
and MGRS are needed only to *build* a fit (the offline `fit_chart.py`
tool, Stage 2, not yet written), from the printed graticule and grid.

The fit model is one or more `AffinePiece`s, each valid over its own
closed box in DCS x/z. Stage 2's grid fit (2b) writes a single piece
covering the whole chart; the feature-anchored correction (2d), built
only if the DCS-feature gate needs it, would write one piece per sheet.
Either way this module's shape does not change -- it was named
"model, pieces, valid region, residual report" in the plan precisely so
a later, denser fit slots in without a `sheets.py`/`server.py` change.

A fit file is **never partially trusted**: `load_fit` refuses a file that
is malformed, carries a non-finite number anywhere, has no pieces, has a
singular (non-invertible) piece, or reports a failed acceptance
(`confidence` outside the allowed set) -- each raises `ValueError`, which
the server treats the same as "no fit for this terrain/tier"
(409 `terrain_not_fitted`), never a crash and never a guess.
"""

from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

#: The only two confidence values a fit file may report. "provisional":
#: Stage 2's DCS-feature gate passed on its own measurement. "confirmed":
#: Stage 5's in-sim flight check also passed. Anything else is a fit that
#: failed its own acceptance and must never be loaded (plan Stage 2
#: gate diagram, "STOP" branch never writes a file at all, but a hand-
#: edited or corrupted one could still claim a third value).
ALLOWED_CONFIDENCE = ("provisional", "confirmed")


def _is_finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


@dataclass(frozen=True, slots=True)
class AffinePiece:
    """One affine piece: `px = a*x + b*z + c`, `py = d*x + e*z + f`,
    valid only inside the closed box `[x_min, x_max] x [z_min, z_max]`
    (DCS metres). Invertible by construction -- `load_fit` rejects a
    piece whose `a*e - b*d` determinant is (numerically) zero, since a
    degenerate piece could map a real point to every px or none."""

    x_min: float
    x_max: float
    z_min: float
    z_max: float
    a: float
    b: float
    c: float
    d: float
    e: float
    f: float

    def contains_xz(self, x: float, z: float) -> bool:
        return self.x_min <= x <= self.x_max and self.z_min <= z <= self.z_max

    def forward(self, x: float, z: float) -> tuple[float, float]:
        return self.a * x + self.b * z + self.c, self.d * x + self.e * z + self.f

    def determinant(self) -> float:
        return self.a * self.e - self.b * self.d

    def inverse_xz(self, px: float, py: float) -> tuple[float, float]:
        """The exact affine inverse -- not clamped, not checked against
        this piece's own valid region (the caller, `ChartFit.px_to_xz`,
        does that: an inverse that lands outside this piece's box means
        `(px, py)` belongs to a different piece, or to none)."""
        det = self.determinant()
        x = (self.e * (px - self.c) - self.b * (py - self.f)) / det
        z = (self.a * (py - self.f) - self.d * (px - self.c)) / det
        return x, z

    def local_scale_px_per_m(self) -> float:
        """px per metre at any point in this piece -- an affine's linear
        scale is uniform, so no "at" point is needed. `sqrt(|det|)` is
        the geometric-mean scale (px^2/m^2 -> px/m), sane for the
        near-similarity transforms a chart fit actually produces (no
        large shear expected; Stage 2's residual report would flag one
        long before this runs)."""
        return math.sqrt(abs(self.determinant()))


@dataclass(frozen=True, slots=True)
class ChartFit:
    """One terrain/tier's chart <-> DCS fit, with the same
    provenance/confidence shape as `dcs_coords.projections.TmercParams`
    and `world-model/src/raster/registration.py`'s `RasterRegistration`
    (root `CLAUDE.md`'s provenance-and-confidence invariant)."""

    terrain: str
    tier: str
    fit_id: str
    pieces: tuple[AffinePiece, ...]
    source: str
    confidence: str
    dcs_version: str
    accept_median_m: float
    accept_max_m: float

    def _piece_for_xz(self, x: float, z: float) -> AffinePiece | None:
        for piece in self.pieces:
            if piece.contains_xz(x, z):
                return piece
        return None

    def xz_to_px(self, x: float, z: float) -> tuple[float, float] | None:
        """Chart px for a DCS x/z point, or `None` if it is outside
        every piece's valid region (never clamped onto the chart edge --
        root `CLAUDE.md`'s "sane values" invariant: an off-chart point is
        refused, not guessed at)."""
        if not (math.isfinite(x) and math.isfinite(z)):
            return None
        piece = self._piece_for_xz(x, z)
        if piece is None:
            return None
        return piece.forward(x, z)

    def px_to_xz(self, px: float, py: float) -> tuple[float, float] | None:
        """The inverse of `xz_to_px`: tries each piece's exact affine
        inverse and keeps the one that lands back inside that same
        piece's own valid region (a piece's forward map is only ever
        trusted on its own box, so its inverse is checked the same way).
        `None` if no piece's inverse lands in its own region."""
        if not (math.isfinite(px) and math.isfinite(py)):
            return None
        for piece in self.pieces:
            x, z = piece.inverse_xz(px, py)
            if math.isfinite(x) and math.isfinite(z) and piece.contains_xz(x, z):
                return x, z
        return None

    def metres_to_px(self, at_x: float, at_z: float, metres: float) -> float | None:
        """`metres` (a size: a radius, a line width, a text height)
        converted to chart px, using the local scale of whichever piece
        covers `(at_x, at_z)`. `None` if that point is off-chart (same
        refusal as `xz_to_px`) or `metres` is not finite."""
        if not math.isfinite(metres):
            return None
        piece = self._piece_for_xz(at_x, at_z)
        if piece is None or not (math.isfinite(at_x) and math.isfinite(at_z)):
            return None
        scale = piece.local_scale_px_per_m()
        px = metres * scale
        return px if math.isfinite(px) else None


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _parse_piece(raw: Any) -> AffinePiece:
    _require(isinstance(raw, dict), "each piece must be an object")
    fields = ("x_min", "x_max", "z_min", "z_max", "a", "b", "c", "d", "e", "f")
    values: dict[str, float] = {}
    for name in fields:
        value = raw.get(name)
        _require(_is_finite_number(value), f"piece.{name} must be a finite number")
        values[name] = float(value)
    piece = AffinePiece(**values)
    _require(piece.x_min <= piece.x_max, "piece.x_min must be <= x_max")
    _require(piece.z_min <= piece.z_max, "piece.z_min must be <= z_max")
    _require(abs(piece.determinant()) > 1e-9, "piece's affine model is singular")
    return piece


def load_fit(path: Path) -> ChartFit:
    """Loads and validates a fit file written by the offline
    `fit_chart.py write` step (Stage 2, not yet built). Raises
    `ValueError` for anything malformed, non-finite, or reporting a
    failed acceptance; `FileNotFoundError`/`OSError` propagate as-is for
    a missing/unreadable path -- the caller (`server.py`'s fit loading
    at construction) treats every one of these the same way: this
    terrain/tier has no fit, so its HQ sheets are 409
    `terrain_not_fitted`, never a half-trusted guess."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: not valid JSON ({exc})") from exc
    _require(isinstance(raw, dict), "fit file must be a JSON object")

    for name in ("terrain", "tier", "fit_id", "source", "confidence", "dcs_version"):
        _require(
            isinstance(raw.get(name), str) and raw[name] != "",
            f"{name} must be a non-empty string",
        )
    _require(
        raw["confidence"] in ALLOWED_CONFIDENCE,
        f"confidence must be one of {ALLOWED_CONFIDENCE}",
    )

    for name in ("accept_median_m", "accept_max_m"):
        _require(_is_finite_number(raw.get(name)), f"{name} must be a finite number")
        _require(raw[name] >= 0, f"{name} must not be negative")

    pieces_raw = raw.get("pieces")
    _require(
        isinstance(pieces_raw, list) and len(pieces_raw) > 0,
        "pieces must be a non-empty list",
    )
    pieces = tuple(_parse_piece(p) for p in pieces_raw)

    return ChartFit(
        terrain=raw["terrain"],
        tier=raw["tier"],
        fit_id=raw["fit_id"],
        pieces=pieces,
        source=raw["source"],
        confidence=raw["confidence"],
        dcs_version=raw["dcs_version"],
        accept_median_m=float(raw["accept_median_m"]),
        accept_max_m=float(raw["accept_max_m"]),
    )


def load_fits_dir(fits_dir: Path) -> dict[tuple[str, str], ChartFit]:
    """Every valid fit under `fits_dir` (non-recursive, `*.json`), keyed
    by `(terrain, tier)` from the file's own contents, never the
    filename. A bad file is logged and skipped, not raised -- one
    malformed fit must never take down every terrain's HQ sheets, and a
    terrain with no valid fit simply gets 409 `terrain_not_fitted`."""
    fits: dict[tuple[str, str], ChartFit] = {}
    if not fits_dir.is_dir():
        return fits
    for candidate in sorted(fits_dir.glob("*.json")):
        try:
            fit = load_fit(candidate)
        except (ValueError, OSError) as exc:
            logger.warning("skipping invalid fit file %s: %s", candidate, exc)
            continue
        fits[(fit.terrain, fit.tier)] = fit
    return fits
