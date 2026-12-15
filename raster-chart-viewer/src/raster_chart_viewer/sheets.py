"""HQ chart layers: the sheet store (plan Stage 3, [[RC-4]]; re-keyed
from terrain to mission short key, plan Stage 4, [[RC-5]]).

Video game add-on context: an HQ "sheet" is a transparent-film overlay
the Mission Interpreter (later; `tools/send_test_sheet.py` stands in for
it now) lays on the chart through the REST API `server.py` exposes --
route lines, circles and text, nothing that touches real hardware.

One `SheetStore` per **mission short key** (RC-5: HQ sheets move from
per-terrain to per-mission, so a mission restart in DCS -- which keeps
the same key -- never wipes them, matching chart layers/drawings'
own persistence), lock-guarded, persisted as
`<state-dir>/hq-sheets-<key>.json` (atomic `os.replace`, so a crash
mid-write never leaves a half-written file for the next load to trust).
`terrain` is kept as a field (needed to pick the right `ChartFit` --
unlike `mission_layers.MissionLayerStore`, this store draws DCS-
coordinate ink and so always needs one) rather than part of the
identity: **a mission is always exactly one terrain**, so it is looked
up once per store, set the first time a sheet is created for that key,
never threaded through a route's URL. A sheet moves
`draft -> published -> binned` (plan "Sheet lifecycle" diagram):

- a **draft** is invisible to `GET` and is where the caller batches
  marks (`add_marks`, atomic: a batch with any bad mark stores nothing);
- **publish** makes it visible to every page polling this terrain, from
  then on immutable to the caller (409 on a further `add_marks`);
- **bin** (the page's own action) stops it being delivered to a *new*
  poll, but is never a silent evict of a sheet nobody binned -- the
  "Published (not binned)" cap (plan Bounds table) answers 429
  `too_many_sheets` at the cap rather than dropping the oldest
  (E7, "never silently lost"; plan-aligner finding
  `project_hq_chart_layers_cap_overflow_vs_e7.md`).

Binned sheets become tombstones (so a repeated `bin` POST stays
idempotent and a late poll never resurrects one) and are themselves
capped (`TOMBSTONES_MAX`); past the cap the oldest tombstones are
dropped entirely -- that *is* a silent loss, but only of bookkeeping for
a sheet every open page has already stopped being offered, never of a
published sheet or anyone's ink.

Every mark's caller-given DCS x/z is kept alongside its derived chart px
(plan "Fit provenance on every sheet"), so a later refit could re-derive
px without trusting stale pixels; this stage does not yet have a second
fit to test that against (Stage 2), so `_load` recomputes px from the
stored x/z with whatever fit is active *now*, falling back to the
stored px only if that recompute fails (a point that was on-chart under
the fit that created it but would be off-chart under the one now loaded)
-- a local, reversible choice: re-deriving is preferred, but a mark is
never silently dropped for it.
"""

from __future__ import annotations

import json
import math
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from raster_chart_viewer.chartfit import ChartFit

#: Sheet lifecycle states (plan "Sheet lifecycle and the fields that move
#: with it").
STATE_DRAFT = "draft"
STATE_PUBLISHED = "published"
STATE_BINNED = "binned"

#: Mark kinds the API accepts (plan "Server API (Stage 3) -- contract").
KIND_CIRCLE = "circle"
KIND_POLYLINE = "polyline"
KIND_TEXT = "text"
MARK_KINDS = (KIND_CIRCLE, KIND_POLYLINE, KIND_TEXT)

#: Mirrors `static/drawing.js`'s own `ALLOWED_COLORS` -- the three pens.
ALLOWED_COLORS = ("red", "blue", "black")

#: Optional fill under a *closed* polyline -- a named, page-defined
#: translucent backdrop, never a caller-chosen colour or alpha (MI-B12,
#: user 2026-12-16: "add dark grey transparent bg to those boxes so that
#: they are easier to read"). Mirrors `HQ_FILLS` in `static/drawing.js`
#: and `static/hq-sheets.js`.
ALLOWED_FILLS = ("backdrop",)

#: --- Bounds (plan "Bounds" table, first cuts) --------------------------
#: Every one of these is a behaviour-affecting constant in spirit (it
#: changes what a sheet can hold or how long a draft lives), but
#: `body-layer/src/tuning.py`'s loader does not exist outside body-layer
#: (root `CLAUDE.md` "Behaviour-affecting constants"); plain module
#: constants with a `#:` comment, as the plan itself notes, rather than a
#: second, improvised mechanism.

#: Request body size cap, checked by `server.py` before any JSON parse.
BODY_MAX_BYTES = 256 * 1024

#: Sheet name length -- the same bound and trim as `drawing.js`'s own
#: `LAYER_NAME_MAX` (a sheet becomes an ordinary layer, named the same
#: way, once it arrives on the page).
NAME_MAX = 40

#: Text-mark length; no control characters (a label, not a document).
TEXT_MAX = 40

#: A sheet may hold at most this many marks in total.
MARKS_PER_SHEET_MAX = 500

#: A polyline's own point count.
POLYLINE_POINTS_MIN = 2
POLYLINE_POINTS_MAX = 1000

#: Every mark's points counted together (a circle/text's `at` counts as
#: one) -- the redraw-cost bound (plan Risks, [[RC-B4]]).
POINTS_PER_SHEET_MAX = 5000

RADIUS_M_MIN = 10.0
RADIUS_M_MAX = 50_000.0
WIDTH_M_MIN = 10.0
WIDTH_M_MAX = 2_000.0
SIZE_M_MIN = 50.0
SIZE_M_MAX = 10_000.0

#: Drafts are desk-side scratch work, not something a flight waits on --
#: capped per terrain and swept away after this long unpublished.
DRAFTS_PER_TERRAIN_MAX = 10
DRAFT_TTL_S = 3600.0

#: Published, un-binned sheets per terrain. At the cap, `create` and
#: `publish` answer 429 `too_many_sheets` -- **never an auto-evict** of a
#: sheet nobody binned (E7; see module docstring).
PUBLISHED_PER_TERRAIN_MAX = 50

#: Binned sheets kept as tombstones before the oldest are dropped.
TOMBSTONES_MAX = 500

#: The pen's own width in chart px at the 32 m tier (`drawing.js`'s
#: `MARKER_WIDTH_CHART_PX`), converted to ground metres -- the default
#: `width_m` for a circle/polyline mark that does not give one. Wide for
#: a route line (plan's own note); the caller can pass a narrower one.
_CHART_M_PER_PX_32M = 32.0
DEFAULT_WIDTH_M = 16.0 * _CHART_M_PER_PX_32M


class SheetError(Exception):
    """Carries the HTTP status and JSON error body `server.py` should
    send -- keeps every validation/bounds/lifecycle rule in this module,
    pure and independently testable, with `server.py` doing only the
    HTTP <-> dict translation."""

    def __init__(self, status: int, error: str, **extra: Any) -> None:
        super().__init__(error)
        self.status = status
        self.error = error
        self.extra = extra

    def body(self) -> dict[str, Any]:
        return {"error": self.error, **self.extra}


def api_point_to_xz(x: float, y: float) -> tuple[float, float]:
    """The API's one coordinate convention, pinned (plan "Settled by
    this plan", "Axis naming"): `[x, y]` is DCS map (`.miz`/Mission
    Editor 2-D) coordinates, `x` north, `y` east, metres. The 3-D world
    (`Vec3`, `dcs_coords`, world-model, body-layer) calls the same east
    axis `z` -- so the one renaming happens here, in this one function,
    never scattered across mark parsing. `test_sheets.py` pins this
    against a real beacon's `position` (whose `z` *is* the `.miz` `y`):
    a swapped axis would put a Syria point hundreds of km off-chart and
    get refused as `off_chart`, never silently wrong."""
    return x, y


def _is_finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _finite_point(value: Any) -> tuple[float, float] | None:
    if (
        isinstance(value, list)
        and len(value) == 2
        and _is_finite_number(value[0])
        and _is_finite_number(value[1])
    ):
        return float(value[0]), float(value[1])
    return None


@dataclass(frozen=True, slots=True)
class StoredMark:
    """One mark as stored: the caller's own ground-plane numbers (DCS
    x/z, metres) for later re-derivation, plus the chart-px form the
    page actually draws (plan "Fit provenance on every sheet")."""

    kind: str
    color: str
    at: tuple[float, float] | None
    points: tuple[tuple[float, float], ...] | None
    radius_m: float | None
    width_m: float | None
    text: str | None
    size_m: float | None
    at_px: tuple[float, float] | None
    points_px: tuple[tuple[float, float], ...] | None
    radius_px: float | None
    width_px: float | None
    size_px: float | None
    fill: str | None = None

    def point_count(self) -> int:
        return len(self.points) if self.points is not None else 1

    def to_wire(self) -> dict[str, Any]:
        """The chart-px form `drawing.js`'s `hq.marks` parses (plan
        Stage 4) -- only the fields that this mark's own `kind` uses."""
        body: dict[str, Any] = {"kind": self.kind, "color": self.color}
        if self.kind == KIND_CIRCLE:
            body["at"] = list(self.at_px) if self.at_px else None
            body["radius_px"] = self.radius_px
            body["width_px"] = self.width_px
        elif self.kind == KIND_POLYLINE:
            body["points"] = [list(p) for p in self.points_px] if self.points_px else []
            body["width_px"] = self.width_px
            if self.fill is not None:
                body["fill"] = self.fill
        else:  # KIND_TEXT
            body["at"] = list(self.at_px) if self.at_px else None
            body["text"] = self.text
            body["size_px"] = self.size_px
        return body

    def to_raw(self) -> dict[str, Any]:
        """The caller's own ground-plane numbers, for persistence."""
        body: dict[str, Any] = {"kind": self.kind, "color": self.color}
        if self.kind == KIND_CIRCLE:
            body["at"] = list(self.at) if self.at else None
            body["radius_m"] = self.radius_m
            body["width_m"] = self.width_m
        elif self.kind == KIND_POLYLINE:
            body["points"] = [list(p) for p in self.points] if self.points else []
            body["width_m"] = self.width_m
            if self.fill is not None:
                body["fill"] = self.fill
        else:
            body["at"] = list(self.at) if self.at else None
            body["text"] = self.text
            body["size_m"] = self.size_m
        return body


@dataclass
class Sheet:
    """One HQ sheet, server-side. `created_at`/`published_at`/
    `binned_at` are `time.time()` values, used only for draft expiry and
    tombstone eviction ordering -- never shown to a caller."""

    id: str
    name: str
    state: str
    created_at: float
    marks: list[StoredMark] = field(default_factory=list)
    fit_id: str = ""
    fit_confidence: str = ""
    published_at: float | None = None
    binned_at: float | None = None

    def point_count(self) -> int:
        return sum(m.point_count() for m in self.marks)


def _validate_name(name: Any) -> str:
    if not isinstance(name, str):
        raise SheetError(400, "name must be a string")
    clean = " ".join(name.split()).strip()[:NAME_MAX]
    if not clean:
        raise SheetError(400, "name must not be empty")
    return clean


def _validate_color(raw: Any) -> str:
    if raw not in ALLOWED_COLORS:
        raise SheetError(
            422, "invalid_mark", reason=f"color must be one of {ALLOWED_COLORS}"
        )
    return str(raw)


def _validate_bounded(value: Any, lo: float, hi: float, field_name: str) -> float:
    if not _is_finite_number(value):
        raise SheetError(
            422, "invalid_mark", reason=f"{field_name} must be a finite number"
        )
    v = float(value)
    if not (lo <= v <= hi):
        raise SheetError(
            422, "invalid_mark", reason=f"{field_name} must be from {lo} to {hi}"
        )
    return v


def _validate_text(raw: Any) -> str:
    if not isinstance(raw, str):
        raise SheetError(422, "invalid_mark", reason="text must be a string")
    if not (1 <= len(raw) <= TEXT_MAX):
        raise SheetError(
            422, "invalid_mark", reason=f"text must be 1 to {TEXT_MAX} characters"
        )
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in raw):
        raise SheetError(
            422, "invalid_mark", reason="text must not contain control characters"
        )
    return raw


def _convert_point(x: float, z: float, fit: ChartFit) -> tuple[float, float]:
    """`(x, z)` to chart px via `fit`, or `SheetError(422, off_chart)` --
    never a clamp onto the chart edge (sane values)."""
    px = fit.xz_to_px(x, z)
    if px is None:
        raise SheetError(422, "invalid_mark", reason="point is off-chart")
    return px


def _convert_size(
    x: float, z: float, metres: float, fit: ChartFit, field_name: str
) -> float:
    px = fit.metres_to_px(x, z, metres)
    if px is None:
        raise SheetError(
            422, "invalid_mark", reason=f"{field_name}'s anchor point is off-chart"
        )
    return px


def _parse_mark(raw: Any, fit: ChartFit) -> StoredMark:
    if not isinstance(raw, dict):
        raise SheetError(422, "invalid_mark", reason="mark must be an object")
    kind = raw.get("kind")
    if kind not in MARK_KINDS:
        raise SheetError(
            422, "invalid_mark", reason=f"kind must be one of {MARK_KINDS}"
        )
    color = _validate_color(raw.get("color"))

    if kind == KIND_CIRCLE:
        at = _finite_point(raw.get("at"))
        if at is None:
            raise SheetError(
                422, "invalid_mark", reason="at must be [x, y] of finite numbers"
            )
        radius_m = _validate_bounded(
            raw.get("radius_m"), RADIUS_M_MIN, RADIUS_M_MAX, "radius_m"
        )
        width_m = _validate_bounded(
            raw.get("width_m", DEFAULT_WIDTH_M), WIDTH_M_MIN, WIDTH_M_MAX, "width_m"
        )
        dcs_x, dcs_z = api_point_to_xz(*at)
        at_px = _convert_point(dcs_x, dcs_z, fit)
        radius_px = _convert_size(dcs_x, dcs_z, radius_m, fit, "radius_m")
        width_px = _convert_size(dcs_x, dcs_z, width_m, fit, "width_m")
        return StoredMark(
            kind=kind,
            color=color,
            at=(dcs_x, dcs_z),
            points=None,
            radius_m=radius_m,
            width_m=width_m,
            text=None,
            size_m=None,
            at_px=at_px,
            points_px=None,
            radius_px=radius_px,
            width_px=width_px,
            size_px=None,
        )

    if kind == KIND_POLYLINE:
        raw_points = raw.get("points")
        if not isinstance(raw_points, list) or not (
            POLYLINE_POINTS_MIN <= len(raw_points) <= POLYLINE_POINTS_MAX
        ):
            raise SheetError(
                422,
                "invalid_mark",
                reason=f"points must be a list of {POLYLINE_POINTS_MIN} to {POLYLINE_POINTS_MAX} points",
            )
        width_m = _validate_bounded(
            raw.get("width_m", DEFAULT_WIDTH_M), WIDTH_M_MIN, WIDTH_M_MAX, "width_m"
        )
        fill = raw.get("fill")
        if fill is not None:
            if fill not in ALLOWED_FILLS:
                raise SheetError(
                    422,
                    "invalid_mark",
                    reason=f"fill must be one of {ALLOWED_FILLS}",
                )
            if raw_points[0] != raw_points[-1]:
                raise SheetError(
                    422,
                    "invalid_mark",
                    reason="fill needs a closed polyline (last point equal to the first)",
                )
        dcs_points: list[tuple[float, float]] = []
        px_points: list[tuple[float, float]] = []
        for point in raw_points:
            finite = _finite_point(point)
            if finite is None:
                raise SheetError(
                    422,
                    "invalid_mark",
                    reason="every polyline point must be [x, y] of finite numbers",
                )
            dcs_x, dcs_z = api_point_to_xz(*finite)
            if dcs_points:
                # A straight DCS x/z segment crossing a fit-piece seam
                # (plan, "Runtime fit format": "the one change that
                # reaches outside the fit") gains the crossing point, in
                # both the stored x/z and the drawn px, so the route
                # bends at the seam exactly where the paper itself does
                # instead of drawing one straight px line through two
                # pieces' own, generally different, maps. `[1:-1]`: the
                # segment's own two endpoints are added by the normal
                # per-point flow below, on this iteration and the last.
                prev_x, prev_z = dcs_points[-1]
                for split_x, split_z in fit.split_segment(prev_x, prev_z, dcs_x, dcs_z)[
                    1:-1
                ]:
                    dcs_points.append((split_x, split_z))
                    px_points.append(_convert_point(split_x, split_z, fit))
            dcs_points.append((dcs_x, dcs_z))
            px_points.append(_convert_point(dcs_x, dcs_z, fit))
            if len(dcs_points) > POLYLINE_POINTS_MAX:
                raise SheetError(
                    422,
                    "invalid_mark",
                    reason=(
                        f"more than {POLYLINE_POINTS_MAX} points after seam-splitting"
                    ),
                )
        width_px = _convert_size(
            dcs_points[0][0], dcs_points[0][1], width_m, fit, "width_m"
        )
        return StoredMark(
            kind=kind,
            color=color,
            at=None,
            points=tuple(dcs_points),
            radius_m=None,
            width_m=width_m,
            text=None,
            size_m=None,
            at_px=None,
            points_px=tuple(px_points),
            radius_px=None,
            width_px=width_px,
            size_px=None,
            fill=fill,
        )

    # KIND_TEXT
    at = _finite_point(raw.get("at"))
    if at is None:
        raise SheetError(
            422, "invalid_mark", reason="at must be [x, y] of finite numbers"
        )
    text = _validate_text(raw.get("text"))
    size_m = _validate_bounded(raw.get("size_m"), SIZE_M_MIN, SIZE_M_MAX, "size_m")
    dcs_x, dcs_z = api_point_to_xz(*at)
    at_px = _convert_point(dcs_x, dcs_z, fit)
    size_px = _convert_size(dcs_x, dcs_z, size_m, fit, "size_m")
    return StoredMark(
        kind=kind,
        color=color,
        at=(dcs_x, dcs_z),
        points=None,
        radius_m=None,
        width_m=None,
        text=text,
        size_m=size_m,
        at_px=at_px,
        points_px=None,
        radius_px=None,
        width_px=None,
        size_px=size_px,
    )


class SheetStore:
    """One mission's HQ sheets (module docstring: keyed by mission
    short key, `terrain` kept as a field for the fit lookup). Every
    public method takes the internal lock for its whole duration,
    including persistence -- a read (`list_since`) and a write never
    interleave, and a crash mid-persist never leaves a torn file
    (atomic `os.replace`)."""

    def __init__(self, key: str, terrain: str, fit: ChartFit, state_path: Path) -> None:
        # Not read back anywhere yet (optional refinement, RC-5 review round 1) -- kept on the
        # instance rather than discarded because the caller (server.py) already has it and a
        # future log/debug message naming which mission key a store's error belongs to would
        # want it without re-deriving from `state_path`'s filename.
        self._key = key
        self._terrain = terrain
        self._fit = fit
        self._state_path = state_path
        self._lock = threading.Lock()
        self._revision = 0
        self._sheets: dict[str, Sheet] = {}
        self._load()

    @property
    def revision(self) -> int:
        with self._lock:
            return self._revision

    def has_sheet(self, sheet_id: str) -> bool:
        """Whether this store holds `sheet_id` -- the server's sheet-id
        routes (`/api/v1/sheets/<id>/...`) carry no terrain, so this is
        how `server.py` finds the one store (of possibly several) that
        owns a given id, before delegating to it for the real,
        lock-guarded lifecycle check."""
        with self._lock:
            return sheet_id in self._sheets

    def fit_summary(self) -> dict[str, Any]:
        return {
            "confidence": self._fit.confidence,
            "accept_median_m": self._fit.accept_median_m,
            "accept_max_m": self._fit.accept_max_m,
        }

    def _expire_drafts(self, now: float) -> None:
        expired = [
            sheet_id
            for sheet_id, sheet in self._sheets.items()
            if sheet.state == STATE_DRAFT and now - sheet.created_at > DRAFT_TTL_S
        ]
        for sheet_id in expired:
            del self._sheets[sheet_id]

    def _evict_tombstones(self) -> None:
        tombstones = sorted(
            (s for s in self._sheets.values() if s.state == STATE_BINNED),
            key=lambda s: s.binned_at or 0.0,
        )
        overflow = len(tombstones) - TOMBSTONES_MAX
        for sheet in tombstones[: max(0, overflow)]:
            del self._sheets[sheet.id]

    def _count(self, state: str) -> int:
        return sum(1 for s in self._sheets.values() if s.state == state)

    def create_draft(self, name: Any) -> Sheet:
        clean_name = _validate_name(name)
        with self._lock:
            now = time.time()
            self._expire_drafts(now)
            if self._count(STATE_DRAFT) >= DRAFTS_PER_TERRAIN_MAX:
                raise SheetError(429, "too_many_drafts")
            if self._count(STATE_PUBLISHED) >= PUBLISHED_PER_TERRAIN_MAX:
                raise SheetError(429, "too_many_sheets")
            sheet = Sheet(
                id=str(uuid.uuid4()),
                name=clean_name,
                state=STATE_DRAFT,
                created_at=now,
                fit_id=self._fit.fit_id,
                fit_confidence=self._fit.confidence,
            )
            self._sheets[sheet.id] = sheet
            # A draft is invisible to GET (plan E3), so it never moves
            # the revision counter; nothing is persisted either, to keep
            # a crash-recovered store free of scratch work nobody asked
            # to keep. Lost on restart -- that is the drafts-are-desk-
            # side-scratch-work premise, not E7 (which is about
            # published ink).
            return sheet

    def _get(self, sheet_id: str) -> Sheet:
        sheet = self._sheets.get(sheet_id)
        if sheet is None:
            raise SheetError(404, f"unknown sheet: {sheet_id}")
        return sheet

    def delete_draft(self, sheet_id: str) -> None:
        with self._lock:
            sheet = self._get(sheet_id)
            if sheet.state != STATE_DRAFT:
                raise SheetError(409, "published")
            del self._sheets[sheet_id]

    def add_marks(self, sheet_id: str, raw_marks: Any) -> int:
        if not isinstance(raw_marks, list):
            raise SheetError(
                422, "invalid_mark", mark_index=0, reason="marks must be a list"
            )
        with self._lock:
            now = time.time()
            self._expire_drafts(now)
            sheet = self._get(sheet_id)
            if sheet.state != STATE_DRAFT:
                raise SheetError(409, "not_a_draft")
            existing_marks = len(sheet.marks)
            existing_points = sheet.point_count()
            parsed: list[StoredMark] = []
            for index, raw in enumerate(raw_marks):
                try:
                    mark = _parse_mark(raw, self._fit)
                except SheetError as exc:
                    exc.extra["mark_index"] = index
                    raise
                if existing_marks + len(parsed) + 1 > MARKS_PER_SHEET_MAX:
                    raise SheetError(
                        422,
                        "invalid_mark",
                        mark_index=index,
                        reason="too many marks on this sheet",
                    )
                existing_points += mark.point_count()
                if existing_points > POINTS_PER_SHEET_MAX:
                    raise SheetError(
                        422,
                        "invalid_mark",
                        mark_index=index,
                        reason="too many points on this sheet",
                    )
                parsed.append(mark)
            # Atomic: nothing above mutated `sheet.marks` -- a failure on
            # mark N stores none of the batch (plan "Never a partial
            # draw").
            sheet.marks.extend(parsed)
            return len(sheet.marks)

    def publish(self, sheet_id: str) -> None:
        with self._lock:
            now = time.time()
            self._expire_drafts(now)
            sheet = self._get(sheet_id)
            if sheet.state != STATE_DRAFT:
                raise SheetError(409, "not_a_draft")
            if not sheet.marks:
                raise SheetError(409, "no_marks")
            if self._count(STATE_PUBLISHED) >= PUBLISHED_PER_TERRAIN_MAX:
                raise SheetError(429, "too_many_sheets")
            sheet.state = STATE_PUBLISHED
            sheet.published_at = now
            self._revision += 1
            self._persist()

    def bin(self, sheet_id: str) -> None:
        """Idempotent: binning an already-binned sheet is still a 200,
        no-op past the state change and revision bump it already had."""
        with self._lock:
            sheet = self._get(sheet_id)
            if sheet.state == STATE_BINNED:
                return
            if sheet.state != STATE_PUBLISHED:
                raise SheetError(409, "not_published")
            sheet.state = STATE_BINNED
            sheet.binned_at = time.time()
            self._revision += 1
            self._evict_tombstones()
            self._persist()

    def list_since(self, since: int) -> dict[str, Any]:
        with self._lock:
            if since == self._revision:
                return {"revision": self._revision}
            published = sorted(
                (s for s in self._sheets.values() if s.state == STATE_PUBLISHED),
                key=lambda s: s.published_at or 0.0,
            )
            return {
                "revision": self._revision,
                "sheets": [
                    {
                        "id": s.id,
                        "name": s.name,
                        "marks_px": [m.to_wire() for m in s.marks],
                    }
                    for s in published
                ],
            }

    # --- persistence -----------------------------------------------------

    def _persist(self) -> None:
        payload = {
            "terrain": self._terrain,
            "revision": self._revision,
            "sheets": [self._sheet_to_disk(s) for s in self._sheets.values()],
        }
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._state_path.with_suffix(self._state_path.suffix + ".tmp")
        tmp_path.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp_path, self._state_path)

    @staticmethod
    def _sheet_to_disk(sheet: Sheet) -> dict[str, Any]:
        return {
            "id": sheet.id,
            "name": sheet.name,
            "state": sheet.state,
            "created_at": sheet.created_at,
            "published_at": sheet.published_at,
            "binned_at": sheet.binned_at,
            "fit_id": sheet.fit_id,
            "fit_confidence": sheet.fit_confidence,
            "marks": [m.to_raw() | {"px": m.to_wire()} for m in sheet.marks],
        }

    def _load(self) -> None:
        if not self._state_path.is_file():
            return
        try:
            raw = json.loads(self._state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(raw, dict):
            return
        self._revision = (
            int(raw.get("revision", 0))
            if _is_finite_number(raw.get("revision", 0))
            else 0
        )
        for raw_sheet in raw.get("sheets", []):
            sheet = self._sheet_from_disk(raw_sheet)
            if sheet is not None:
                self._sheets[sheet.id] = sheet

    def _sheet_from_disk(self, raw: Any) -> Sheet | None:
        if not isinstance(raw, dict) or not isinstance(raw.get("id"), str):
            return None
        marks: list[StoredMark] = []
        for raw_mark in raw.get("marks", []):
            mark = self._mark_from_disk(raw_mark)
            if mark is not None:
                marks.append(mark)
        return Sheet(
            id=raw["id"],
            name=str(raw.get("name", raw["id"]))[:NAME_MAX] or raw["id"],
            state=raw.get("state", STATE_DRAFT),
            created_at=float(raw.get("created_at", 0.0)),
            marks=marks,
            fit_id=str(raw.get("fit_id", "")),
            fit_confidence=str(raw.get("fit_confidence", "")),
            published_at=raw.get("published_at"),
            binned_at=raw.get("binned_at"),
        )

    def _mark_from_disk(self, raw: Any) -> StoredMark | None:
        """Re-derives px from the stored x/z with *this run's* fit
        (module docstring); falls back to the stored px only if that
        point is off-chart under the now-loaded fit, so a load never
        silently drops a mark."""
        if not isinstance(raw, dict) or raw.get("kind") not in MARK_KINDS:
            return None
        kind = raw["kind"]
        color = raw.get("color")
        if color not in ALLOWED_COLORS:
            return None
        stored_px = raw.get("px", {})

        def recompute_point(
            ground: Any, fallback_px: Any
        ) -> tuple[float, float] | None:
            point = _finite_point(ground)
            if point is not None:
                recomputed = self._fit.xz_to_px(*point)
                if recomputed is not None:
                    return recomputed
            return _finite_point(fallback_px)

        def recompute_size(
            ground_at: Any, metres: Any, fallback_px: Any
        ) -> float | None:
            point = _finite_point(ground_at)
            if point is not None and _is_finite_number(metres):
                recomputed = self._fit.metres_to_px(point[0], point[1], float(metres))
                if recomputed is not None:
                    return recomputed
            return float(fallback_px) if _is_finite_number(fallback_px) else None

        if kind == KIND_CIRCLE:
            at = _finite_point(raw.get("at"))
            at_px = recompute_point(raw.get("at"), stored_px.get("at"))
            if at is None or at_px is None:
                return None
            return StoredMark(
                kind=kind,
                color=color,
                at=at,
                points=None,
                radius_m=raw.get("radius_m"),
                width_m=raw.get("width_m"),
                text=None,
                size_m=None,
                at_px=at_px,
                points_px=None,
                radius_px=recompute_size(
                    raw.get("at"), raw.get("radius_m"), stored_px.get("radius_px")
                ),
                width_px=recompute_size(
                    raw.get("at"), raw.get("width_m"), stored_px.get("width_px")
                ),
                size_px=None,
            )
        if kind == KIND_POLYLINE:
            raw_points = raw.get("points") or []
            points = tuple(
                p for p in (_finite_point(pt) for pt in raw_points) if p is not None
            )
            stored_px_points = stored_px.get("points") or []
            points_px = []
            for i, ground in enumerate(raw_points):
                fallback = stored_px_points[i] if i < len(stored_px_points) else None
                recomputed = recompute_point(ground, fallback)
                if recomputed is not None:
                    points_px.append(recomputed)
            if not points or not points_px:
                return None
            anchor = points[0]
            return StoredMark(
                kind=kind,
                color=color,
                at=None,
                points=points,
                radius_m=None,
                width_m=raw.get("width_m"),
                text=None,
                size_m=None,
                at_px=None,
                points_px=tuple(points_px),
                radius_px=None,
                width_px=recompute_size(
                    [anchor[0], anchor[1]],
                    raw.get("width_m"),
                    stored_px.get("width_px"),
                ),
                size_px=None,
                fill=raw.get("fill") if raw.get("fill") in ALLOWED_FILLS else None,
            )
        # KIND_TEXT
        at = _finite_point(raw.get("at"))
        at_px = recompute_point(raw.get("at"), stored_px.get("at"))
        text = raw.get("text")
        if not isinstance(text, str) or at is None or at_px is None:
            return None
        return StoredMark(
            kind=kind,
            color=color,
            at=at,
            points=None,
            radius_m=None,
            width_m=None,
            text=text,
            size_m=raw.get("size_m"),
            at_px=at_px,
            points_px=None,
            radius_px=None,
            width_px=None,
            size_px=recompute_size(
                raw.get("at"), raw.get("size_m"), stored_px.get("size_px")
            ),
        )
