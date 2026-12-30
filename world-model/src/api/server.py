"""World-model's HTTP seam -- a read-only LAN-reachable wrapper around `query.describe.
describe_position`, `query.search.find_place_by_name`, and
`query.line_of_sight.line_of_sight_clear`, mirroring `aircraft-layer/src/
api/server.py`'s shape exactly (module-level path constants, a
`_make_handler(...)` factory closing over the server's bound state and
returning a `BaseHTTPRequestHandler` subclass, a `_respond_json` helper, an
owning class with `open()`/`close()`/`serve_forever()`/`port`/context
manager).

Unlike the aircraft-layer API, this server has **no `POST` routes at all**
-- world-model's query surface is entirely read-only, so only the `400`
"bad query param" case applies here, never `503`/non-GET handling.

**Two modes.** The single-theatre mode binds
one server instance to exactly one already-open `sqlite3.Connection` and
one `theatre` string at construction time (mirrors `describe_position`'s
own `(conn, theatre, ...)` signature -- the connection is already scoped
to one theatre's `.sqlite`, see `world-model/CLAUDE.md`'s "one SQLite file
per region" decision). Every route that takes a `theatre` query param
validates it against this bound `theatre` and answers `400` on a
mismatch, rather than silently querying with the wrong projection
(`describe_position` calls `dcs_coords.dcs_to_wgs84(theatre, ...)`
internally -- a caller passing the wrong theatre string against this
process would otherwise get a plausible-looking but wrong lat/lon with no
indication anything went wrong).

**The `world_model_dir` mode** (`WorldModelAPIServer(world_model_dir=...)`,
no `conn`/`theatre`) instead resolves a connection *per request*, from
the request's own `theatre` query param -- `_TheatreConnectionCache.
resolve` opens `<world_model_dir>/<theatre.lower()>-full.sqlite` lazily,
read-only (`file:...?mode=ro`, the same URI form `body-layer/src/
perception/geometry.py`'s `open_world_model` uses), caches it by theatre
name, and applies the identical guards body-layer's own
`_maybe_switch_theatre` runs before trusting a store: `theatre` must be a
plain name (`store.theatre.THEATRE_NAME_RE`; `theatre` here is as untrusted
as the LAN caller sending it, so it is checked *before* it ever reaches a
path or a SQLite URI string -- no path or URI injection), the opened
store's own built region (if any) must agree with the requested `theatre`,
and the theatre must be convertible: registered, or the store carries its
fitted projection, which is then registered in this process (WM-M17). Only
this mode serves `/projection` (mission-interpreter, WM-M17). **In this mode, `/find_place_by_name` also
requires `theatre`** (the single-theatre mode has only one theatre to
query) -- `world_enrich.world_model_client.WorldModelClient.
get_find_place_by_name` sends it on every call (harmless, ignored, in
single-theatre mode). Serialized onto the
same single `HTTPServer` thread as the single-theatre mode (see below),
so the connection cache needs no locking. `close()` closes every cached
connection, not just one.

`named_places_radius_m`/`navaids_radius_m`/`los_samples`/`probe_db_path`
are constructor args on `WorldModelAPIServer`, not query params -- no
caller-side reason for a per-call override, and exposing `probe_db_path`
as a client-suppliable path would be a needless surface even under this
project's current no-auth exemption (see root `CLAUDE.md`'s "Agents"
section). Each defaults to `None` here and is only forwarded to the
underlying `query` function when set, so the function's own module-level
default (see `query.describe`/`query.line_of_sight`) is what actually
applies -- this avoids re-declaring those private default constants a
second time in this module, where they could silently drift out of sync.

**Deliberate deviation from `aircraft-layer/src/api/server.py`: `HTTPServer`
(single-threaded), not `ThreadingHTTPServer`.** That server shares
in-memory caches across request threads, which is safe; this server shares
one `sqlite3.Connection`, which is not -- a `sqlite3.Connection` may only
be used from the thread that created it unless opened with
`check_same_thread=False`, and even then concurrent statement execution on
one connection object is not safe. Serializing all requests onto one
thread sidesteps both problems with no real cost: this is an offline,
low-volume, single-consumer read path ("dozens of calls, not
thousands"). Note this only fixes the *concurrent
access* half of sqlite3's thread rules -- if `serve_forever()` is ever run
on a different thread than the one that opened `conn` (e.g. a background
server thread in a test), the connection must still be opened with
`check_same_thread=False` by the caller; this module does not open the
connection itself, so it cannot enforce that. (The `world_model_dir`
mode opens its own connections, always with `mode=ro`, which does not need
`check_same_thread=False` -- every open and every query happens on
whichever single thread calls `serve_forever()`.)

Response bodies for the two dataclass-returning routes are built with
stdlib `dataclasses.asdict()` -- every dataclass involved
(`PositionDescription` and its nested `*Info` types, `PlaceMatch`) is
`@dataclass(frozen=True)` with only primitives/`list`/`None`/other such
dataclasses as field types, so `asdict()` recurses through all of it
correctly and the result round-trips through `json.dumps` with no custom
`to_dict` method needed anywhere in `query/` -- a field added to
`PositionDescription` reaches the wire with no change here.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import TracebackType
from typing import Any, Self
from urllib.parse import parse_qs, urlparse

from dcs_coords import projection_for, wgs84_to_dcs
from dcs_coords.mgrs import mgrs_to_wgs84
from probe_store.paths import probe_store_path
from query.describe import describe_position
from query.line_of_sight import line_of_sight_clear
from query.search import find_place_by_name
from store.reader import feature_layer_bbox, load_only_region
from store.schema import open_store_read_only
from store.theatre import is_theatre_name, register_store_projection, same_theatre

logger = logging.getLogger(__name__)

#: LAN-facing by design, mirroring `aircraft-layer/src/api/server.py`'s
#: `DEFAULT_HOST`.
DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 7792

_DESCRIBE_POSITION_PATH = "/describe_position"
_FIND_PLACE_BY_NAME_PATH = "/find_place_by_name"
_LINE_OF_SIGHT_PATH = "/line_of_sight"
_MGRS_TO_POSITION_PATH = "/mgrs_to_position"
_PROJECTION_PATH = "/projection"

#: Out-of-theatre refusal margin for `/mgrs_to_position` -- a first cut,
#: not independently measured: the pilot broadcasts an MGRS from inside the
#: built region, never from off its edge, so 20 km is generous slack
#: around the store's own bbox rather than a precisely fitted bound.
_MGRS_OUT_OF_THEATRE_MARGIN_M = 20_000.0

#: Upper bound on the number of distinct kind names `/find_place_by_name`'s
#: `kinds=` query param may carry: an unvalidated `kinds=` lets ~33,000
#: comma-separated tokens each bind one SQL variable in
#: `store.reader.feature_name_ascii_matches`'s `kind IN (?,...)`, raising
#: an uncaught `sqlite3.OperationalError`. Counted from every `kind=`
#: literal the store writer can actually produce: `build/ingest_osm.py`
#: (`named_place`, `water`, `coastline`, `settlement`, `landcover`),
#: `build/ingest_beacons.py` (`navaid`, `airfield`, `runway`),
#: `build/ingest_roadnet.py` (`road`), `roadnet/junctions.py`
#: (`junction`), `terrain/features.py` (`ridge`, `valley`) -- 12 distinct
#: kinds, so no legitimate caller ever needs more than this many in one
#: request.
_MAX_KIND_FILTERS = 12


def _parse_query(path: str) -> tuple[str, dict[str, str]]:
    """Splits a request path into `(route, params)`, taking only the first
    value of each query-string key (this API has no repeated-key params)."""
    parsed = urlparse(path)
    params = {key: values[0] for key, values in parse_qs(parsed.query).items()}
    return parsed.path, params


def _require_float(params: dict[str, str], key: str) -> float:
    """Raises `ValueError` (caller turns this into a `400`) if `key` is
    missing or not parseable as a `float`."""
    if key not in params:
        raise ValueError(f"missing required query param {key!r}")
    try:
        return float(params[key])
    except ValueError as exc:
        raise ValueError(f"query param {key!r} must be a number") from exc


def _require_theatre(params: dict[str, str], bound_theatre: str) -> None:
    """Raises `ValueError` if `theatre` is missing or does not match this
    server's own bound theatre -- see the module docstring for why this
    must be loud rather than silently accepted."""
    theatre = params.get("theatre")
    if theatre is None:
        raise ValueError("missing required query param 'theatre'")
    if not same_theatre(theatre, bound_theatre):
        raise ValueError(
            f"theatre {theatre!r} does not match this server's bound theatre "
            f"{bound_theatre!r}"
        )


def _describe_position_response(
    conn: sqlite3.Connection,
    theatre: str,
    params: dict[str, str],
    probe_db_path: Path | None,
    named_places_radius_m: float | None,
    navaids_radius_m: float | None,
) -> tuple[int, Any]:
    """`(status, body)` for `/describe_position` -- shared by both the
    single-theatre and `world_model_dir` handler factories so the one
    query body exists once."""
    try:
        x = _require_float(params, "x")
        z = _require_float(params, "z")
    except ValueError as exc:
        return 400, {"error": str(exc)}

    kwargs: dict[str, Any] = {"probe_db_path": probe_db_path}
    if named_places_radius_m is not None:
        kwargs["named_places_radius_m"] = named_places_radius_m
    if navaids_radius_m is not None:
        kwargs["navaids_radius_m"] = navaids_radius_m

    result = describe_position(conn, theatre, x, z, **kwargs)
    return 200, asdict(result)


def _parse_kinds(params: dict[str, str]) -> list[str] | None:
    """Parses `kinds=` into the `list[str] | None` `find_place_by_name`
    expects, or raises `ValueError` (caller turns this into a `400`) --
    mirrors `_require_float`'s raise/caller-catches shape. Each
    comma-separated token is stripped, empty tokens are dropped, and
    duplicates are removed (order preserved): a caller-side flood of empty
    tokens then cleans to the empty list, which is treated exactly like a missing
    `kinds` param -- `find_place_by_name`'s own default (`query.search.
    PLACE_KINDS`) applies, same as if `kinds` had never been sent.
    Otherwise, more than `_MAX_KIND_FILTERS` distinct kinds is rejected
    before `store.reader.feature_name_ascii_matches` ever binds one SQL
    variable per element."""
    kinds_param = params.get("kinds")
    if kinds_param is None:
        return None

    cleaned: list[str] = []
    seen: set[str] = set()
    for token in kinds_param.split(","):
        stripped = token.strip()
        if not stripped or stripped in seen:
            continue
        seen.add(stripped)
        cleaned.append(stripped)

    if not cleaned:
        return None
    if len(cleaned) > _MAX_KIND_FILTERS:
        raise ValueError(
            f"query param 'kinds' names {len(cleaned)} distinct kinds, "
            f"more than the {_MAX_KIND_FILTERS} the store can ever produce"
        )
    return cleaned


def _find_place_by_name_response(
    conn: sqlite3.Connection, params: dict[str, str]
) -> tuple[int, Any]:
    """`(status, body)` for `/find_place_by_name` -- `find_place_by_name`
    itself takes no `theatre` (it is not a coordinate lookup), so this
    function needs none either; see the module docstring for which modes
    still require `theatre` in the query string regardless."""
    text = params.get("text")
    if text is None:
        return 400, {"error": "missing required query param 'text'"}

    try:
        kinds = _parse_kinds(params)
    except ValueError as exc:
        return 400, {"error": str(exc)}

    matches = find_place_by_name(conn, text, kinds)
    return 200, [asdict(match) for match in matches]


def _line_of_sight_response(
    conn: sqlite3.Connection,
    theatre: str,
    params: dict[str, str],
    los_samples: int | None,
) -> tuple[int, Any]:
    """`(status, body)` for `/line_of_sight`."""
    try:
        ox = _require_float(params, "ox")
        oz = _require_float(params, "oz")
        oalt = _require_float(params, "oalt")
        tx = _require_float(params, "tx")
        tz = _require_float(params, "tz")
        talt = _require_float(params, "talt")
    except ValueError as exc:
        return 400, {"error": str(exc)}

    kwargs: dict[str, Any] = {}
    if los_samples is not None:
        kwargs["samples"] = los_samples

    clear = line_of_sight_clear(conn, theatre, (ox, oz, oalt), (tx, tz, talt), **kwargs)
    return 200, {"clear": clear}


def _mgrs_to_position_response(
    conn: sqlite3.Connection, theatre: str, params: dict[str, str]
) -> tuple[int, Any]:
    """`(status, body)` for `/mgrs_to_position`: MGRS string -> DCS
    `(x, z)`, the inverse of `describe_position`'s own `mgrs` field.
    Refuses (`400`) a position that resolves outside the built region's
    own bbox by more than `_MGRS_OUT_OF_THEATRE_MARGIN_M` -- reuses
    `store.reader.feature_layer_bbox` rather than a new per-theatre
    bound."""
    mgrs = params.get("mgrs")
    if mgrs is None:
        return 400, {"error": "missing required query param 'mgrs'"}

    try:
        lat, lon = mgrs_to_wgs84(mgrs)
    except ValueError as exc:
        return 400, {"error": f"could not parse MGRS {mgrs!r}: {exc}"}

    try:
        x, z = wgs84_to_dcs(theatre, lat, lon)
    except ValueError as exc:
        return 400, {"error": str(exc)}

    bbox = feature_layer_bbox(conn, kinds=None)
    if bbox is not None:
        min_x, max_x, min_z, max_z = bbox
        margin = _MGRS_OUT_OF_THEATRE_MARGIN_M
        if not (
            min_x - margin <= x <= max_x + margin
            and min_z - margin <= z <= max_z + margin
        ):
            return 400, {
                "error": (
                    f"MGRS {mgrs!r} resolves outside the built region for "
                    f"{theatre!r} (more than {margin:.0f} m past its bbox)"
                )
            }

    return 200, {"x": x, "z": z}


class _TheatreConnectionCache:
    """The `world_model_dir` mode's per-theatre lazy connection pool --
    see the module docstring's "The new `world_model_dir` mode" section
    for the two guards `resolve` applies and why. Never raises: every
    failure mode (unknown theatre, store not built, built-region
    mismatch) is returned as a plain error-message string, which the
    caller turns into a `400`."""

    def __init__(self, world_model_dir: Path) -> None:
        self._world_model_dir = world_model_dir
        self._connections: dict[str, sqlite3.Connection] = {}

    def resolve(self, theatre: str) -> sqlite3.Connection | str:
        if not is_theatre_name(theatre):
            return f"theatre {theatre[:64]!r} is not a theatre name"
        # One connection per terrain, whatever case a request spells it in.
        key = theatre.casefold()
        cached = self._connections.get(key)
        if cached is not None:
            return cached

        db_path = self._world_model_dir / f"{theatre.lower()}-full.sqlite"
        try:
            # `check_same_thread=False`: this connection is opened lazily
            # by whichever thread handles the first request for `theatre`
            # (`serve_forever()`'s own thread, which need not be the
            # thread that later calls `close_all()` -- same reasoning as
            # `api/__main__.py`'s single-theatre `conn`, see that
            # module's own comment).
            conn = open_store_read_only(db_path, check_same_thread=False)
            built_region = load_only_region(conn)
        except sqlite3.Error:
            return f"world model for theatre {theatre!r} not built: {db_path}"
        except ValueError as exc:
            # Wrong `schema_version`: the store exists
            # but this code cannot read it -- say so, not "not built".
            return f"world-model store {db_path} is unusable: {exc}"

        if built_region is not None and not same_theatre(built_region.theatre, theatre):
            conn.close()
            return (
                f"world-model store {db_path} was built for theatre "
                f"{built_region.theatre!r}, but the requested theatre is "
                f"{theatre!r}"
            )
        try:
            convertible = register_store_projection(conn, theatre)
        except (sqlite3.Error, ValueError) as exc:
            conn.close()
            return f"world-model store {db_path} has an unusable projection: {exc}"
        if not convertible:
            conn.close()
            return f"theatre {theatre!r} has no projection: not registered, none in {db_path}"

        self._connections[key] = conn
        return conn

    def probe_path(self, theatre: str) -> Path:
        """The theatre's probe store, where in-flight gathering (WM-M12)
        writes. Call only after `resolve` accepted `theatre`."""
        return probe_store_path(
            self._world_model_dir / f"{theatre.lower()}-full.sqlite"
        )

    def close_all(self) -> None:
        for conn in self._connections.values():
            conn.close()
        self._connections.clear()


def _make_handler(
    conn: sqlite3.Connection,
    theatre: str,
    probe_db_path: Path | None,
    named_places_radius_m: float | None,
    navaids_radius_m: float | None,
    los_samples: int | None,
) -> type[BaseHTTPRequestHandler]:
    class WorldModelRequestHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path, params = _parse_query(self.path)
            if path == _DESCRIBE_POSITION_PATH:
                self._handle_describe_position(params)
                return
            if path == _FIND_PLACE_BY_NAME_PATH:
                self._handle_find_place_by_name(params)
                return
            if path == _LINE_OF_SIGHT_PATH:
                self._handle_line_of_sight(params)
                return
            if path == _MGRS_TO_POSITION_PATH:
                self._handle_mgrs_to_position(params)
                return
            self._respond_json(404, {"error": f"not found: {path}"})

        def _handle_describe_position(self, params: dict[str, str]) -> None:
            try:
                _require_theatre(params, theatre)
            except ValueError as exc:
                self._respond_json(400, {"error": str(exc)})
                return
            status, body = _describe_position_response(
                conn,
                theatre,
                params,
                probe_db_path,
                named_places_radius_m,
                navaids_radius_m,
            )
            self._respond_json(status, body)

        def _handle_find_place_by_name(self, params: dict[str, str]) -> None:
            status, body = _find_place_by_name_response(conn, params)
            self._respond_json(status, body)

        def _handle_line_of_sight(self, params: dict[str, str]) -> None:
            try:
                _require_theatre(params, theatre)
            except ValueError as exc:
                self._respond_json(400, {"error": str(exc)})
                return
            status, body = _line_of_sight_response(conn, theatre, params, los_samples)
            self._respond_json(status, body)

        def _handle_mgrs_to_position(self, params: dict[str, str]) -> None:
            try:
                _require_theatre(params, theatre)
            except ValueError as exc:
                self._respond_json(400, {"error": str(exc)})
                return
            status, body = _mgrs_to_position_response(conn, theatre, params)
            self._respond_json(status, body)

        def _respond_json(self, status: int, body: Any) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            logger.debug("%s - %s", self.address_string(), format % args)

    return WorldModelRequestHandler


def _make_multi_theatre_handler(
    cache: _TheatreConnectionCache,
    probe_db_path: Path | None,
    named_places_radius_m: float | None,
    navaids_radius_m: float | None,
    los_samples: int | None,
) -> type[BaseHTTPRequestHandler]:
    """The `world_model_dir` mode's handler -- every route resolves its
    own `(conn, theatre)` per request via `cache.resolve`, rather than
    closing over one bound connection, see the module docstring."""

    class MultiTheatreWorldModelRequestHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path, params = _parse_query(self.path)
            if path == _DESCRIBE_POSITION_PATH:
                self._handle_describe_position(params)
                return
            if path == _FIND_PLACE_BY_NAME_PATH:
                self._handle_find_place_by_name(params)
                return
            if path == _LINE_OF_SIGHT_PATH:
                self._handle_line_of_sight(params)
                return
            if path == _MGRS_TO_POSITION_PATH:
                self._handle_mgrs_to_position(params)
                return
            if path == _PROJECTION_PATH:
                self._handle_projection(params)
                return
            self._respond_json(404, {"error": f"not found: {path}"})

        def _handle_projection(self, params: dict[str, str]) -> None:
            """The theatre's projection parameters, for a consumer that
            converts in-process (`dcs_coords.register_projection`)."""
            resolved = self._resolve(params)
            if resolved is None:
                return
            _conn, theatre = resolved
            params_ = projection_for(theatre)
            assert params_ is not None  # `resolve` checked it is convertible
            self._respond_json(200, {"theatre": theatre, **asdict(params_)})

        def _resolve(
            self, params: dict[str, str]
        ) -> tuple[sqlite3.Connection, str] | None:
            """Validates/resolves `theatre` from `params`, responding
            itself (`400`) and returning `None` on any failure -- a
            path-shaped or otherwise unregistered `theatre` is rejected
            by `cache.resolve` before any path or SQLite URI is built
            (module docstring's security-memory reference)."""
            theatre = params.get("theatre")
            if theatre is None:
                self._respond_json(
                    400, {"error": "missing required query param 'theatre'"}
                )
                return None
            resolved = cache.resolve(theatre)
            if isinstance(resolved, str):
                self._respond_json(400, {"error": resolved})
                return None
            return resolved, theatre

        def _handle_describe_position(self, params: dict[str, str]) -> None:
            resolved = self._resolve(params)
            if resolved is None:
                return
            conn, theatre = resolved
            status, body = _describe_position_response(
                conn,
                theatre,
                params,
                probe_db_path
                if probe_db_path is not None
                else cache.probe_path(theatre),
                named_places_radius_m,
                navaids_radius_m,
            )
            self._respond_json(status, body)

        def _handle_find_place_by_name(self, params: dict[str, str]) -> None:
            # Unlike the single-theatre mode, `theatre` is required here
            # too -- there is no bound connection to fall back to (module
            # docstring).
            resolved = self._resolve(params)
            if resolved is None:
                return
            conn, _theatre = resolved
            status, body = _find_place_by_name_response(conn, params)
            self._respond_json(status, body)

        def _handle_line_of_sight(self, params: dict[str, str]) -> None:
            resolved = self._resolve(params)
            if resolved is None:
                return
            conn, theatre = resolved
            status, body = _line_of_sight_response(conn, theatre, params, los_samples)
            self._respond_json(status, body)

        def _handle_mgrs_to_position(self, params: dict[str, str]) -> None:
            resolved = self._resolve(params)
            if resolved is None:
                return
            conn, theatre = resolved
            status, body = _mgrs_to_position_response(conn, theatre, params)
            self._respond_json(status, body)

        def _respond_json(self, status: int, body: Any) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            logger.debug("%s - %s", self.address_string(), format % args)

    return MultiTheatreWorldModelRequestHandler


class WorldModelAPIServer:
    """Owns the read-only world-model LAN API; mirrors `aircraft-layer`'s
    `TelemetryAPIServer` shape (`open()`/`close()`/`serve_forever()`/
    `port`/context manager).

    Give either `(conn, theatre)` (the single-theatre mode) or
    `world_model_dir` (the multi-theatre mode) -- never
    both, never neither. See the module docstring for what each mode
    actually does."""

    def __init__(
        self,
        conn: sqlite3.Connection | None = None,
        theatre: str | None = None,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        probe_db_path: Path | None = None,
        named_places_radius_m: float | None = None,
        navaids_radius_m: float | None = None,
        los_samples: int | None = None,
        *,
        world_model_dir: Path | None = None,
    ) -> None:
        single_theatre_given = conn is not None or theatre is not None
        if single_theatre_given == (world_model_dir is not None):
            raise ValueError(
                "give exactly one of (conn, theatre) or world_model_dir, "
                "never both and never neither"
            )
        if single_theatre_given and (conn is None or theatre is None):
            raise ValueError("single-theatre mode needs both conn and theatre")

        self._conn = conn
        self._theatre = theatre
        self._theatre_cache = (
            _TheatreConnectionCache(world_model_dir)
            if world_model_dir is not None
            else None
        )
        self._host = host
        self._port = port
        self._probe_db_path = probe_db_path
        self._named_places_radius_m = named_places_radius_m
        self._navaids_radius_m = navaids_radius_m
        self._los_samples = los_samples
        self._httpd: HTTPServer | None = None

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
        if self._theatre_cache is not None:
            handler = _make_multi_theatre_handler(
                self._theatre_cache,
                self._probe_db_path,
                self._named_places_radius_m,
                self._navaids_radius_m,
                self._los_samples,
            )
        else:
            assert self._conn is not None and self._theatre is not None
            handler = _make_handler(
                self._conn,
                self._theatre,
                self._probe_db_path,
                self._named_places_radius_m,
                self._navaids_radius_m,
                self._los_samples,
            )
        self._httpd = HTTPServer((self._host, self._port), handler)
        logger.info("world-model API listening on %s:%d", self._host, self.port)

    def close(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._theatre_cache is not None:
            self._theatre_cache.close_all()

    def serve_forever(self) -> None:
        """Serve requests until `close()` is called from another thread."""
        if self._httpd is None:
            raise RuntimeError("call open() before serve_forever()")
        self._httpd.serve_forever()
