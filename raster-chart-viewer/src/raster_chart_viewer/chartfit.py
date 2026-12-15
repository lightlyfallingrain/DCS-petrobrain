"""The runtime half of a chart <-> DCS fit (plan Stage 2/3, [[RC-4]]).

A `ChartFit` maps DCS x/z (metres, DCS-authoritative, `.miz`'s 2-D `x`
north / `y` east, with `y` renamed `z` once in `sheets.py`'s
`api_point_to_xz`) to chart px and back, for one (terrain, tier). It
holds no lat/lon and imports neither `pyproj` nor `dcs_coords` -- the
runtime viewer's one dependency stays Pillow (plan "Settled by this
plan": "the runtime viewer does not import the shared library"). Lat/lon
and MGRS are needed only to *build* a fit -- the offline `fit_chart.py`
tool, which runs in WSL with `dcs_coords`/pyproj on its own path, never
the server's -- from the printed graticule and grid.

The fit model is one or more pieces, each valid over its own region in
DCS x/z. Stage 2's grid fit (2b) wrote a single `AffinePiece` covering
the whole chart. Stage 2.5 (U20) adds `PolyPiece`: one per 1x1 degree
cell, built by `paper_sheets.build_runtime_pieces` from that stage's
per-cell Coons-patch fit (`paper_sheets.CellModel`) -- a plain affine
cannot approximate that patch's own bow terms to the plan's 5 m bar
(`PolyPiece`'s own docstring), so a piece is a pair of independently-fit
bivariate polynomials instead, forward and inverse never one derived by
inverting the other (a degree > 1 2D map has no closed-form inverse in
general). Both piece
kinds share one 4-method interface (`Piece`, below) -- named "model,
pieces, valid region, residual report" in the plan precisely so a
denser fit slots in without a `sheets.py`/`server.py` change, which is
exactly what Stage 2.5 does.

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
from collections.abc import Sequence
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


def poly_piece_basis(u: float, v: float, degree: int) -> tuple[float, ...]:
    """Every monomial `u**i * v**j` with `i + j <= degree`, ascending by
    total degree then `i` -- the basis a `PolyPiece`'s forward/inverse
    polynomial is evaluated against. Shared, pure, and public so
    `paper_sheets.build_runtime_pieces` (which fits the matching
    coefficients by least squares, escalating `degree` only until the
    measured approximation error clears Stage 2.5's 5 m bar) and this
    module's own evaluation can never silently disagree on what a
    coefficient means -- the one reason `paper_sheets.py`, otherwise
    pyproj/chartfit-free, imports this module at all."""
    return tuple(u**i * v ** (d - i) for d in range(degree + 1) for i in range(d + 1))


def _point_on_segment(
    px: float, pz: float, ax: float, az: float, bx: float, bz: float, eps: float
) -> bool:
    """Whether `(px, pz)` lies on the closed segment `(ax, az)-(bx, bz)`,
    to within `eps` -- the cross product (twice the triangle's area)
    near zero for collinearity, then a bounding-box check in place of a
    dot-product range test (cheaper, and exact at the endpoints)."""
    cross = (bx - ax) * (pz - az) - (bz - az) * (px - ax)
    if abs(cross) > eps * max(1.0, math.hypot(bx - ax, bz - az)):
        return False
    return (
        min(ax, bx) - eps <= px <= max(ax, bx) + eps
        and min(az, bz) - eps <= pz <= max(az, bz) + eps
    )


def _point_in_polygon(
    x: float, z: float, region: Sequence[tuple[float, float]]
) -> bool:
    """Whether `(x, z)` is inside `region` (a closed ring, first vertex
    not repeated at the end), **inclusive of the boundary**. A point
    exactly on a shared edge between two adjacent cells' own regions is
    therefore inside *both* polygons -- `ChartFit._piece_for_xz`'s own
    fixed piece order is what then settles it to exactly one (plan,
    "Runtime fit format": "the pieces are ordered, so a point on a seam
    maps to exactly one sheet"), not this function trying to be
    half-open on an arbitrarily rotated edge. Boundary membership is
    checked first and directly (`_point_on_segment`, exact up to `eps`);
    the interior is then the standard even-odd ray-casting rule."""
    n = len(region)
    eps = 1e-6
    for i in range(n):
        ax, az = region[i]
        bx, bz = region[(i + 1) % n]
        if _point_on_segment(x, z, ax, az, bx, bz, eps):
            return True
    inside = False
    for i in range(n):
        ax, az = region[i]
        bx, bz = region[(i + 1) % n]
        if (az > z) != (bz > z):
            x_at_z = ax + (z - az) * (bx - ax) / (bz - az)
            if x < x_at_z:
                inside = not inside
    return inside


def _poly_eval(coeffs: Sequence[float], basis: Sequence[float]) -> float:
    return sum(c * t for c, t in zip(coeffs, basis, strict=True))


@dataclass(frozen=True, slots=True)
class PolyPiece:
    """One 1x1 degree cell's own forward/inverse map (Stage 2.5, U20),
    built by `paper_sheets.build_runtime_pieces` from that stage's
    per-cell Coons patch (`paper_sheets.CellModel`): densely sampled,
    then fit as a pair of independently-fit bivariate polynomials, one
    direction each, never one derived by inverting the other (no
    closed-form inverse for a 2D polynomial map in general). A plain
    `AffinePiece` cannot stand in for this: the Coons patch's own bow
    term puts tens of px of curvature across a single degree, far past
    the plan's 5 m approximation-error bar for a piece
    (`build_runtime_pieces`'s own docstring has the measured figures).

    Each direction's own input is normalised first (`(value - centre) /
    scale`) so the polynomial's higher-degree terms stay numerically
    well-conditioned -- DCS x/z and chart px are both large-magnitude
    (tens of thousands), and a degree-3 term of an unnormalised input
    would need coefficients far too small for `float` to carry safely
    through the fit's own linear solve.

    `region` is the cell's own 4 lat/lon-grid corners mapped through
    the same `latlon_to_xz` callback the piece was built with --
    **never** derived from the (possibly *borrowed*, `build_runtime_
    pieces`) model, so a cell's ownership of its own ground is never in
    question even when the correction field drawn across it is a
    neighbour's. `x_min`/`x_max`/`z_min`/`z_max` is `region`'s own
    bounding box, a quick pre-check before the exact polygon test
    (plan, "Runtime fit format": "the box stays as a quick pre-check" --
    a lat/lon box is rotated in DCS x/z near Syria's west edge, so the
    box alone would overlap a neighbour's)."""

    x_min: float
    x_max: float
    z_min: float
    z_max: float
    region: tuple[tuple[float, float], ...]
    fwd_cx: float
    fwd_cz: float
    fwd_scale: float
    degree: int
    coeffs_px: tuple[float, ...]
    coeffs_py: tuple[float, ...]
    inv_cx: float
    inv_cz: float
    inv_scale: float
    inv_degree: int
    coeffs_x: tuple[float, ...]
    coeffs_z: tuple[float, ...]
    approx_error_m: float

    def contains_xz(self, x: float, z: float) -> bool:
        if not (self.x_min <= x <= self.x_max and self.z_min <= z <= self.z_max):
            return False
        return _point_in_polygon(x, z, self.region)

    def forward(self, x: float, z: float) -> tuple[float, float]:
        basis = poly_piece_basis(
            (x - self.fwd_cx) / self.fwd_scale,
            (z - self.fwd_cz) / self.fwd_scale,
            self.degree,
        )
        return _poly_eval(self.coeffs_px, basis), _poly_eval(self.coeffs_py, basis)

    def inverse_xz(self, px: float, py: float) -> tuple[float, float]:
        basis = poly_piece_basis(
            (px - self.inv_cx) / self.inv_scale,
            (py - self.inv_cz) / self.inv_scale,
            self.inv_degree,
        )
        return _poly_eval(self.coeffs_x, basis), _poly_eval(self.coeffs_z, basis)

    def local_scale_px_per_m(self) -> float:
        """A finite-difference estimate of the forward map's own
        Jacobian determinant at the region's centroid, square-rooted the
        same way `AffinePiece.local_scale_px_per_m` is -- there is no
        closed-form linear part for a degree > 1 polynomial, and this is
        only ever used to size a symbol or a line width, not a position
        (root `CLAUDE.md` tolerates an approximation there that it would
        not tolerate for `xz_to_px`/`px_to_xz`)."""
        cx = sum(p[0] for p in self.region) / len(self.region)
        cz = sum(p[1] for p in self.region) / len(self.region)
        step = max(self.fwd_scale * 1e-3, 1.0)
        p0 = self.forward(cx, cz)
        px_dx = self.forward(cx + step, cz)
        px_dz = self.forward(cx, cz + step)
        a = (px_dx[0] - p0[0]) / step
        d = (px_dx[1] - p0[1]) / step
        b = (px_dz[0] - p0[0]) / step
        e = (px_dz[1] - p0[1]) / step
        return math.sqrt(abs(a * e - b * d))


#: Either piece kind: both expose the same 4 methods (`contains_xz`,
#: `forward`, `inverse_xz`, `local_scale_px_per_m`), so `ChartFit` below
#: dispatches on neither's identity, only on `pieces`' own fixed order
#: (module docstring; plan, "the pieces are ordered").
Piece = AffinePiece | PolyPiece


#: How far, in ground metres, a piece's inverse may miss its own forward map
#: and still be believed: four times the 5 m bar each direction is built to.
_INVERSE_TOLERANCE_M = 20.0


@dataclass(frozen=True, slots=True)
class ChartFit:
    """One terrain/tier's chart <-> DCS fit, with the same
    provenance/confidence shape as `dcs_coords.projections.TmercParams`
    and `world-model/src/raster/registration.py`'s `RasterRegistration`
    (root `CLAUDE.md`'s provenance-and-confidence invariant)."""

    terrain: str
    tier: str
    fit_id: str
    pieces: tuple[Piece, ...]
    source: str
    confidence: str
    dcs_version: str
    accept_median_m: float
    accept_max_m: float

    def _piece_for_xz(
        self, x: float, z: float, among: Sequence[Piece] | None = None
    ) -> Piece | None:
        """The first piece that covers the point. `among`: a subset of
        `pieces`, in their order, already known to hold every candidate."""
        for piece in self.pieces if among is None else among:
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
        trusted on its own box, so its inverse is checked the same way)
        and that maps forward to the point it came from: far outside its
        own cell a polynomial inverse can fold back into that cell.
        `None` if no piece passes both."""
        if not (math.isfinite(px) and math.isfinite(py)):
            return None
        for piece in self.pieces:
            x, z = piece.inverse_xz(px, py)
            if not (math.isfinite(x) and math.isfinite(z)):
                continue
            if not piece.contains_xz(x, z):
                continue
            back = piece.forward(x, z)
            miss_px = math.hypot(back[0] - px, back[1] - py)
            if miss_px <= _INVERSE_TOLERANCE_M * piece.local_scale_px_per_m():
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

    def split_segment(
        self, x0: float, z0: float, x1: float, z1: float
    ) -> list[tuple[float, float]]:
        """`(x0, z0)` and `(x1, z1)` plus every point in between where
        the straight DCS x/z segment between them crosses from one
        piece into another, in order -- `sheets.py`'s own consumer
        (`_parse_mark`'s polyline branch) inserts these into both the
        stored DCS points and the drawn chart px so a route line bends
        at a cell seam exactly where the paper itself does, rather than
        drawing one straight px line across two pieces' own, generally
        different, maps (plan, "Runtime fit format": "the one change
        that reaches outside the fit").

        Generic over *which* piece kind changes (`_piece_for_xz`'s own
        identity, not any piece's internals), by bisection on a coarse
        sample of the segment -- deliberately not derived from a
        piece's own region edges, so this keeps working unchanged if a
        future fit mixes `AffinePiece` and `PolyPiece` or adds a third
        kind. A stretch of the segment with **no** piece at all (a true
        gap) inserts nothing there: there is no fit to bend it against,
        so the best this can do is leave it straight, same as today."""
        # Only the pieces whose box the segment's own box touches: a route's
        # segment meets one or two of a chart's ~136.
        near = [
            p
            for p in self.pieces
            if p.x_min <= max(x0, x1) + 1.0
            and p.x_max >= min(x0, x1) - 1.0
            and p.z_min <= max(z0, z1) + 1.0
            and p.z_max >= min(z0, z1) - 1.0
        ]
        if len(near) < 2:
            return [(x0, z0), (x1, z1)]
        samples = [
            (
                x0 + (x1 - x0) * i / _SPLIT_SEGMENT_STEPS,
                z0 + (z1 - z0) * i / _SPLIT_SEGMENT_STEPS,
            )
            for i in range(_SPLIT_SEGMENT_STEPS + 1)
        ]
        pieces = [self._piece_for_xz(x, z, near) for x, z in samples]
        splits: list[tuple[float, float]] = [(x0, z0)]
        for i in range(_SPLIT_SEGMENT_STEPS):
            a, b = pieces[i], pieces[i + 1]
            if a is None or b is None or a is b:
                continue
            lo = i / _SPLIT_SEGMENT_STEPS
            hi = (i + 1) / _SPLIT_SEGMENT_STEPS
            piece_at_lo = a
            for _ in range(_SPLIT_SEGMENT_BISECTIONS):
                mid = (lo + hi) / 2.0
                mx, mz = x0 + (x1 - x0) * mid, z0 + (z1 - z0) * mid
                if self._piece_for_xz(mx, mz, near) is piece_at_lo:
                    lo = mid
                else:
                    hi = mid
            splits.append((x0 + (x1 - x0) * hi, z0 + (z1 - z0) * hi))
        splits.append((x1, z1))
        return splits


#: `split_segment`'s own coarse-sample resolution and bisection depth --
#: a UI-rendering precision knob (how closely a drawn seam jog is
#: located along a polyline segment), not a constant `tuning.py` would
#: govern (root `CLAUDE.md`: that loader exists only in body-layer, and
#: this is not aircraft-control behaviour). 64 steps is finer than any
#: one cell's own seam count on a route of realistic length; 20
#: bisections halve the step interval 20 times, well under a metre even
#: for the mosaic's own ~3,500 px/degree scale.
_SPLIT_SEGMENT_STEPS = 64
_SPLIT_SEGMENT_BISECTIONS = 20


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _parse_point(raw: Any, path: str) -> tuple[float, float]:
    _require(isinstance(raw, (list, tuple)) and len(raw) == 2, f"{path} must be [x, z]")
    x, z = raw[0], raw[1]
    _require(_is_finite_number(x) and _is_finite_number(z), f"{path} must be finite")
    return float(x), float(z)


def _parse_affine_piece(raw: Any) -> AffinePiece:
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


#: A `PolyPiece`'s own coefficient count must match `poly_piece_basis`'s
#: own length at the declared degree exactly, or a hand-edited (or
#: mis-built) fit would silently evaluate the wrong monomial against
#: the wrong coefficient.
_POLY_PIECE_DEGREE_MAX = 6


def _parse_poly_coeffs(raw: Any, path: str, degree: int) -> tuple[float, ...]:
    expected = len(poly_piece_basis(0.0, 0.0, degree))
    _require(
        isinstance(raw, list) and len(raw) == expected,
        f"{path} must be a list of {expected} finite numbers for degree {degree}",
    )
    out = []
    for i, v in enumerate(raw):
        _require(_is_finite_number(v), f"{path}[{i}] must be a finite number")
        out.append(float(v))
    return tuple(out)


def _parse_poly_piece(raw: Any) -> PolyPiece:
    bounds: dict[str, float] = {}
    for name in (
        "x_min",
        "x_max",
        "z_min",
        "z_max",
        "fwd_cx",
        "fwd_cz",
        "fwd_scale",
        "inv_cx",
        "inv_cz",
        "inv_scale",
        "approx_error_m",
    ):
        value = raw.get(name)
        _require(_is_finite_number(value), f"piece.{name} must be a finite number")
        bounds[name] = float(value)
    _require(bounds["x_min"] <= bounds["x_max"], "piece.x_min must be <= x_max")
    _require(bounds["z_min"] <= bounds["z_max"], "piece.z_min must be <= z_max")
    _require(bounds["fwd_scale"] > 0.0, "piece.fwd_scale must be positive")
    _require(bounds["inv_scale"] > 0.0, "piece.inv_scale must be positive")
    _require(
        bounds["approx_error_m"] >= 0.0, "piece.approx_error_m must not be negative"
    )

    region_raw = raw.get("region")
    _require(
        isinstance(region_raw, list) and len(region_raw) >= 3,
        "piece.region must be a list of at least 3 [x, z] points",
    )
    region = tuple(
        _parse_point(p, f"piece.region[{i}]") for i, p in enumerate(region_raw)
    )

    degree = raw.get("degree")
    _require(
        isinstance(degree, int)
        and not isinstance(degree, bool)
        and 1 <= degree <= _POLY_PIECE_DEGREE_MAX,
        f"piece.degree must be an integer in [1, {_POLY_PIECE_DEGREE_MAX}]",
    )
    inv_degree = raw.get("inv_degree")
    _require(
        isinstance(inv_degree, int)
        and not isinstance(inv_degree, bool)
        and 1 <= inv_degree <= _POLY_PIECE_DEGREE_MAX,
        f"piece.inv_degree must be an integer in [1, {_POLY_PIECE_DEGREE_MAX}]",
    )

    return PolyPiece(
        x_min=bounds["x_min"],
        x_max=bounds["x_max"],
        z_min=bounds["z_min"],
        z_max=bounds["z_max"],
        region=region,
        fwd_cx=bounds["fwd_cx"],
        fwd_cz=bounds["fwd_cz"],
        fwd_scale=bounds["fwd_scale"],
        degree=degree,
        coeffs_px=_parse_poly_coeffs(raw.get("coeffs_px"), "piece.coeffs_px", degree),
        coeffs_py=_parse_poly_coeffs(raw.get("coeffs_py"), "piece.coeffs_py", degree),
        inv_cx=bounds["inv_cx"],
        inv_cz=bounds["inv_cz"],
        inv_scale=bounds["inv_scale"],
        inv_degree=inv_degree,
        coeffs_x=_parse_poly_coeffs(raw.get("coeffs_x"), "piece.coeffs_x", inv_degree),
        coeffs_z=_parse_poly_coeffs(raw.get("coeffs_z"), "piece.coeffs_z", inv_degree),
        approx_error_m=bounds["approx_error_m"],
    )


def _parse_piece(raw: Any) -> Piece:
    _require(isinstance(raw, dict), "each piece must be an object")
    kind = raw.get("kind", "affine")
    if kind == "affine":
        return _parse_affine_piece(raw)
    if kind == "poly":
        return _parse_poly_piece(raw)
    raise ValueError(f"piece.kind must be 'affine' or 'poly', got {kind!r}")


#: One piece per 1x1 degree cell, two where the picture is cut: Syria has 136.
#: A lookup walks them in order, so the count bounds what a request can cost.
FIT_PIECES_MAX = 1000


def parse_fit(raw: Any) -> ChartFit:
    """Validates a fit document already parsed from JSON (`load_fit`'s
    own body, factored out so `server.py`'s `PUT .../fits` route can
    validate a request body the same way before ever touching the
    filesystem -- one validator, never a second copy that could drift).
    Raises `ValueError` for anything malformed, non-finite, or
    reporting a failed acceptance."""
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
    _require(len(pieces_raw) <= FIT_PIECES_MAX, f"more than {FIT_PIECES_MAX} pieces")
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


def load_fit(path: Path) -> ChartFit:
    """Loads and validates a fit file written by the offline
    `fit_chart.py build-fit` step (Stage 2.5). Raises `ValueError` for
    anything `parse_fit` rejects; `FileNotFoundError`/`OSError`
    propagate as-is for a missing/unreadable path -- the caller
    (`server.py`'s fit loading at construction) treats every one of
    these the same way: this terrain/tier has no fit, so its HQ sheets
    are 409 `terrain_not_fitted`, never a half-trusted guess."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: not valid JSON ({exc})") from exc
    return parse_fit(raw)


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
