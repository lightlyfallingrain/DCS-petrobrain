"""Mission chart layers and drawings: the shared, on-disk source of
truth one mission's devices poll and edit (plan Stage 2, [[RC-5]]).

Video game add-on context: this holds nothing but freehand marker ink
and a layer list the player drew on a browser chart over DCS World's
own RasterCharts -- nothing here touches real hardware.

One `MissionLayerStore` per mission short key (the first 12 hex
characters of the Mission Interpreter's own 64-char mission key,
`plans/kneeboard-sync/explore-notes.md` "Settled, Short key"),
lock-guarded and persisted at `<state-dir>/mission-layers-<key>.json`
(atomic `os.replace`, so a crash mid-write never leaves a half-written
file for the next load to trust) -- the same discipline
`raster_chart_viewer.sheets.SheetStore` already uses for its own
per-mission sheets.

The materialized document is `{"revision": n, "layers": [...]}`, the
same shape the browser's own store already holds
(`static/drawing.js`'s `createStore`), minus the two fields the plan's
own "Decisions" keep per-device, unsynced, and so never put on the
wire at all: `activeLayerId` (a UI cursor, "where does *this* device's
next stroke go") and `hqSeen` (which HQ sheets this *tab* has already
merged -- a different mechanism, `sheets.py`/`hq-sheets.js`, untouched
by this module).

**Writes are operations, reads are a whole-document snapshot** (plan
"Decisions"): freehand drawing is continuous and many-pointed, so
resending the entire document on every stroke would be wasteful and
would risk clobbering a layer rename/visibility change another device
made moments earlier; reading back the whole document is simplest and
costs nothing extra, so a client that was offline a while just
resyncs completely, no oplog replay needed. `apply_ops` mirrors
`sheets.SheetStore.add_marks`'s own "a failure on item N stores none
of the batch" contract -- one bad op in a POST stores nothing from
that batch, 422 with `op_index`/`reason`.

**Lazy creation, not eager** (plan Stage 2): a `GET .../layers` for a
key this process has never written for answers the fresh, empty
single-layer document without ever touching disk; only a *successful*
`apply_ops` call creates the on-disk file (`server.py`'s own handlers
own this lazy-registration decision, not this module -- see that
module's comment on `_handle_post_mission_ops`).

**Layer/stroke ids are client-minted, not server-assigned** (plan
"Decisions": keeps the existing human-readable `"L<n>"`/`"S<n>"`
convention and avoids a two-phase optimistic-apply-then-remap dance on
the client) -- this module never mints one itself except when it must
replace a deleted *last* layer with a fresh one (mirroring
`static/drawing.js`'s own `deleteLayer`: a store always has at least
one layer).
"""

from __future__ import annotations

import json
import math
import os
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

#: The short mission key: the first 12 hex characters of
#: `mission-interpreter`'s own 64-char mission key
#: (`mission-interpreter/src/service/store.py`'s `_KEY_PATTERN`). Every
#: public entry point that turns a key into a filesystem path checks
#: this first -- the same discipline that module's own
#: `is_valid_key`/`_key_dir` apply, mirrored here rather than imported
#: (module independence: this subproject imports nothing from
#: mission-interpreter, root `CLAUDE.md` "Subprojects").
_KEY_PATTERN = re.compile(r"^[0-9a-f]{12}$")


def is_valid_mission_key(key: str) -> bool:
    """Whether `key` is a well-formed mission short key (12 lowercase
    hex characters) -- checked by every route handler in `server.py`
    before `key` ever names a file."""
    return bool(_KEY_PATTERN.match(key))


#: --- Bounds (plan "Implementation Plan" Stage 2, first cuts) -----------
#: Same "generous, not measured" reasoning as `sheets.py`'s own bounds
#: comment -- no real-usage data exists yet for how many strokes/points
#: a planning session produces; cheap to retune later, and not stored
#: in the file format, so a later change needs no migration. Plain
#: module constants with a `#:` comment, not the tuning mechanism
#: (`body-layer/src/tuning.py`'s loader does not exist outside
#: body-layer, root `CLAUDE.md` "Behaviour-affecting constants").

#: A single `POST .../ops` body may carry at most this many operations.
MAX_OPS_PER_BATCH = 200

#: A mission's document may hold at most this many layers.
MAX_LAYERS_PER_MISSION = 50

#: One layer may hold at most this many strokes.
MAX_STROKES_PER_LAYER = 2000

#: One stroke may hold at most this many points.
MAX_POINTS_PER_STROKE = 5000

#: `POST .../ops` request body size cap, checked by `server.py` before
#: any JSON parse.
OPS_BODY_MAX_BYTES = 512 * 1024

#: Layer name length/trim -- mirrors `static/drawing.js`'s own
#: `LAYER_NAME_MAX` exactly (a layer created on one device is shown
#: with the same name on every other).
LAYER_NAME_MAX = 40

#: A generous backstop on an eraser stroke's `widthPx`, not
#: `static/drawing.js`'s own live, client-configurable eraser width
#: (`tools-config.json`'s `eraser.width_km`, which can change over the
#: life of this server process) -- this only keeps a non-finite or
#: absurd value off the wire and out of the stored document (sane
#: values), not a semantic limit on how wide an eraser may be configured.
STROKE_WIDTH_PX_MAX = 10_000.0

#: Mirrors `static/drawing.js`'s own `ALLOWED_COLORS`/`ERASER`.
ALLOWED_COLORS = ("red", "blue", "black")
ERASER = "eraser"
_STROKE_COLORS = ALLOWED_COLORS + (ERASER,)

#: The id/name a fresh or emptied-out document's one layer gets --
#: mirrors `static/drawing.js`'s own `FIRST_LAYER_ID`/`createStore`.
FIRST_LAYER_ID = "L1"
FIRST_LAYER_NAME = "Layer 1"


class OpsError(Exception):
    """Carries the HTTP status and JSON error body `server.py` should
    send -- same pattern as `sheets.SheetError`: every validation/
    bounds rule lives in this module, pure and independently testable,
    with `server.py` doing only the HTTP <-> dict translation."""

    def __init__(self, status: int, error: str, **extra: Any) -> None:
        super().__init__(error)
        self.status = status
        self.error = error
        self.extra = extra

    def body(self) -> dict[str, Any]:
        return {"error": self.error, **self.extra}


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


def _finite_float(value: Any) -> float | None:
    """`float(value)` when `value` is a finite number, else `None` --
    narrows an `Any | None` from a dict lookup to a real `float` in one
    step, so a caller never has to call `_is_finite_number` and then
    `float()` on the same still-`Any`-typed value."""
    return float(value) if _is_finite_number(value) else None


@dataclass
class Stroke:
    """One stroke, server-side -- the same shape `static/drawing.js`'s
    own stroke object carries (`id`/`color`/`points`, plus `width_px`
    for an eraser stroke only)."""

    id: str
    color: str
    points: list[tuple[float, float]]
    width_px: float | None = None

    def to_wire(self) -> dict[str, Any]:
        body: dict[str, Any] = {
            "id": self.id,
            "color": self.color,
            "points": [list(p) for p in self.points],
        }
        if self.width_px is not None:
            body["widthPx"] = self.width_px
        return body


@dataclass
class Layer:
    """One layer, server-side -- mirrors `static/drawing.js`'s own
    layer object (`id`/`name`/`visible`/`strokes`). No `hq` field: an
    HQ-sheet layer is a client-local merge (`hq-sheets.js`'s own
    `mergeSheets`), never written back through this module's ops."""

    id: str
    name: str
    visible: bool = True
    strokes: list[Stroke] = field(default_factory=list)
    #: This layer's own `json.dumps(to_wire())`, computed once and
    #: reused by `wire_json()` below (`[[RC-B14]]`) -- not part of the
    #: wire shape or this dataclass's own equality (`init=False`,
    #: `compare=False`), so a `Layer(...)` constructor call anywhere
    #: in this module (including `_copy_layer`) always starts
    #: uncached.
    _wire_json: str | None = field(default=None, init=False, repr=False, compare=False)

    def to_wire(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "visible": self.visible,
            "strokes": [s.to_wire() for s in self.strokes],
        }

    def wire_json(self) -> str:
        """`json.dumps(self.to_wire())`, cached on this object and
        reused across every call until this `Layer` is replaced by a
        fresh copy -- which happens exactly when its own content
        changes (`apply_ops`'s copy-on-write, via `_copy_layer`, never
        carries over a source layer's cache). Lets `_document_json`
        rebuild the whole document's JSON text in O(changed layers),
        not O(document), on every write and poll (`[[RC-B14]]`)."""
        cached = self._wire_json
        if cached is None:
            cached = json.dumps(self.to_wire())
            self._wire_json = cached
        return cached


def _copy_layer(layer: Layer) -> Layer:
    """A deep-enough copy for a batch's try-then-commit: a failed batch
    must never leave a partial mutation on one of `self._layers`'s own
    live `Layer` objects. `apply_ops` now calls this only for the
    layer(s) a batch's own ops actually name, not for every layer in
    the document (`[[RC-B14]]`'s required fix) -- the result is always
    a fresh, uncached `Layer`, so a change to this layer's content
    never looks like a cache hit on the one it was copied from."""
    return Layer(
        id=layer.id,
        name=layer.name,
        visible=layer.visible,
        strokes=[
            Stroke(id=s.id, color=s.color, points=list(s.points), width_px=s.width_px)
            for s in layer.strokes
        ],
    )


def _copy_layer_if_targeted(
    working: list[Layer], raw_op: Any, copied_ids: set[str]
) -> None:
    """Copy-on-write for `apply_ops`: before a handler may mutate the
    layer `raw_op` names in place (rename, visibility, add/delete
    stroke -- or, harmlessly, a handler that only repositions the
    list, such as move/delete/add_layer), swap in a fresh copy of
    that one layer so a failed batch can never leave a partial
    mutation on a `Layer` object `self._layers` still shares. Copies
    at most once per distinct layer id per batch (`copied_ids`), so
    the cost is O(the batch's own distinct layers), never O(document)
    -- `[[RC-B14]]`. A `raw_op` that is not a dict, or names no
    existing layer (a fresh `add_layer`'s own id, or garbage an
    `_apply_one_op` will reject anyway), is left alone; validation
    stays `_apply_one_op`'s job."""
    layer_id = raw_op.get("layerId") if isinstance(raw_op, dict) else None
    if not isinstance(layer_id, str) or layer_id in copied_ids:
        return
    index = _layer_index(working, layer_id)
    if index is None:
        return
    working[index] = _copy_layer(working[index])
    copied_ids.add(layer_id)


def _document_json(revision: int, layers: list[Layer]) -> str:
    """Byte-identical to
    `json.dumps({"revision": revision, "layers": [l.to_wire() for l in layers]})`
    (`test_document_json_matches_json_dumps`), built by joining each
    layer's own cached `wire_json()` instead of re-serializing every
    point on every call. An unchanged layer's JSON text is reused
    across every write and poll until it is next copied by
    `apply_ops`'s copy-on-write, so both `_persist` and the GET poll's
    full-document response (`snapshot_since_json`) cost O(changed
    layers) plus this cheap string join, not O(document) (`[[RC-B14]]`)."""
    layers_json = ", ".join(layer.wire_json() for layer in layers)
    return f'{{"revision": {revision}, "layers": [{layers_json}]}}'


def fresh_layers_document() -> dict[str, Any]:
    """The document an unseen mission key starts with (plan Stage 2:
    "one empty 'Layer 1', revision 0") -- never persisted by a GET,
    only a successful `apply_ops` batch creates the on-disk file."""
    return {
        "revision": 0,
        "layers": [Layer(id=FIRST_LAYER_ID, name=FIRST_LAYER_NAME).to_wire()],
    }


def _validate_layer_name(raw: Any) -> str:
    if not isinstance(raw, str):
        raise OpsError(422, "invalid_op", reason="name must be a string")
    clean = " ".join(raw.split()).strip()[:LAYER_NAME_MAX]
    if not clean:
        raise OpsError(422, "invalid_op", reason="name must not be empty")
    return clean


def _validate_layer_id(raw: Any) -> str:
    if not isinstance(raw, str) or raw == "":
        raise OpsError(422, "invalid_op", reason="layerId must be a non-empty string")
    return raw


def _validate_stroke_id(raw: Any) -> str:
    if not isinstance(raw, str) or raw == "":
        raise OpsError(422, "invalid_op", reason="strokeId must be a non-empty string")
    return raw


def _layer_index(layers: list[Layer], layer_id: str) -> int | None:
    for i, layer in enumerate(layers):
        if layer.id == layer_id:
            return i
    return None


def _find_layer(layers: list[Layer], layer_id: str) -> Layer:
    index = _layer_index(layers, layer_id)
    if index is None:
        raise OpsError(422, "invalid_op", reason=f"unknown layer: {layer_id}")
    return layers[index]


def _next_layer_id(layers: list[Layer]) -> str:
    """Mirrors `static/drawing.js`'s own `nextLayerId`: the next unused
    `"L<n>"`, never reused within this document."""
    max_n = 0
    for layer in layers:
        m = re.match(r"^L(\d+)$", layer.id)
        if m:
            max_n = max(max_n, int(m.group(1)))
    return f"L{max_n + 1}"


def _apply_add_layer(layers: list[Layer], op: dict[str, Any]) -> None:
    layer_id = _validate_layer_id(op.get("layerId"))
    name = _validate_layer_name(op.get("name"))
    if _layer_index(layers, layer_id) is not None:
        raise OpsError(422, "invalid_op", reason=f"layer id already exists: {layer_id}")
    if len(layers) >= MAX_LAYERS_PER_MISSION:
        raise OpsError(
            422,
            "invalid_op",
            reason=f"at most {MAX_LAYERS_PER_MISSION} layers per mission",
        )
    layers.append(Layer(id=layer_id, name=name))


def _apply_delete_layer(layers: list[Layer], op: dict[str, Any]) -> None:
    layer_id = _validate_layer_id(op.get("layerId"))
    index = _layer_index(layers, layer_id)
    if index is None:
        raise OpsError(422, "invalid_op", reason=f"unknown layer: {layer_id}")
    layers.pop(index)
    if not layers:
        # Mirrors drawing.js's own deleteLayer: a document always has
        # at least one layer, so deleting the only one leaves a fresh
        # empty one in its place.
        layers.append(Layer(id=_next_layer_id(layers), name=FIRST_LAYER_NAME))


def _apply_rename_layer(layers: list[Layer], op: dict[str, Any]) -> None:
    layer_id = _validate_layer_id(op.get("layerId"))
    name = _validate_layer_name(op.get("name"))
    _find_layer(layers, layer_id).name = name


def _apply_move_layer(layers: list[Layer], op: dict[str, Any]) -> None:
    layer_id = _validate_layer_id(op.get("layerId"))
    to_index_raw = _finite_float(op.get("toIndex"))
    if to_index_raw is None:
        raise OpsError(422, "invalid_op", reason="toIndex must be a finite number")
    index = _layer_index(layers, layer_id)
    if index is None:
        raise OpsError(422, "invalid_op", reason=f"unknown layer: {layer_id}")
    layer = layers.pop(index)
    to_index = max(0, min(len(layers), round(to_index_raw)))
    layers.insert(to_index, layer)


def _apply_set_layer_visible(layers: list[Layer], op: dict[str, Any]) -> None:
    layer_id = _validate_layer_id(op.get("layerId"))
    visible = op.get("visible")
    if not isinstance(visible, bool):
        raise OpsError(422, "invalid_op", reason="visible must be a boolean")
    _find_layer(layers, layer_id).visible = visible


def _validate_points(raw: Any) -> list[tuple[float, float]]:
    if not isinstance(raw, list) or not (1 <= len(raw) <= MAX_POINTS_PER_STROKE):
        raise OpsError(
            422,
            "invalid_op",
            reason=f"points must be a list of 1 to {MAX_POINTS_PER_STROKE} points",
        )
    points: list[tuple[float, float]] = []
    for raw_point in raw:
        point = _finite_point(raw_point)
        if point is None:
            raise OpsError(
                422, "invalid_op", reason="every point must be [x, y] of finite numbers"
            )
        points.append(point)
    return points


def _apply_add_stroke(layers: list[Layer], op: dict[str, Any]) -> None:
    layer_id = _validate_layer_id(op.get("layerId"))
    stroke_id = _validate_stroke_id(op.get("strokeId"))
    color = op.get("color")
    if color not in _STROKE_COLORS:
        raise OpsError(
            422, "invalid_op", reason=f"color must be one of {_STROKE_COLORS}"
        )
    width_px: float | None = None
    if color == ERASER:
        raw_width = _finite_float(op.get("widthPx"))
        if raw_width is None or not (0 < raw_width <= STROKE_WIDTH_PX_MAX):
            raise OpsError(
                422,
                "invalid_op",
                reason=(
                    f"widthPx must be a finite number from 0 to {STROKE_WIDTH_PX_MAX} "
                    "for an eraser stroke"
                ),
            )
        width_px = raw_width
    points = _validate_points(op.get("points"))
    layer = _find_layer(layers, layer_id)
    if any(s.id == stroke_id for s in layer.strokes):
        raise OpsError(
            422, "invalid_op", reason=f"stroke id already exists: {stroke_id}"
        )
    if len(layer.strokes) >= MAX_STROKES_PER_LAYER:
        raise OpsError(
            422,
            "invalid_op",
            reason=f"at most {MAX_STROKES_PER_LAYER} strokes per layer",
        )
    layer.strokes.append(
        Stroke(id=stroke_id, color=color, points=points, width_px=width_px)
    )


def _apply_delete_stroke(layers: list[Layer], op: dict[str, Any]) -> None:
    layer_id = _validate_layer_id(op.get("layerId"))
    stroke_id = _validate_stroke_id(op.get("strokeId"))
    layer = _find_layer(layers, layer_id)
    index = next((i for i, s in enumerate(layer.strokes) if s.id == stroke_id), None)
    if index is None:
        raise OpsError(422, "invalid_op", reason=f"unknown stroke: {stroke_id}")
    layer.strokes.pop(index)


#: Every op kind this document accepts, mirroring the subset of
#: `static/drawing.js`'s own pure-core mutations the plan's Stage 3
#: sends over the wire (add/delete layer, rename, move, visibility,
#: add/delete stroke) -- active-layer selection is deliberately not
#: one of these (plan "Decisions": per-device, unsynced).
_OP_HANDLERS = {
    "add_layer": _apply_add_layer,
    "delete_layer": _apply_delete_layer,
    "rename_layer": _apply_rename_layer,
    "move_layer": _apply_move_layer,
    "set_layer_visible": _apply_set_layer_visible,
    "add_stroke": _apply_add_stroke,
    "delete_stroke": _apply_delete_stroke,
}


def _apply_one_op(layers: list[Layer], raw_op: Any) -> None:
    if not isinstance(raw_op, dict):
        raise OpsError(422, "invalid_op", reason="op must be an object")
    kind = raw_op.get("op")
    if not isinstance(kind, str):
        raise OpsError(422, "invalid_op", reason="op must name a string 'op' field")
    handler = _OP_HANDLERS.get(kind)
    if handler is None:
        raise OpsError(422, "invalid_op", reason=f"unknown op: {kind!r}")
    handler(layers, raw_op)


class MissionLayerStore:
    """One mission's chart layers/drawings. Every public method takes
    the internal lock for its whole duration, including persistence --
    a read (`snapshot_since`) and a write (`apply_ops`) never
    interleave, and a crash mid-persist never leaves a torn file
    (atomic `os.replace`), the same guarantee `sheets.SheetStore`
    gives."""

    def __init__(self, key: str, state_path: Path) -> None:
        # Same posture as sheets.SheetStore's own `_key` (RC-5 review round 1, optional
        # refinement): not read back anywhere yet, kept for a future log/debug need rather than
        # discarded, since the caller (server.py) already has it to hand.
        self._key = key
        self._state_path = state_path
        self._lock = threading.Lock()
        self._revision = 0
        self._layers: list[Layer] = []
        self._load()

    @property
    def revision(self) -> int:
        with self._lock:
            return self._revision

    def snapshot_since(self, since: Any) -> dict[str, Any]:
        """`{"revision": n}` only when `since` already names the
        current revision; otherwise the whole current document, as a
        plain dict (correctness-testing/internal use; `server.py`'s
        own GET route takes `snapshot_since_json` below instead, to
        avoid a second `json.dumps` pass over a large document)."""
        with self._lock:
            if _is_finite_number(since) and int(since) == self._revision:
                return {"revision": self._revision}
            return {
                "revision": self._revision,
                "layers": [layer.to_wire() for layer in self._layers],
            }

    def snapshot_since_json(self, since: Any) -> str:
        """Same contract as `snapshot_since`, pre-serialized: the
        exact JSON text `server.py`'s GET route writes to the wire
        directly. Reuses each layer's own cached `wire_json()`
        (`_document_json`), so building this costs O(changed layers),
        not O(document) -- the GET-poll half of `[[RC-B14]]`'s
        measured cost, alongside `apply_ops`'s own write-side fix
        below."""
        with self._lock:
            if _is_finite_number(since) and int(since) == self._revision:
                return f'{{"revision": {self._revision}}}'
            return _document_json(self._revision, self._layers)

    def apply_ops(self, raw_ops: Any) -> int:
        """Applies every op in `raw_ops` atomically: one bad op (or one
        that would overflow a bound) stores none of the batch and
        raises `OpsError` carrying `op_index` (mirrors
        `sheets.SheetStore.add_marks`'s own "a failure on item N stores
        none" contract). Returns the new revision on success.

        Copies only the layer(s) the batch's own ops actually name
        (`_copy_layer_if_targeted`), not every layer in the document --
        `[[RC-B14]]`'s required fix: the previous whole-document deep
        copy made every single-op write cost O(document size), 340-400
        ms at ~380k points, reachable well inside this module's own
        declared per-layer bounds."""
        if not isinstance(raw_ops, list):
            raise OpsError(422, "invalid_op", op_index=0, reason="ops must be a list")
        if len(raw_ops) == 0:
            raise OpsError(
                422, "invalid_op", op_index=0, reason="ops must not be empty"
            )
        if len(raw_ops) > MAX_OPS_PER_BATCH:
            raise OpsError(
                422,
                "invalid_op",
                op_index=MAX_OPS_PER_BATCH,
                reason=f"at most {MAX_OPS_PER_BATCH} ops per batch",
            )
        with self._lock:
            working = list(self._layers)
            if not working:
                working = [Layer(id=FIRST_LAYER_ID, name=FIRST_LAYER_NAME)]
            copied_ids: set[str] = set()
            for index, raw_op in enumerate(raw_ops):
                try:
                    _copy_layer_if_targeted(working, raw_op, copied_ids)
                    _apply_one_op(working, raw_op)
                except OpsError as exc:
                    exc.extra["op_index"] = index
                    raise
            self._layers = working
            self._revision += 1
            self._persist()
            return self._revision

    # --- persistence -----------------------------------------------------

    def _persist(self) -> None:
        # `_document_json`, not a fresh `json.dumps` over every layer's
        # every point -- this is the write side of [[RC-B14]]'s fix:
        # an unchanged layer's JSON text is reused from its own cache,
        # so this call costs O(changed layers), not O(document). File
        # format/on-disk bytes are unchanged (`_document_json`'s own
        # docstring; `test_document_json_matches_json_dumps`).
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._state_path.with_suffix(self._state_path.suffix + ".tmp")
        tmp_path.write_text(
            _document_json(self._revision, self._layers), encoding="utf-8"
        )
        os.replace(tmp_path, self._state_path)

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
        layers: list[Layer] = []
        for raw_layer in raw.get("layers", []):
            layer = _layer_from_disk(raw_layer)
            if layer is not None:
                layers.append(layer)
        self._layers = layers


def _stroke_from_disk(raw: Any) -> Stroke | None:
    if (
        not isinstance(raw, dict)
        or not isinstance(raw.get("id"), str)
        or raw.get("id") == ""
        or raw.get("color") not in _STROKE_COLORS
    ):
        return None
    points = [
        p for p in (_finite_point(pt) for pt in raw.get("points", [])) if p is not None
    ]
    if not points:
        return None
    width_px: float | None = None
    if raw.get("color") == ERASER:
        width_px = _finite_float(raw.get("widthPx"))
        if width_px is None or not (0 < width_px <= STROKE_WIDTH_PX_MAX):
            return None
    return Stroke(id=raw["id"], color=raw["color"], points=points, width_px=width_px)


def _layer_from_disk(raw: Any) -> Layer | None:
    if (
        not isinstance(raw, dict)
        or not isinstance(raw.get("id"), str)
        or raw.get("id") == ""
    ):
        return None
    strokes = [
        s
        for s in (
            _stroke_from_disk(raw_stroke) for raw_stroke in raw.get("strokes", [])
        )
        if s is not None
    ]
    name = raw.get("name")
    return Layer(
        id=raw["id"],
        name=str(name)[:LAYER_NAME_MAX]
        if isinstance(name, str) and name
        else raw["id"],
        visible=raw.get("visible") is not False,
        strokes=strokes,
    )
