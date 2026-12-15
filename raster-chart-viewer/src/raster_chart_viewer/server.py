"""The LAN-facing HTTP server: tile requests, terrain/tier listing, and
the OpenSeadragon viewer page's static assets.

Read-only, and read-only of the DCS install in particular -- nothing
here ever writes into `Mods/terrains/`. Runs `http.server.
ThreadingHTTPServer` (stdlib only, no third-party web framework),
mirroring `aircraft-layer`'s LAN API shape (`api/server.py`): a thin
class owning `open`/`close`/`port`/`serve_forever`, a handler factory
closing over whatever state this server needs.

- `GET /terrains` -> `{"terrains": [name, ...]}`, sorted.
- `GET /terrains/<terrain>/tiers` -> `{"tiers": [label, ...]}` in the
  order `discovery.TerrainIndex.tier_labels` gives (scaled tiers
  ascending by metres-per-pixel, "unscaled" last); `404` for an unknown
  terrain.
- `GET /terrains/<terrain>/tiers/<tier>` -> `{"tiles_wide", "tiles_tall",
  "max_level", "tile_size_px"}` -- the grid metadata the viewer page
  needs to configure OpenSeadragon's custom `TileSource` for this
  (terrain, tier) (plan Stage 5, "custom TileSource"; not named in the
  plan's own endpoint list, which predates writing the client against
  it). `404` for an unknown terrain or tier.
- `GET /tile/<terrain>/<tier>/<level>/<x>/<y>.jpg` -> the composed JPEG
  for that OpenSeadragon view tile (`cache.compose_view_tile`); `404` for
  an unknown terrain/tier or a `level` outside `[0, grid.max_level]`.
  `x`/`y` outside the grid's own extent are not range-checked -- they
  compose to an all-blank tile (every covered cell's `MosaicGrid.key_at`
  returns `None`), the same path a sparse-sheet gap already takes, never
  an error.
- Anything else is served as a static file from `static_dir` (the
  OpenSeadragon viewer page and its vendored assets) -- `/` maps to
  `index.html`.

**HQ chart layers (plan Stage 3, [[RC-4]])** -- `sheets.SheetStore`, one
per terrain that has a 32m `ChartFit` loaded from `--fits-dir` at
construction. `/api/v1/...` routes (`do_POST`/`do_GET`/`do_DELETE`) are
documented on `sheets.py`'s own module docstring and the plan's "Server
API (Stage 3) -- contract" table; every one of them is JSON in, JSON
out, LAN-only, no auth (the same posture as aircraft-layer and
body-layer). A terrain with no fit for `32m` answers every HQ route with
409 `terrain_not_fitted` -- never a guess at where a mark belongs.

**Paper-sheet calibration (plan "Stage 2, revised (U10/U11)", Stage
2.2/2.3)** -- `calibration.CalibrationStore`, one per (terrain, tier),
documented on `calibration.py`'s own module docstring:

- `GET /api/v1/calibration/<terrain>/<tier>` -- the stored clicks and
  the tool's latest results, or just the revisions when `?since=` names
  the current one;
- `PUT .../results` -- the offline tool's sheet map (`do_PUT`, the only
  route on this page that is);
- `POST .../clicks` -- one tap (a seam toggle or a labelled crossing),
  201 with its new `id`;
- `DELETE .../clicks/<id>` -- undo.

**The runtime fit itself (Stage 2.5, U20)** -- `PUT /api/v1/fits/<terrain>/
<tier>`: the URL's `terrain`/`tier` are checked against the terrain's own
known tiers before anything else touches them (same pattern as
`_handle_tier_info`/`_calibration_store` -- 404 for either one unknown,
which also closes off a `tier` crafted to climb out of `--fits-dir`,
e.g. via a Windows backslash). Then `fit_chart.py build-fit`'s/
`navaid-gate`'s own document (`chartfit.parse_fit`'s shape) is
re-validated here rather than trusted from the caller (this module stays
independently defensive about a value that crossed its own HTTP
boundary, same convention as `sheets.py`'s `_anchor_control`):
malformed/non-finite -> 400 `invalid_fit`; a body naming a different
terrain/tier than the URL -> 400 `terrain_tier_mismatch`; a claimed
`accept_median_m`/`accept_max_m` that does not itself clear
`chartfit_solve.GATE_MEDIAN_THRESHOLD_M`/`GATE_MAX_THRESHOLD_M` -> 409
`gate_not_passed` (this is the one gate check the server itself can
re-run; it has no access to the taps behind a caller's claimed
point/sheet counts, so those stay the gate tool's own responsibility).
On success: atomic write to `--fits-dir`, 200. Per U17, a new fit takes
effect only at the **next server restart** -- this route never
hot-swaps a loaded `SheetStore`'s fit. 404 `fits_not_enabled` if the
server was started with no `--fits-dir`.

**Kneeboard sync (plan Stage 2, [[RC-5]])** -- `mission_layers.
MissionLayerStore`, one per mission short key (the first 12 hex
characters of mission-interpreter's own 64-char key), lazily created
on first `POST /api/v1/missions/<key>/ops` (its own module docstring
has the read/write split and the atomic-batch contract);
`GET .../missions/<key>/layers?since=<rev>` answers the fresh, empty
document for a key never written for, without touching disk. Needs
only `--state-dir` (no fit, unlike HQ sheets) -- 404
`mission_layers_not_enabled` on `POST .../ops` if the server was
started with none.

An optional `warmup.WarmupScheduler` is touched from the tier-info and
tile handlers -- the two requests that name a specific `(terrain, tier)`
(plan, "started the first time that terrain/tier is actually touched (its
first tile or tier-listing request)"); the plural `/terrains/<t>/tiers`
listing never names one tier, so it is not a touch point.
"""

from __future__ import annotations

import functools
import json
import logging
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import TracebackType
from typing import Any, Self
from urllib.parse import parse_qs, urlparse

from raster_chart_viewer.cache import TileCache, compose_view_tile
from raster_chart_viewer.calibration import (
    RESULTS_BODY_MAX_BYTES,
    CalibrationError,
    CalibrationStore,
    chart_fingerprint,
)
from raster_chart_viewer.chartfit import ChartFit, load_fits_dir, parse_fit
from raster_chart_viewer.chartfit_solve import (
    GATE_MAX_THRESHOLD_M,
    GATE_MEDIAN_THRESHOLD_M,
)
from raster_chart_viewer.discovery import TerrainIndex, tier_label
from raster_chart_viewer.mission_layers import (
    OPS_BODY_MAX_BYTES,
    MissionLayerStore,
    OpsError,
    fresh_layers_document,
    is_valid_mission_key,
)
from raster_chart_viewer.mosaic import TILE_SIZE_PX, MosaicGrid
from raster_chart_viewer.sheets import BODY_MAX_BYTES, SheetError, SheetStore
from raster_chart_viewer.warmup import WarmupScheduler

logger = logging.getLogger(__name__)

#: LAN-facing by design, same posture as `aircraft-layer/src/api/
#: server.py`'s own `DEFAULT_HOST`.
DEFAULT_HOST = "0.0.0.0"

#: 7800 was the first choice but collides with audio-adapter's Piper TTS
#: server (`audio-adapter/src/tts_engine.py` `DEFAULT_PIPER_URL`,
#: `audio-adapter/RUN.md`), which runs on the same Windows box -- missed
#: by the original `DEFAULT_PORT`-only grep because Piper's port is a
#: bare URL string, not a `DEFAULT_PORT` constant (reviewer fix,
#: 2026-11-16; `.claude/agent-memory/architect/
#: feedback_grep_default_port_before_assigning_one.md`). **7801**: one
#: past the aircraft-layer family (7790-7799, 7794 retired) *and* past
#: Piper, re-grepped for 7801-7809 repo-wide with no hits.
DEFAULT_PORT = 7801

_TERRAINS_PATH = "/terrains"
_TIERS_RE = re.compile(r"^/terrains/(?P<terrain>[^/]+)/tiers$")
_TIER_INFO_RE = re.compile(r"^/terrains/(?P<terrain>[^/]+)/tiers/(?P<tier>[^/]+)$")
_TILE_RE = re.compile(
    r"^/tile/(?P<terrain>[^/]+)/(?P<tier>[^/]+)/(?P<level>\d+)/"
    r"(?P<vx>\d+)/(?P<vy>\d+)\.jpg$"
)

#: HQ chart layers (plan Stage 3). HQ sheets exist only on the 32m tier
#: (plan "Settled by this plan": the page polls "while the tier is
#: 32m") -- there is no `<tier>` segment in any of these routes.
_HQ_TIER = "32m"
#: RC-5 Stage 4: keyed by mission short key, not terrain -- `terrain`
#: moves into the create request's own body (`_handle_create_sheet`).
_API_MISSION_SHEETS_RE = re.compile(r"^/api/v1/missions/(?P<key>[^/]+)/sheets$")
_API_SHEET_MARKS_RE = re.compile(r"^/api/v1/sheets/(?P<id>[^/]+)/marks$")
_API_SHEET_PUBLISH_RE = re.compile(r"^/api/v1/sheets/(?P<id>[^/]+)/publish$")
_API_SHEET_BIN_RE = re.compile(r"^/api/v1/sheets/(?P<id>[^/]+)/bin$")
_API_SHEET_RE = re.compile(r"^/api/v1/sheets/(?P<id>[^/]+)$")

#: Paper-sheet calibration (plan "Stage 2, revised (U10/U11)", Stage
#: 2.2/2.3): `calibration.CalibrationStore`, one per (terrain, tier).
_API_CALIBRATION_RE = re.compile(
    r"^/api/v1/calibration/(?P<terrain>[^/]+)/(?P<tier>[^/]+)$"
)
_API_CALIBRATION_RESULTS_RE = re.compile(
    r"^/api/v1/calibration/(?P<terrain>[^/]+)/(?P<tier>[^/]+)/results$"
)
_API_CALIBRATION_CLICKS_RE = re.compile(
    r"^/api/v1/calibration/(?P<terrain>[^/]+)/(?P<tier>[^/]+)/clicks$"
)
_API_CALIBRATION_CLICK_RE = re.compile(
    r"^/api/v1/calibration/(?P<terrain>[^/]+)/(?P<tier>[^/]+)/clicks/(?P<id>[^/]+)$"
)

#: The runtime fit itself (Stage 2.5, U20): `PUT .../fits/<terrain>/<tier>`.
_API_FITS_RE = re.compile(r"^/api/v1/fits/(?P<terrain>[^/]+)/(?P<tier>[^/]+)$")

#: Kneeboard sync (plan Stage 2, [[RC-5]]): one mission's chart layers
#: and drawings, shared across devices -- `mission_layers.py`'s own
#: module docstring has the read/write split (whole-document GET,
#: operation POST) and the lazy-creation contract these two routes
#: implement.
_API_MISSION_LAYERS_RE = re.compile(r"^/api/v1/missions/(?P<key>[^/]+)/layers$")
_API_MISSION_OPS_RE = re.compile(r"^/api/v1/missions/(?P<key>[^/]+)/ops$")

#: A fit document's own body cap -- same order of magnitude reasoning as
#: `calibration.RESULTS_BODY_MAX_BYTES`: Syria 32m's per-cell `PolyPiece`
#: pieces (one per 1x1 cell, each a handful of small coefficient lists)
#: stay well under 1 MiB even at a few hundred cells, so this leaves
#: the same headroom that constant does.
FIT_BODY_MAX_BYTES = 2 * 1024 * 1024

#: Ceiling up to which an over-`BODY_MAX_BYTES` request body is still
#: drained (read and discarded) before answering 400 -- see
#: `_read_json_body`'s own comment. Not itself a behaviour-affecting
#: bound (it never accepts a body this large, only decides whether to
#: politely drain one that is merely over the real cap), so it stays a
#: plain constant rather than going through the tuning mechanism.
_BODY_DRAIN_MAX_BYTES = 10 * 1024 * 1024

_STATIC_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript",
    ".css": "text/css",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".txt": "text/plain; charset=utf-8",
    ".map": "application/json",
    ".json": "application/json",
}


def _guess_static_content_type(path: Path) -> str:
    return _STATIC_CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")


def _build_grids(
    terrains: dict[str, TerrainIndex],
) -> dict[tuple[str, str], MosaicGrid]:
    """One `MosaicGrid` per (terrain, tier) -- built once at server
    construction from the already-discovered `TileKey`s, never per
    request. Cheap: pure coordinate math, no zip/Pillow involved."""
    grids: dict[tuple[str, str], MosaicGrid] = {}
    for name, index in terrains.items():
        for scale, tiles in index.tiers.items():
            grids[(name, tier_label(scale))] = MosaicGrid(list(tiles))
    return grids


def _build_sheet_stores(
    fits: dict[tuple[str, str], ChartFit],
    state_dir: Path,
) -> dict[str, SheetStore]:
    """Re-opens every already-persisted mission's HQ sheets at startup
    (RC-5: `SheetStore` re-keyed from terrain to mission short key,
    created lazily from then on, on first `POST .../missions/<key>/
    sheets` -- `_handle_create_sheet`'s own comment has the
    lazy-registration mechanics, mirroring `_build_mission_layer_stores`
    above). A persisted file whose terrain has no loaded `32m` fit is
    skipped, logged, same posture as `chartfit.load_fits_dir`'s own
    per-file catch (its module docstring): that mission's sheets stay
    unreachable until the fit is restored, but one missing fit never
    takes the whole server down."""
    stores: dict[str, SheetStore] = {}
    if not state_dir.is_dir():
        return stores
    for path in sorted(state_dir.glob("hq-sheets-*.json")):
        key = path.stem[len("hq-sheets-") :]
        if not is_valid_mission_key(key):
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        terrain = raw.get("terrain") if isinstance(raw, dict) else None
        if not isinstance(terrain, str):
            continue
        fit = fits.get((terrain, _HQ_TIER))
        if fit is None:
            logger.warning(
                "mission %s: terrain %r has no loaded 32m fit; its HQ "
                "sheets are not reachable until it is restored",
                key,
                terrain,
            )
            continue
        stores[key] = SheetStore(key, terrain, fit, path)
    return stores


def _build_mission_layer_stores(state_dir: Path) -> dict[str, MissionLayerStore]:
    """Re-opens every already-persisted mission's chart layers at
    startup, for restart continuity (plan Stage 2) -- a `GET .../layers`
    or `POST .../ops` for a key not found here is still perfectly
    valid; `_make_handler`'s own route handlers create a store for it
    lazily (`mission_layers.py`'s own module docstring: "only a
    successful `apply_ops` call creates the on-disk file"), the same
    lazy-creation posture `_build_sheet_stores` now also uses."""
    stores: dict[str, MissionLayerStore] = {}
    if not state_dir.is_dir():
        return stores
    for path in sorted(state_dir.glob("mission-layers-*.json")):
        key = path.stem[len("mission-layers-") :]
        if not is_valid_mission_key(key):
            continue
        stores[key] = MissionLayerStore(key, path)
    return stores


def _build_calibration_stores(
    terrains: dict[str, TerrainIndex],
    grids: dict[tuple[str, str], MosaicGrid],
    state_dir: Path,
) -> dict[tuple[str, str], CalibrationStore]:
    """One `CalibrationStore` per (terrain, tier). Cheap: the chart
    fingerprint is computed on a store's first request, not here."""
    stores: dict[tuple[str, str], CalibrationStore] = {}
    for name, index in terrains.items():
        for scale, tiles in index.tiers.items():
            label = tier_label(scale)
            grid = grids[(name, label)]
            stores[(name, label)] = CalibrationStore(
                name,
                label,
                (grid.tiles_wide * TILE_SIZE_PX, grid.tiles_tall * TILE_SIZE_PX),
                functools.partial(chart_fingerprint, tiles),
                state_dir,
            )
    return stores


def _write_json_atomic(path: Path, payload: Any) -> None:
    """Same pattern as `calibration.py`'s/`sheets.py`'s own
    `_write_json_atomic` (tmp file + `os.replace`) -- a third copy here
    rather than importing either: both are module-private, and this is
    the only write this module itself does."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload), encoding="utf-8")
    os.replace(tmp, path)


def _reject_json_constants(token: str) -> None:
    """Python's `json` module accepts the non-standard `NaN`/`Infinity`/
    `-Infinity` tokens by default, parsing them to `float('nan')`/`inf`
    -- exactly the non-finite value root `CLAUDE.md`'s "every float that
    crosses a boundary" rule exists to catch. `parse_constant` is the
    stdlib's own hook for refusing them at parse time, so a NaN/Infinity
    mark takes the same 400 path as a missing field, never reaching
    `math.isfinite` with a value that already slipped past."""
    raise ValueError(f"unexpected constant in JSON body: {token}")


def _make_handler(
    terrains: dict[str, TerrainIndex],
    grids: dict[tuple[str, str], MosaicGrid],
    cache: TileCache,
    static_dir: Path,
    warmup: WarmupScheduler | None,
    sheet_stores: dict[str, SheetStore],
    calibration_stores: dict[tuple[str, str], CalibrationStore],
    fits_dir: Path | None,
    mission_layer_stores: dict[str, MissionLayerStore],
    state_dir: Path | None,
    fits: dict[tuple[str, str], ChartFit],
) -> type[BaseHTTPRequestHandler]:
    resolved_static_dir = static_dir.resolve()

    class RasterChartViewerHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path == _TERRAINS_PATH:
                self._respond_json(200, {"terrains": sorted(terrains)})
                return

            tiers_match = _TIERS_RE.match(path)
            if tiers_match is not None:
                self._handle_tiers(tiers_match.group("terrain"))
                return

            tier_info_match = _TIER_INFO_RE.match(path)
            if tier_info_match is not None:
                self._handle_tier_info(
                    tier_info_match.group("terrain"), tier_info_match.group("tier")
                )
                return

            tile_match = _TILE_RE.match(path)
            if tile_match is not None:
                self._handle_tile(tile_match)
                return

            sheets_match = _API_MISSION_SHEETS_RE.match(path)
            if sheets_match is not None:
                self._handle_list_sheets(
                    sheets_match.group("key"), urlparse(self.path).query
                )
                return

            calibration_match = _API_CALIBRATION_RE.match(path)
            if calibration_match is not None:
                self._handle_get_calibration(
                    calibration_match.group("terrain"),
                    calibration_match.group("tier"),
                    urlparse(self.path).query,
                )
                return

            mission_layers_match = _API_MISSION_LAYERS_RE.match(path)
            if mission_layers_match is not None:
                self._handle_get_mission_layers(
                    mission_layers_match.group("key"), urlparse(self.path).query
                )
                return

            self._serve_static(path)

        def do_PUT(self) -> None:
            path = urlparse(self.path).path

            results_match = _API_CALIBRATION_RESULTS_RE.match(path)
            if results_match is not None:
                self._handle_put_results(
                    results_match.group("terrain"), results_match.group("tier")
                )
                return

            fits_match = _API_FITS_RE.match(path)
            if fits_match is not None:
                self._handle_put_fit(
                    fits_match.group("terrain"), fits_match.group("tier")
                )
                return

            self._respond_json(404, {"error": f"not found: {path}"})

        def _handle_put_fit(self, terrain: str, tier: str) -> None:
            if fits_dir is None:
                self._respond_json(404, {"error": "fits_not_enabled"})
                return
            # Validate both URL segments against the terrain's own known
            # tiers before anything else touches them -- same check as
            # `_handle_tier_info`, and the one that matters here: `tier`
            # feeds a filesystem path below (`_write_json_atomic`), and an
            # unknown string (a Windows backslash climb, among others) must
            # never reach that write. Every sibling route that builds a
            # path from these segments checks this first; this route must
            # too, not a second mechanism.
            index = terrains.get(terrain)
            if index is None or index.tiles_for_label(tier) is None:
                self._respond_json(
                    404, {"error": f"unknown tier {tier!r} for terrain {terrain!r}"}
                )
                return
            body = self._read_json_body(FIT_BODY_MAX_BYTES)
            if body is None:
                return
            try:
                fit = parse_fit(body)
            except ValueError as exc:
                self._respond_json(400, {"error": "invalid_fit", "reason": str(exc)})
                return
            if fit.terrain != terrain or fit.tier != tier:
                self._respond_json(
                    400,
                    {
                        "error": "terrain_tier_mismatch",
                        "reason": (
                            f"body names {fit.terrain!r}/{fit.tier!r}, "
                            f"URL names {terrain!r}/{tier!r}"
                        ),
                    },
                )
                return
            # The one gate check this server can re-run on its own: the
            # fit's *claimed* median/max never trusted bare (module
            # docstring). The point/sheet-count minimums stay the gate
            # tool's job -- this route never sees the taps behind them.
            if (
                fit.accept_median_m > GATE_MEDIAN_THRESHOLD_M
                or fit.accept_max_m > GATE_MAX_THRESHOLD_M
            ):
                self._respond_json(
                    409,
                    {
                        "error": "gate_not_passed",
                        "reason": (
                            f"accept_median_m={fit.accept_median_m:.1f} "
                            f"accept_max_m={fit.accept_max_m:.1f} "
                            f"vs bar {GATE_MEDIAN_THRESHOLD_M:.0f}/"
                            f"{GATE_MAX_THRESHOLD_M:.0f} m"
                        ),
                    },
                )
                return
            _write_json_atomic(fits_dir / f"{terrain}-{tier}.json", body)
            self._respond_json(
                200, {"fit_id": fit.fit_id, "confidence": fit.confidence}
            )

        def _calibration_store(
            self, terrain: str, tier: str
        ) -> CalibrationStore | None:
            """The store for (terrain, tier), or `None` after sending 404
            (an unknown terrain/tier, or a server with no `state_dir`)."""
            store = calibration_stores.get((terrain, tier))
            if store is None:
                self._respond_json(
                    404, {"error": f"no calibration for {terrain!r}/{tier!r}"}
                )
            return store

        def _handle_get_calibration(self, terrain: str, tier: str, query: str) -> None:
            store = self._calibration_store(terrain, tier)
            if store is None:
                return
            since_values = parse_qs(query).get("since")
            since: int | None = None
            if since_values:
                try:
                    since = int(since_values[0])
                except ValueError:
                    since = None
            try:
                self._respond_json(200, store.get(since))
            except CalibrationError as exc:
                self._respond_json(exc.status, exc.body())

        def _handle_put_results(self, terrain: str, tier: str) -> None:
            store = self._calibration_store(terrain, tier)
            if store is None:
                return
            body = self._read_json_body(RESULTS_BODY_MAX_BYTES)
            if body is None:
                return
            try:
                self._respond_json(200, store.put_results(body))
            except CalibrationError as exc:
                self._respond_json(exc.status, exc.body())

        def _handle_post_click(self, terrain: str, tier: str) -> None:
            store = self._calibration_store(terrain, tier)
            if store is None:
                return
            body = self._read_json_body()
            if body is None:
                return
            try:
                result = store.add_click(body)
            except CalibrationError as exc:
                self._respond_json(exc.status, exc.body())
                return
            self._respond_json(201, result)

        def _handle_delete_click(self, terrain: str, tier: str, click_id: str) -> None:
            store = self._calibration_store(terrain, tier)
            if store is None:
                return
            try:
                result = store.delete_click(click_id)
            except CalibrationError as exc:
                self._respond_json(exc.status, exc.body())
                return
            self._respond_json(200, result)

        def do_POST(self) -> None:
            path = urlparse(self.path).path

            create_match = _API_MISSION_SHEETS_RE.match(path)
            if create_match is not None:
                self._handle_create_sheet(create_match.group("key"))
                return

            marks_match = _API_SHEET_MARKS_RE.match(path)
            if marks_match is not None:
                self._handle_add_marks(marks_match.group("id"))
                return

            publish_match = _API_SHEET_PUBLISH_RE.match(path)
            if publish_match is not None:
                self._handle_publish(publish_match.group("id"))
                return

            bin_match = _API_SHEET_BIN_RE.match(path)
            if bin_match is not None:
                self._handle_bin(bin_match.group("id"))
                return

            clicks_match = _API_CALIBRATION_CLICKS_RE.match(path)
            if clicks_match is not None:
                self._handle_post_click(
                    clicks_match.group("terrain"), clicks_match.group("tier")
                )
                return

            mission_ops_match = _API_MISSION_OPS_RE.match(path)
            if mission_ops_match is not None:
                self._handle_post_mission_ops(mission_ops_match.group("key"))
                return

            self._respond_json(404, {"error": f"not found: {path}"})

        def do_DELETE(self) -> None:
            path = urlparse(self.path).path

            sheet_match = _API_SHEET_RE.match(path)
            if sheet_match is not None:
                self._handle_delete_sheet(sheet_match.group("id"))
                return

            click_match = _API_CALIBRATION_CLICK_RE.match(path)
            if click_match is not None:
                self._handle_delete_click(
                    click_match.group("terrain"),
                    click_match.group("tier"),
                    click_match.group("id"),
                )
                return

            self._respond_json(404, {"error": f"not found: {path}"})

        def _handle_tiers(self, terrain: str) -> None:
            index = terrains.get(terrain)
            if index is None:
                self._respond_json(404, {"error": f"unknown terrain: {terrain}"})
                return
            self._respond_json(200, {"tiers": index.tier_labels()})

        def _handle_tier_info(self, terrain: str, tier: str) -> None:
            """Grid metadata the viewer page needs to configure
            OpenSeadragon's custom `TileSource` for this (terrain, tier).
            Also the viewer's own first touch of a (terrain, tier) --
            triggers warm-up here, before the first tile is ever
            requested."""
            index = terrains.get(terrain)
            grid = grids.get((terrain, tier))
            tiles = None if index is None else index.tiles_for_label(tier)
            if index is None or grid is None or tiles is None:
                self._respond_json(
                    404, {"error": f"unknown tier {tier!r} for terrain {terrain!r}"}
                )
                return
            if warmup is not None:
                warmup.touch(terrain, tier, tiles)
            self._respond_json(
                200,
                {
                    "tiles_wide": grid.tiles_wide,
                    "tiles_tall": grid.tiles_tall,
                    "max_level": grid.max_level,
                    "tile_size_px": TILE_SIZE_PX,
                },
            )

        def _handle_tile(self, match: re.Match[str]) -> None:
            terrain = match.group("terrain")
            tier = match.group("tier")
            level = int(match.group("level"))
            vx = int(match.group("vx"))
            vy = int(match.group("vy"))

            index = terrains.get(terrain)
            if index is None:
                self._respond_json(404, {"error": f"unknown terrain: {terrain}"})
                return
            tiles = index.tiles_for_label(tier)
            grid = grids.get((terrain, tier))
            if tiles is None or grid is None:
                self._respond_json(
                    404, {"error": f"unknown tier {tier!r} for terrain {terrain!r}"}
                )
                return
            if warmup is not None:
                warmup.touch(terrain, tier, tiles)
            if not (0 <= level <= grid.max_level):
                self._respond_json(
                    404,
                    {
                        "error": (
                            f"level {level} out of range "
                            f"[0, {grid.max_level}] for {terrain}/{tier}"
                        )
                    },
                )
                return

            jpeg_bytes = compose_view_tile(
                cache, terrain, tier, grid, tiles, level, vx, vy
            )
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(jpeg_bytes)))
            self.end_headers()
            self.wfile.write(jpeg_bytes)

        # --- HQ chart layers (plan Stage 3/4) --------------------------

        def _find_store_for_sheet(self, sheet_id: str) -> SheetStore | None:
            """`/api/v1/sheets/<id>/...` carries no terrain -- the one
            store (of possibly several) that holds this id, or `None`
            if no store does (404 unknown sheet)."""
            for store in sheet_stores.values():
                if store.has_sheet(sheet_id):
                    return store
            return None

        def _read_json_body(self, max_bytes: int = BODY_MAX_BYTES) -> Any:
            """Reads and parses the request body, applying the same
            bounds every HQ route needs: a `Content-Length` that is
            missing, not an integer, or over `max_bytes` (default
            `BODY_MAX_BYTES`; the calibration results route passes its own
            larger cap) is 400
            (never read unboundedly); `NaN`/`Infinity`/`-Infinity`
            tokens are refused by `_reject_json_constants`, the same
            400 path as malformed JSON. Returns `None` and has already
            sent the 400 response when the body could not be read --
            callers check for that and return immediately.

            An over-cap body within `_BODY_DRAIN_MAX_BYTES` is still
            read and discarded before the 400 is sent: a client's
            unread bytes left sitting in the socket make the OS send a
            TCP reset on close, which the client sees as a connection
            error instead of the 400 body (sane values: the failure a
            caller gets should describe why, not how the socket died).
            Past that drain ceiling the request is refused outright,
            accepting the reset -- draining an arbitrarily large,
            possibly-lying `Content-Length` would itself be the
            unbounded read this cap exists to prevent."""
            length_header = self.headers.get("Content-Length")
            try:
                length = int(length_header) if length_header is not None else -1
            except ValueError:
                length = -1
            if length < 0 or length > max_bytes:
                if 0 <= length <= _BODY_DRAIN_MAX_BYTES:
                    self.rfile.read(length)
                else:
                    self.close_connection = True
                self._respond_json(
                    400, {"error": f"Content-Length must be 0 to {max_bytes}"}
                )
                return None
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                return json.loads(
                    raw_body or b"{}", parse_constant=_reject_json_constants
                )
            except (json.JSONDecodeError, ValueError) as exc:
                self._respond_json(400, {"error": f"invalid JSON body: {exc}"})
                return None

        def _respond_sheet_error(self, exc: SheetError) -> None:
            self._respond_json(exc.status, exc.body())

        def _handle_list_sheets(self, key: str, query: str) -> None:
            if not is_valid_mission_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            store = sheet_stores.get(key)
            if store is None:
                # A mission key this process has never created a sheet
                # for -- simply has no sheets to offer, so a page
                # polling it gets the same shape as "nothing changed"
                # rather than an error it would have to special-case.
                self._respond_json(200, {"revision": 0})
                return
            since_values = parse_qs(query).get("since", ["0"])
            try:
                since = int(since_values[0])
            except (ValueError, IndexError):
                since = 0
            self._respond_json(200, store.list_since(since))

        def _handle_create_sheet(self, key: str) -> None:
            if not is_valid_mission_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            body = self._read_json_body()
            if body is None:
                return
            if not isinstance(body, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return
            store = sheet_stores.get(key)
            # Lazily created, same posture as mission layers'
            # _handle_post_mission_ops: **a mission is always exactly
            # one terrain** (plan "Decisions"), so `terrain` in the
            # body is only consulted the first time this key is seen --
            # a later create request for the same key keeps using the
            # store (and its terrain/fit) that key already has, even if
            # its own `terrain` field names something else.
            candidate_only = store is None
            if store is None:
                terrain = body.get("terrain")
                if not isinstance(terrain, str) or terrain not in terrains:
                    self._respond_json(404, {"error": f"unknown terrain: {terrain!r}"})
                    return
                fit = fits.get((terrain, _HQ_TIER))
                if fit is None:
                    self._respond_json(409, {"error": "terrain_not_fitted"})
                    return
                if state_dir is None:
                    # Defensive only: __init__ refuses a `fits_dir`
                    # with no `state_dir` (ValueError), and `fits` is
                    # only ever non-empty when `fits_dir` was given --
                    # so `fit` could not have been found above if this
                    # were reachable. Kept so a future change to that
                    # invariant fails loudly here rather than crashing
                    # on `state_dir / ...` below, and so mypy can
                    # narrow `state_dir` to `Path` past this point.
                    self._respond_json(404, {"error": "hq_sheets_not_enabled"})
                    return
                store = SheetStore(
                    key, terrain, fit, state_dir / f"hq-sheets-{key}.json"
                )
            try:
                sheet = store.create_draft(body.get("name"))
            except SheetError as exc:
                self._respond_sheet_error(exc)
                return
            if candidate_only:
                sheet_stores[key] = store
            self._respond_json(
                201,
                {
                    "sheet_id": sheet.id,
                    "state": sheet.state,
                    "fit": store.fit_summary(),
                },
            )

        def _handle_add_marks(self, sheet_id: str) -> None:
            store = self._find_store_for_sheet(sheet_id)
            if store is None:
                self._respond_json(404, {"error": f"unknown sheet: {sheet_id}"})
                return
            body = self._read_json_body()
            if body is None:
                return
            if not isinstance(body, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return
            try:
                marks_total = store.add_marks(sheet_id, body.get("marks"))
            except SheetError as exc:
                self._respond_sheet_error(exc)
                return
            self._respond_json(200, {"marks_total": marks_total})

        def _handle_publish(self, sheet_id: str) -> None:
            store = self._find_store_for_sheet(sheet_id)
            if store is None:
                self._respond_json(404, {"error": f"unknown sheet: {sheet_id}"})
                return
            try:
                store.publish(sheet_id)
            except SheetError as exc:
                self._respond_sheet_error(exc)
                return
            self._respond_json(200, {"state": "published"})

        def _handle_bin(self, sheet_id: str) -> None:
            store = self._find_store_for_sheet(sheet_id)
            if store is None:
                self._respond_json(404, {"error": f"unknown sheet: {sheet_id}"})
                return
            try:
                store.bin(sheet_id)
            except SheetError as exc:
                self._respond_sheet_error(exc)
                return
            self._respond_json(200, {"state": "binned"})

        def _handle_delete_sheet(self, sheet_id: str) -> None:
            store = self._find_store_for_sheet(sheet_id)
            if store is None:
                self._respond_json(404, {"error": f"unknown sheet: {sheet_id}"})
                return
            try:
                store.delete_draft(sheet_id)
            except SheetError as exc:
                self._respond_sheet_error(exc)
                return
            self.send_response(204)
            self.end_headers()

        # --- Kneeboard sync: mission chart layers (plan Stage 2) -------

        def _handle_get_mission_layers(self, key: str, query: str) -> None:
            if not is_valid_mission_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            store = mission_layer_stores.get(key)
            if store is None:
                # A key this process has never written for -- the
                # fresh, empty single-layer document, never persisted
                # by a GET (mission_layers.py's own module docstring).
                self._respond_json(200, fresh_layers_document())
                return
            since_values = parse_qs(query).get("since", ["0"])
            try:
                since = int(since_values[0])
            except (ValueError, IndexError):
                since = 0
            # `snapshot_since_json`, not `snapshot_since` + `_respond_json`'s
            # own `json.dumps` -- the full document is already
            # serialized text here (each layer's own cached
            # `wire_json()`), so this response costs O(changed
            # layers), not O(document), on the poll that sees a
            # revision change (`[[RC-B14]]`).
            self._respond_json_raw(200, store.snapshot_since_json(since))

        def _handle_post_mission_ops(self, key: str) -> None:
            if not is_valid_mission_key(key):
                self._respond_json(400, {"error": f"not a valid mission key: {key!r}"})
                return
            if state_dir is None:
                self._respond_json(404, {"error": "mission_layers_not_enabled"})
                return
            body = self._read_json_body(OPS_BODY_MAX_BYTES)
            if body is None:
                return
            if not isinstance(body, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return
            store = mission_layer_stores.get(key)
            # Lazily created (mission_layers.py's own module docstring:
            # "only a successful apply_ops call creates the on-disk
            # file") -- a candidate store is tried but only registered
            # here, in the dict every other request reads from, once
            # its own first batch actually succeeds; a failing first
            # batch leaves no trace at all, in memory or on disk.
            candidate_only = store is None
            if store is None:
                store = MissionLayerStore(key, state_dir / f"mission-layers-{key}.json")
            try:
                revision = store.apply_ops(body.get("ops"))
            except OpsError as exc:
                self._respond_json(exc.status, exc.body())
                return
            if candidate_only:
                mission_layer_stores[key] = store
            self._respond_json(200, {"revision": revision})

        def _serve_static(self, path: str) -> None:
            relative = "index.html" if path == "/" else path.lstrip("/")
            candidate = (resolved_static_dir / relative).resolve()
            try:
                candidate.relative_to(resolved_static_dir)
            except ValueError:
                self._respond_json(403, {"error": "forbidden"})
                return
            if not candidate.is_file():
                self._respond_json(404, {"error": f"not found: {path}"})
                return

            data = candidate.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", _guess_static_content_type(candidate))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _respond_json(self, status: int, body: Any) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def _respond_json_raw(self, status: int, json_text: str) -> None:
            """Same wire shape as `_respond_json`, but `json_text` is
            already-serialized JSON text -- skips a second `json.dumps`
            pass over a payload that can be large (the mission-layers
            GET route's full-document response,
            `mission_layers.MissionLayerStore.snapshot_since_json`,
            `[[RC-B14]]`)."""
            payload = json_text.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            logger.debug("%s - %s", self.address_string(), format % args)

    return RasterChartViewerHandler


class RasterChartViewerServer:
    """Owns the LAN-facing HTTP server; mirrors `aircraft-layer/src/api/
    server.py`'s `TelemetryAPIServer` shape."""

    def __init__(
        self,
        terrains: dict[str, TerrainIndex],
        cache: TileCache,
        static_dir: Path,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        warmup: WarmupScheduler | None = None,
        fits_dir: Path | None = None,
        state_dir: Path | None = None,
    ) -> None:
        """`fits_dir`/`state_dir` are both optional and go together
        (plan Stage 3): omit both for a viewer with no HQ chart layers
        at all (every existing route is unaffected, and no `*.json` fit
        is ever read); giving `fits_dir` without `state_dir` is a
        configuration error (a fit with nowhere to persist its sheets),
        raised loudly rather than silently disabling the feature."""
        if fits_dir is not None and state_dir is None:
            raise ValueError("state_dir is required when fits_dir is given")
        self._terrains = terrains
        self._grids = _build_grids(terrains)
        self._cache = cache
        self._static_dir = static_dir
        self._host = host
        self._port = port
        self._warmup = warmup
        self._fits_dir = fits_dir
        self._state_dir = state_dir
        self._fits = load_fits_dir(fits_dir) if fits_dir is not None else {}
        self._sheet_stores = (
            _build_sheet_stores(self._fits, state_dir) if state_dir is not None else {}
        )
        # Paper-sheet calibration needs only somewhere to persist, not a fit.
        self._calibration_stores = (
            _build_calibration_stores(terrains, self._grids, state_dir)
            if state_dir is not None
            else {}
        )
        # Kneeboard sync (plan Stage 2, [[RC-5]]): mission chart layers,
        # same "only somewhere to persist" requirement as calibration --
        # no fit needed, since this store holds no DCS-coordinate ink.
        self._mission_layer_stores = (
            _build_mission_layer_stores(state_dir) if state_dir is not None else {}
        )
        self._httpd: ThreadingHTTPServer | None = None

    def __enter__(self) -> Self:
        self.open()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    @property
    def port(self) -> int:
        """Bound port. Useful when constructed with `port=0` (OS-assigned)."""
        if self._httpd is None:
            raise RuntimeError("call open() before reading port")
        return int(self._httpd.server_address[1])

    def open(self) -> None:
        """Bind and start listening. Does not block."""
        self._httpd = ThreadingHTTPServer(
            (self._host, self._port),
            _make_handler(
                self._terrains,
                self._grids,
                self._cache,
                self._static_dir,
                self._warmup,
                self._sheet_stores,
                self._calibration_stores,
                self._fits_dir,
                self._mission_layer_stores,
                self._state_dir,
                self._fits,
            ),
        )
        logger.info("raster chart viewer listening on %s:%d", self._host, self.port)

    def close(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None

    def serve_forever(self) -> None:
        """Serve requests until `close()` is called from another thread."""
        if self._httpd is None:
            raise RuntimeError("call open() before serve_forever()")
        self._httpd.serve_forever()
