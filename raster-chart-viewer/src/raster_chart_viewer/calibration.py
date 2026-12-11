"""Paper-sheet calibration store (plan `plans/hq-chart-layers/plan.md`,
"Stage 2, revised (U10/U11)", Stage 2.2).

Video game add-on context: this stores the sheet map of DCS World's
in-game RasterCharts picture; nothing here touches real hardware.

One `CalibrationStore` per (terrain, tier), lock-guarded, two files under
the server's `--state-dir` (gitignored, never committed, U12), each with
one writer and each replaced atomically (`os.replace`, `SheetStore`'s
pattern):

- `calibration-<terrain>-<tier>.clicks.json` -- the user's clicks, written
  by the page through the server (the click routes are Stage 2.3; until
  then the file is only read);
- `calibration-<terrain>-<tier>.results.json` -- the sheet map, written by
  the offline tool (`tools/fit_chart.py calibrate`) through
  `PUT .../results`.

The store holds no image work and no projection maths (plan, "Where code
runs"): it validates, stores and serves. Every number in a results
document goes through `math.isfinite` and a bound at parse
(`parse_results`); the document is re-serialised from what was parsed,
never stored raw.

**Chart fingerprint.** A digest of the tier's zip entries (name, CRC,
size), cheap because it reads only the zips' directories. Results carry
the fingerprint they were measured on; after a DCS update changes the
chart, `PUT` refuses them (409 `stale`) and `GET` withholds stored ones
with `chart_changed: true`.

**Revisions.** `clicks_revision` rises on every click change (Stage 2.3),
`results_revision` on every accepted `PUT`. `revision` is their sum, so it
rises whenever either does; `GET ?since=<revision>` answers with the
numbers only when nothing changed, the same shape as `SheetStore`'s list.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import zipfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from raster_chart_viewer.discovery import TileLocation
from raster_chart_viewer.tilename import TileKey

#: The results document's schema version; `parse_results` refuses others.
RESULTS_SCHEMA = 1

#: --- Bounds on a results document (first cuts; Syria 32m measured about
#: 330 edges, 25 sheets, 150 crossings). Plain constants: the tuning
#: loader exists only in body-layer (root `CLAUDE.md`).
SEGMENTS_MAX = 4000
TRACE_POINTS_MAX = 500
SHEETS_MAX = 400
SHEET_CELLS_MAX = 400
OUTLINE_LOOPS_MAX = 8
OUTLINE_POINTS_MAX = 5000
CROSSINGS_MAX = 4000
REQUESTED_CLICKS_MAX = 200
#: Every px pair in the document, counted together.
POINTS_TOTAL_MAX = 150_000
TEXT_MAX = 100
LABEL_MAX = 60
RESIDUAL_M_MAX = 1_000_000.0
JOG_PX_MAX = 10_000.0
TINT_STEP_MAX = 1000.0

#: Request body cap for `PUT .../results`. Larger than the HQ-sheet routes'
#: `sheets.BODY_MAX_BYTES` (256 KiB): Syria 32m's first real document
#: (2026-12-11, 224 edges, 2 sheets) was 119,222 bytes, and every sheet
#: outline repeats its border's traces, so a map of ~20 sheets could pass
#: 256 KiB.
RESULTS_BODY_MAX_BYTES = 2 * 1024 * 1024

EDGE_STATES = ("seam", "not_seam", "unsure", "no_data")
OVERRIDES = ("seam", "not_seam")
VERDICTS = ("good", "needs_click", "bad", "no_data")
REQUEST_KINDS = ("seed", "anchor", "check")

_EDGE_KEY_RE = re.compile(r"^[mp]-?\d{1,3}:-?\d{1,3}$")
_SHEET_ID_RE = re.compile(r"^P\d{2,3}$")
_FINGERPRINT_RE = re.compile(r"^[0-9a-f]{64}$")


class CalibrationError(Exception):
    """Carries the HTTP status and JSON error body `server.py` sends, as
    `sheets.SheetError` does."""

    def __init__(self, status: int, error: str, **extra: Any) -> None:
        super().__init__(error)
        self.status = status
        self.error = error
        self.extra = extra

    def body(self) -> dict[str, Any]:
        return {"error": self.error, **self.extra}


def chart_fingerprint(tiles: Mapping[TileKey, TileLocation]) -> str:
    """SHA-256 over the sorted `(entry name, CRC, size)` of every entry in
    `tiles`, read from the zips' central directories (no inflating). The
    zips are only ever opened for reading."""
    by_zip: dict[Path, set[str]] = {}
    for loc in tiles.values():
        by_zip.setdefault(loc.zip_path, set()).add(loc.entry_name)
    rows: list[str] = []
    for zip_path, names in by_zip.items():
        with zipfile.ZipFile(zip_path) as zf:
            for info in zf.infolist():
                if info.filename in names:
                    rows.append(f"{info.filename}\t{info.CRC:08x}\t{info.file_size}")
    digest = hashlib.sha256()
    for row in sorted(rows):
        digest.update(row.encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


# --------------------------------------------------------------------------
# Results validation.
# --------------------------------------------------------------------------


def _bad(path: str, reason: str) -> CalibrationError:
    return CalibrationError(400, "invalid_results", path=path, reason=reason)


def _finite(value: Any, path: str, lo: float, hi: float) -> float:
    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not math.isfinite(float(value))
    ):
        raise _bad(path, "not a finite number")
    if not lo <= float(value) <= hi:
        raise _bad(path, f"outside [{lo}, {hi}]")
    return float(value)


def _whole(value: Any, path: str, lo: int, hi: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise _bad(path, "not an integer")
    if not lo <= value <= hi:
        raise _bad(path, f"outside [{lo}, {hi}]")
    return value


def _text(value: Any, path: str, limit: int) -> str:
    if not isinstance(value, str) or len(value) > limit:
        raise _bad(path, f"not a string of at most {limit} characters")
    if any(ord(ch) < 32 for ch in value):
        raise _bad(path, "control character")
    return value


def _choice(value: Any, path: str, allowed: tuple[str, ...], nullable: bool) -> Any:
    if value is None and nullable:
        return None
    if value not in allowed:
        raise _bad(path, f"not one of {allowed}")
    return value


def _flag(value: Any, path: str, nullable: bool) -> bool | None:
    if value is None and nullable:
        return None
    if not isinstance(value, bool):
        raise _bad(path, "not a boolean")
    return value


def _list(value: Any, path: str, lo: int, hi: int) -> list[Any]:
    if not isinstance(value, list):
        raise _bad(path, "not a list")
    if not lo <= len(value) <= hi:
        raise _bad(path, f"length outside [{lo}, {hi}]")
    return value


def _obj(value: Any, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise _bad(path, "not an object")
    return value


class _PxCounter:
    def __init__(self, size: tuple[int, int]) -> None:
        self.size = size
        self.count = 0

    def px(self, value: Any, path: str) -> list[float]:
        pair = _list(value, path, 2, 2)
        self.count += 1
        if self.count > POINTS_TOTAL_MAX:
            raise _bad(path, f"more than {POINTS_TOTAL_MAX} points in the document")
        return [
            _finite(pair[0], path + "[0]", 0.0, float(self.size[0])),
            _finite(pair[1], path + "[1]", 0.0, float(self.size[1])),
        ]


def parse_results(raw: Any, size: tuple[int, int]) -> dict[str, Any]:
    """Validate a results document against the mosaic's px `size` and
    return it re-built from the parsed values. `CalibrationError` 400
    `invalid_results` (with the failing `path` and `reason`) otherwise."""
    doc = _obj(raw, "$")
    if doc.get("schema") != RESULTS_SCHEMA:
        raise _bad("$.schema", f"must be {RESULTS_SCHEMA}")
    fingerprint = doc.get("chart_fingerprint")
    if not isinstance(fingerprint, str) or not _FINGERPRINT_RE.match(fingerprint):
        raise _bad("$.chart_fingerprint", "not a 64-digit hex digest")
    pts = _PxCounter(size)
    segments: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, raw_seg in enumerate(
        _list(doc.get("segments"), "$.segments", 0, SEGMENTS_MAX)
    ):
        p = f"$.segments[{i}]"
        seg = _obj(raw_seg, p)
        key = seg.get("id")
        if not isinstance(key, str) or not _EDGE_KEY_RE.match(key):
            raise _bad(p + ".id", "not an edge key like 'm37:35'")
        if key in seen:
            raise _bad(p + ".id", "duplicate")
        seen.add(key)
        signs = _obj(seg.get("signs"), p + ".signs")
        jogs = _list(seg.get("jogs_px"), p + ".jogs_px", 2, 2)
        tint = seg.get("tint_step")
        segments.append(
            {
                "id": key,
                "auto": _choice(seg.get("auto"), p + ".auto", EDGE_STATES, False),
                "override": _choice(
                    seg.get("override"), p + ".override", OVERRIDES, True
                ),
                "state": _choice(seg.get("state"), p + ".state", EDGE_STATES, False),
                "measured": _flag(seg.get("measured"), p + ".measured", False),
                "trace": [
                    pts.px(v, f"{p}.trace[{j}]")
                    for j, v in enumerate(
                        _list(seg.get("trace"), p + ".trace", 2, TRACE_POINTS_MAX)
                    )
                ],
                "signs": {
                    name: _flag(signs.get(name), f"{p}.signs.{name}", True)
                    for name in ("jog", "tint", "doubled")
                },
                "jogs_px": [
                    None
                    if v is None
                    else _finite(v, f"{p}.jogs_px[{j}]", -JOG_PX_MAX, JOG_PX_MAX)
                    for j, v in enumerate(jogs)
                ],
                "tint_step": None
                if tint is None
                else _finite(tint, p + ".tint_step", 0.0, TINT_STEP_MAX),
            }
        )
    sheets: list[dict[str, Any]] = []
    sheet_ids: set[str] = set()
    for i, raw_sheet in enumerate(_list(doc.get("sheets"), "$.sheets", 0, SHEETS_MAX)):
        p = f"$.sheets[{i}]"
        sheet = _obj(raw_sheet, p)
        sid = sheet.get("id")
        if not isinstance(sid, str) or not _SHEET_ID_RE.match(sid) or sid in sheet_ids:
            raise _bad(p + ".id", "not a unique paper-sheet id like 'P07'")
        sheet_ids.add(sid)
        cells = []
        for j, raw_cell in enumerate(
            _list(sheet.get("cells"), p + ".cells", 1, SHEET_CELLS_MAX)
        ):
            cell = _list(raw_cell, f"{p}.cells[{j}]", 2, 2)
            cells.append(
                [
                    _whole(cell[0], f"{p}.cells[{j}][0]", -90, 89),
                    _whole(cell[1], f"{p}.cells[{j}][1]", -180, 179),
                ]
            )
        outline = []
        for j, raw_loop in enumerate(
            _list(sheet.get("outline"), p + ".outline", 1, OUTLINE_LOOPS_MAX)
        ):
            loop = _list(raw_loop, f"{p}.outline[{j}]", 3, OUTLINE_POINTS_MAX)
            outline.append(
                [pts.px(v, f"{p}.outline[{j}][{k}]") for k, v in enumerate(loop)]
            )
        residual = sheet.get("residual_m")
        sheets.append(
            {
                "id": sid,
                "cells": cells,
                "outline": outline,
                "label_px": pts.px(sheet.get("label_px"), p + ".label_px"),
                "rectangular": _flag(
                    sheet.get("rectangular"), p + ".rectangular", False
                ),
                "unsure": _flag(sheet.get("unsure"), p + ".unsure", False),
                "verdict": _choice(
                    sheet.get("verdict"), p + ".verdict", VERDICTS, True
                ),
                "residual_m": None
                if residual is None
                else _finite(residual, p + ".residual_m", 0.0, RESIDUAL_M_MAX),
            }
        )
    crossings = []
    for i, raw_x in enumerate(
        _list(doc.get("crossings"), "$.crossings", 0, CROSSINGS_MAX)
    ):
        p = f"$.crossings[{i}]"
        x = _obj(raw_x, p)
        crossings.append(
            {
                "lat": _whole(x.get("lat"), p + ".lat", -90, 90),
                "lon": _whole(x.get("lon"), p + ".lon", -180, 180),
                "px": pts.px(x.get("px"), p + ".px"),
            }
        )
    requests = []
    for i, raw_r in enumerate(
        _list(
            doc.get("requested_clicks"), "$.requested_clicks", 0, REQUESTED_CLICKS_MAX
        )
    ):
        p = f"$.requested_clicks[{i}]"
        r = _obj(raw_r, p)
        sheet_ref = r.get("sheet")
        if sheet_ref not in sheet_ids:
            raise _bad(p + ".sheet", "names no sheet in this document")
        requests.append(
            {
                "kind": _choice(r.get("kind"), p + ".kind", REQUEST_KINDS, False),
                "lat": _whole(r.get("lat"), p + ".lat", -90, 90),
                "lon": _whole(r.get("lon"), p + ".lon", -180, 180),
                "px": pts.px(r.get("px"), p + ".px"),
                "sheet": sheet_ref,
                "label": _text(r.get("label"), p + ".label", LABEL_MAX),
            }
        )
    return {
        "schema": RESULTS_SCHEMA,
        "chart_fingerprint": fingerprint,
        "based_on_clicks_revision": _whole(
            doc.get("based_on_clicks_revision"),
            "$.based_on_clicks_revision",
            0,
            2**31 - 1,
        ),
        "generated_at": _text(doc.get("generated_at"), "$.generated_at", TEXT_MAX),
        "source": _text(doc.get("source"), "$.source", TEXT_MAX),
        "segments": segments,
        "sheets": sheets,
        "crossings": crossings,
        "requested_clicks": requests,
    }


# --------------------------------------------------------------------------
# The store.
# --------------------------------------------------------------------------


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload), encoding="utf-8")
    os.replace(tmp, path)


def _revision_of(raw: Any) -> int:
    value = raw.get("revision") if isinstance(raw, dict) else None
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return 0


class CalibrationStore:
    """One (terrain, tier)'s clicks and results. Every public method holds
    the lock for its whole duration, persistence included.

    `fingerprint` computes the chart's current fingerprint; it is called
    once, on first need, so a server start never reads every zip."""

    def __init__(
        self,
        terrain: str,
        tier: str,
        size: tuple[int, int],
        fingerprint: Callable[[], str],
        state_dir: Path,
    ) -> None:
        self._terrain = terrain
        self._tier = tier
        self._size = size
        self._fingerprint_fn = fingerprint
        self._fingerprint: str | None = None
        stem = f"calibration-{terrain}-{tier}"
        self._clicks_path = state_dir / f"{stem}.clicks.json"
        self._results_path = state_dir / f"{stem}.results.json"
        self._lock = threading.Lock()
        self._clicks_revision = 0
        self._clicks: list[dict[str, Any]] = []
        self._results_revision = 0
        self._results: dict[str, Any] | None = None
        self._load()

    def _load(self) -> None:
        clicks_raw = _read_json(self._clicks_path)
        self._clicks_revision = _revision_of(clicks_raw)
        clicks = clicks_raw.get("clicks") if isinstance(clicks_raw, dict) else None
        if isinstance(clicks, list):
            self._clicks = [c for c in clicks if isinstance(c, dict)]
        results_raw = _read_json(self._results_path)
        self._results_revision = _revision_of(results_raw)
        stored = results_raw.get("results") if isinstance(results_raw, dict) else None
        if stored is not None:
            try:
                self._results = parse_results(stored, self._size)
            except CalibrationError:
                # A hand-edited or older file: served as no results, never
                # trusted, and overwritten by the next accepted PUT.
                self._results = None

    def _current_fingerprint(self) -> str:
        if self._fingerprint is None:
            try:
                self._fingerprint = self._fingerprint_fn()
            except (OSError, zipfile.BadZipFile) as exc:
                raise CalibrationError(
                    503, "chart_unreadable", reason=str(exc)
                ) from exc
        return self._fingerprint

    @property
    def revision(self) -> int:
        with self._lock:
            return self._clicks_revision + self._results_revision

    def get(self, since: int | None) -> dict[str, Any]:
        """`{revision, clicks_revision, results_revision,
        chart_fingerprint}`, plus `clicks`, `results` and `chart_changed`
        unless `since` equals the current `revision`. Results measured on
        another chart are withheld (`results: null`, `chart_changed:
        true`); clicks are always served."""
        with self._lock:
            fingerprint = self._current_fingerprint()
            revision = self._clicks_revision + self._results_revision
            body: dict[str, Any] = {
                "terrain": self._terrain,
                "tier": self._tier,
                "revision": revision,
                "clicks_revision": self._clicks_revision,
                "results_revision": self._results_revision,
                "chart_fingerprint": fingerprint,
            }
            if since is not None and since == revision:
                return body
            changed = (
                self._results is not None
                and self._results["chart_fingerprint"] != fingerprint
            )
            body["clicks"] = list(self._clicks)
            body["results"] = None if changed else self._results
            body["chart_changed"] = changed
            return body

    def put_results(self, raw: Any) -> dict[str, Any]:
        """Validate and store a results document from the tool. 409
        `stale` when it was measured on another chart, or is based on a
        click revision the store has not reached."""
        doc = parse_results(raw, self._size)
        with self._lock:
            fingerprint = self._current_fingerprint()
            if doc["chart_fingerprint"] != fingerprint:
                raise CalibrationError(409, "stale", reason="chart_changed")
            if doc["based_on_clicks_revision"] > self._clicks_revision:
                raise CalibrationError(
                    409,
                    "stale",
                    reason="clicks_revision",
                    clicks_revision=self._clicks_revision,
                )
            new_revision = self._results_revision + 1
            _write_json_atomic(
                self._results_path, {"revision": new_revision, "results": doc}
            )
            self._results_revision = new_revision
            self._results = doc
            return {
                "results_revision": new_revision,
                "revision": self._clicks_revision + new_revision,
            }
