"""HTTP client for mission-interpreter's MI service (port 7802 per
`service/server.py`'s `DEFAULT_PORT`). `MissionInterpreterClient` mirrors `belief.
brain_client.BrainLayerClient`'s shape -- stdlib `urllib.request`, a
background worker thread per concern, never blocking the poll thread --
with one structural difference: `BrainLayerClient` has exactly one slot
each for "escalate" and "poll"; this client needs *two* independent
background workers (route fetch, full-run-and-poll) because `belief.
briefing.advance_briefing_state` may ask for a route well before it ever
asks for a full run (a hot/air start never does), and asking for a full
run is a decision made in a *later* poll than the one that asked for the
route -- by which time the route worker has already finished and exited.

**Module independence**: this is body-layer's own, independent copy of
an HTTP seam against a sibling subproject's service, same posture as
`belief.audio_client.AudioAdapterClient` against `audio-adapter` and
`aircraft_client.AircraftLayerClient` against `aircraft-layer` -- no
import of anything under `mission-interpreter/`.

**Every float that crosses this wire is `math.isfinite`-checked at the
parse** (simulated values stay finite and plausible): `json.loads` accepts the non-standard `NaN`/`Infinity` tokens, and
MI's own server-side check (`runtime.route_read.read_route`) is a
*different process* on the LAN, not a guarantee this client may skip --
`_parse_plain_route` below rejects a non-finite `x`/`y` the moment it is
parsed, the same way `belief.briefing.mission_reading_from_full_reading`
relies on `belief.mission_phase.load_mission_understanding_data`'s own
check for the full-reading path.

**Fire-and-forget, newest-key-wins per concern.** `ensure_route`/
`request_full` each start a background worker only if one is not already
in flight for the *same* key; calling either for a *different* key starts
a fresh worker and the old one's own next loop iteration notices its
generation has been superseded and exits without depositing anything more
-- `belief.briefing.advance_briefing_state` is what decides a result is
stale by its `key` field regardless, so an old worker's last deposit
before noticing the supersession is harmless (dropped by the key check,
not acted on)."""

from __future__ import annotations

import json
import logging
import math
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from aircraft_client import AircraftLayerClient, AircraftLayerError
from belief.area_picture import parse_area_picture
from belief.briefing import (
    AreasResultInput,
    RadioPresetsHz,
    RouteResultInput,
    StatusResultInput,
)

logger = logging.getLogger(__name__)

#: MI service default port (`mission-interpreter/src/service/server.py`'s
#: own `DEFAULT_PORT`) -- not read from there (module independence); kept
#: here only as the default `base_url` suffix for callers that build one.
DEFAULT_PORT = 7802

_DEFAULT_REQUEST_TIMEOUT_S = 5.0
_DEFAULT_STATUS_POLL_INTERVAL_S = 2.0

#: `.miz` upload size is bounded by `aircraft_client.get_mission_file`'s
#: own cap on the read side; this is the matching bound on the PUT body
#: this client sends on, mirroring MI's own `MAX_MIZ_BODY_BYTES` (module
#: independence -- no shared constant, each side declares its own).
_MAX_MIZ_BODY_BYTES = 100 * 1024 * 1024

#: `GET /readings/{key}` `state` values that mean "the run has reached a
#: terminal outcome, stop polling" -- `service/runs.py`'s closed set plus
#: `"done"`, which `_run_full` checks separately since it also carries
#: the reading.
_TERMINAL_STATES = frozenset({"done", "failed", "cancelled"})


class MissionInterpreterError(RuntimeError):
    """Raised internally, inside this client's own background workers, on
    a transport/parse failure talking to the MI service -- never raised to
    a caller of `ensure_route`/`request_full`/`fetch_areas`/`mark_airborne`/
    `cancel` (all fire-and-forget); caught and turned into an `error`
    field on the deposited result instead, same posture `belief.
    brain_client.BrainLayerError` already has for its own background
    poll thread."""


@dataclass(frozen=True, slots=True)
class BingoResult:
    key: str
    run_token: str
    fuel_kg: int | None


@dataclass(frozen=True, slots=True)
class ClientResults:
    """What `drain_results()` returns -- at most one of each kind, the
    *latest* deposited since the previous drain (an intermediate status
    update superseded by a later one in the same drain interval carries no
    information `advance_briefing_state` needs that the later one does
    not already carry, since it is a monotonic state machine)."""

    route: RouteResultInput | None = None
    status: StatusResultInput | None = None
    #: The newest areas result (highest revision) this interval.
    areas: AreasResultInput | None = None
    bingo: BingoResult | None = None


def _parse_plain_route(raw: object) -> tuple[tuple[int, float, float], ...]:
    """Parses the plain, untagged route shape `PUT /missions/{key}`,
    `POST /missions/{key}/start` and `GET /readings/{key}`'s top-level
    `route` field all carry (`runtime.route_read.RouteRead.route`'s own
    `dataclasses.asdict` JSON) --
    `[{"index", "x", "y", "place_name"}, ...]`. Raises `ValueError` on any
    malformed or non-finite value -- caught by this module's own callers
    and turned into a `RouteResultInput.error`, never passed on as a
    plausible-looking point (module docstring)."""
    if not isinstance(raw, list):
        raise ValueError(  # noqa: TRY004
            f"expected a JSON list for route, got {type(raw).__name__}"
        )
    points: list[tuple[int, float, float]] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError(f"malformed route point: {item!r}")  # noqa: TRY004
        index = item.get("index")
        x = item.get("x")
        y = item.get("y")
        if isinstance(index, bool) or not isinstance(index, int):
            raise ValueError(f"malformed route point index: {item!r}")  # noqa: TRY004
        if (
            isinstance(x, bool)
            or not isinstance(x, (int, float))
            or isinstance(y, bool)
            or not isinstance(y, (int, float))
        ):
            raise ValueError(f"malformed route point coordinate: {item!r}")  # noqa: TRY004
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError(f"non-finite route point coordinate: x={x!r} y={y!r}")
        points.append((index, float(x), float(y)))
    return tuple(points)


def _parse_radio_presets_hz(raw: object) -> RadioPresetsHz:
    """Keep the usable subset of the optional Mi-24P preset response."""
    if not isinstance(raw, dict):
        return ()
    presets: list[tuple[str, int, int]] = []
    for radio, channels in raw.items():
        if radio not in ("R-863", "R-828") or not isinstance(channels, dict):
            continue
        for channel, hz in channels.items():
            # JSON encodes channel numbers as canonical decimal string keys.
            if (
                not isinstance(channel, str)
                or len(channel) > 16
                or not channel.isascii()
                or not channel.isdecimal()
            ):
                continue
            number = int(channel)
            if (
                str(number) == channel
                and number < 2**53
                and type(hz) is int
                and 0 < hz < 2**53
            ):
                presets.append((radio, number, hz))
    return tuple(presets)


@dataclass
class MissionInterpreterClient:
    """`base_url` has no trailing slash, e.g. `"http://127.0.0.1:7802"`.
    `aircraft_client` is the already-configured `AircraftLayerClient` this
    process already has -- the `.miz` itself comes from the collector
    (`GET /mission_start/miz?key=`), not from the MI service."""

    base_url: str
    aircraft_client: AircraftLayerClient
    request_timeout_s: float = _DEFAULT_REQUEST_TIMEOUT_S
    status_poll_interval_s: float = _DEFAULT_STATUS_POLL_INTERVAL_S

    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _pending_start: str | None = field(default=None, repr=False)
    _route_worker: threading.Thread | None = field(default=None, repr=False)
    _status_key: str | None = field(default=None, repr=False)
    _status_worker: threading.Thread | None = field(default=None, repr=False)
    #: Bumped every `request_full` call -- a worker reads its own
    #: generation once at start and compares it on every poll iteration;
    #: a mismatch means a later `request_full`/`cancel` has superseded it,
    #: so it exits without depositing anything more (module docstring).
    _status_generation: int = field(default=0, repr=False)
    _cancel_requested: set[int] = field(default_factory=set, repr=False)
    _results_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _results: deque[
        RouteResultInput | StatusResultInput | AreasResultInput | BingoResult
    ] = field(default_factory=deque, repr=False)
    _areas_worker: threading.Thread | None = field(default=None, repr=False)
    _bingo_worker: threading.Thread | None = field(default=None, repr=False)
    _bingo_requested: tuple[str, str, float] | None = field(default=None, repr=False)

    # -- public, fire-and-forget -----------------------------------------

    def ensure_route(self, key: str) -> None:
        """Queue this activation, including when it restarts the same key."""
        with self._lock:
            self._pending_start = key
            with self._results_lock:
                self._results = deque(
                    item
                    for item in self._results
                    if not isinstance(item, RouteResultInput)
                )
            if self._route_worker is None:
                self._route_worker = threading.Thread(
                    target=self._start_routes, daemon=True
                )
                self._route_worker.start()

    def _start_routes(self) -> None:
        # Keep starts serialized so an older upload cannot reactivate a stale run.
        while True:
            with self._lock:
                key = self._pending_start
                self._pending_start = None
                if key is None:
                    self._route_worker = None
                    return
            result = self._fetch_route(key)
            with self._lock:
                if self._pending_start is None:
                    self._deposit(result)

    def fetch_bingo(self, key: str, run_token: str, now: float) -> None:
        """Poll the active flight setting alongside briefing, including in flight."""
        with self._lock:
            if self._bingo_worker is not None and self._bingo_worker.is_alive():
                return
            requested = self._bingo_requested
            if (
                requested is not None
                and requested[:2] == (key, run_token)
                and now - requested[2] < self.status_poll_interval_s
            ):
                return
            self._bingo_requested = (key, run_token, now)
            self._bingo_worker = threading.Thread(
                target=self._read_bingo, args=(key, run_token), daemon=True
            )
            self._bingo_worker.start()

    def _read_bingo(self, key: str, run_token: str) -> None:
        url = f"{self.base_url}/missions/{urllib.parse.quote(key, safe='')}/bingo/{run_token}"
        try:
            with urllib.request.urlopen(
                url, timeout=self.request_timeout_s
            ) as response:
                body = self._parse_json_object(response.read(256), url)
        except (urllib.error.URLError, OSError, MissionInterpreterError):
            return
        if "bingo_fuel_kg" in body:
            fuel = body["bingo_fuel_kg"]
            if fuel is None or (type(fuel) is int and 0 <= fuel <= 2**53 - 1):
                self._deposit(BingoResult(key, run_token, fuel))

    def request_full(self, key: str) -> None:
        """Starts a background worker that requests a full run for `key`
        and polls its status every `status_poll_interval_s` until a
        terminal state, depositing one `StatusResultInput` per change --
        a no-op if a worker for this exact key is already running (MI's
        own `POST .../full` is additionally idempotent, so even a second,
        genuinely new worker for the same key would cost nothing but a
        wasted round trip). Never blocks."""
        with self._lock:
            if (
                self._status_key == key
                and self._status_worker is not None
                and self._status_worker.is_alive()
            ):
                return
            self._status_generation += 1
            generation = self._status_generation
            self._status_key = key
            worker = threading.Thread(
                target=self._run_full, args=(generation, key), daemon=True
            )
            self._status_worker = worker
            worker.start()

    def fetch_areas(self, key: str, since: int) -> None:
        """Fetch the pilot's areas for `key` newer than revision
        `since` on a short-lived thread; a no-op while one is in flight.
        Never blocks."""
        self._start_areas(key, since, airborne=False)

    def mark_airborne(self, key: str, since: int) -> None:
        """Lift-off: tell MI `key` is airborne (the questions box
        locks), then fetch the areas one last time. Never blocks."""
        self._start_areas(key, since, airborne=True)

    def _start_areas(self, key: str, since: int, *, airborne: bool) -> None:
        with self._lock:
            busy = self._areas_worker is not None and self._areas_worker.is_alive()
            if busy and not airborne:
                return
            worker = threading.Thread(
                target=self._fetch_areas, args=(key, since, airborne), daemon=True
            )
            self._areas_worker = worker
            worker.start()

    def cancel(self, key: str) -> None:
        """Marks any currently-tracked run for `key` to stop polling, and
        fires `POST /readings/{key}/cancel` directly on its own short-lived
        thread regardless -- MI's own route is a no-op on an unknown key
        (`server.py`'s own docstring), so sending it even when this client
        has no worker tracking `key` (e.g. a process restart lost the
        local tracking state) is always safe. Never blocks."""
        with self._lock:
            if self._status_key == key:
                self._cancel_requested.add(self._status_generation)
        threading.Thread(
            target=self._post_cancel_best_effort, args=(key,), daemon=True
        ).start()

    def drain_results(self) -> ClientResults:
        """Non-blocking: returns the latest `RouteResultInput`/
        `StatusResultInput` deposited since the previous call, or `None`
        for either kind not seen this interval. Safe to call every poll
        regardless of whether any worker is running."""
        with self._results_lock:
            items = list(self._results)
            self._results.clear()
        route: RouteResultInput | None = None
        status: StatusResultInput | None = None
        areas: AreasResultInput | None = None
        bingo: BingoResult | None = None
        for item in items:
            if isinstance(item, RouteResultInput):
                route = item
            elif isinstance(item, AreasResultInput):
                if areas is None or item.revision > areas.revision:
                    areas = item
            elif isinstance(item, BingoResult):
                bingo = item
            else:
                status = item
        return ClientResults(route=route, status=status, areas=areas, bingo=bingo)

    # -- background workers ----------------------------------------------

    def _deposit(
        self,
        item: RouteResultInput | StatusResultInput | AreasResultInput | BingoResult,
    ) -> None:
        with self._results_lock:
            self._results.append(item)

    def _fetch_route(self, key: str) -> RouteResultInput:
        """Start the MI run, uploading the mission only if it is missing."""
        try:
            result = self._post_start(key)
            if result is None:
                result = self._put_mission(
                    key, self.aircraft_client.get_mission_file(key)
                )
            route = _parse_plain_route(result.get("route"))
        except (MissionInterpreterError, AircraftLayerError, ValueError) as exc:
            return RouteResultInput(
                key=key, route=None, start_kind=None, error=str(exc)
            )
        start_kind = result.get("start_kind")
        if start_kind not in ("cold", "hot", "air"):
            return RouteResultInput(
                key=key,
                route=None,
                start_kind=None,
                error=f"bad start_kind: {start_kind!r}",
            )
        token = result.get("briefing_run_token")
        return RouteResultInput(
            key=key,
            route=route,
            start_kind=start_kind,
            error=None,
            radio_presets_hz=_parse_radio_presets_hz(result.get("radio_presets_hz")),
            run_token=token
            if isinstance(token, str) and re.fullmatch(r"[0-9a-f]{32}", token)
            else None,
        )

    def _run_full(self, generation: int, key: str) -> None:
        try:
            self._post_full(key)
        except MissionInterpreterError as exc:
            self._deposit(
                StatusResultInput(
                    key=key, state="failed", reading=None, reason=str(exc)
                )
            )
            return
        while True:
            with self._lock:
                if generation != self._status_generation:
                    return
                should_cancel = generation in self._cancel_requested
            if should_cancel:
                self._post_cancel_best_effort(key)
                return
            try:
                result = self._get_reading(key)
            except MissionInterpreterError as exc:
                self._deposit(
                    StatusResultInput(
                        key=key, state="failed", reading=None, reason=str(exc)
                    )
                )
                return
            state = (result.get("state") if result else None) or "failed"
            self._deposit(
                StatusResultInput(
                    key=key,
                    state=state,
                    reading=result.get("reading") if result else None,
                    reason=result.get("reason") if result else None,
                )
            )
            if state in _TERMINAL_STATES:
                return
            time.sleep(self.status_poll_interval_s)

    # -- plumbing ----------------------------------------------------------

    def _get_reading(self, key: str) -> dict[str, Any] | None:
        """`GET /readings/{key}` -> the parsed JSON object, or `None` on a
        `404` (nothing known for `key` yet -- `server.py`'s own posture).
        Raises `MissionInterpreterError` on any other failure."""
        url = f"{self.base_url}/readings/{urllib.parse.quote(key)}"
        try:
            with urllib.request.urlopen(
                url, timeout=self.request_timeout_s
            ) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            raise MissionInterpreterError(f"request to {url} failed: {exc}") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise MissionInterpreterError(f"request to {url} failed: {exc}") from exc
        return self._parse_json_object(body, url)

    def _post_start(self, key: str) -> dict[str, Any] | None:
        """`POST /missions/{key}/start` -> `{"route", "start_kind"}`, or
        `None` on a `404` (MI holds no route for `key` -- also what an MI
        without this route answers, so the caller's `PUT` path covers it).
        Raises `MissionInterpreterError` on any other failure."""
        url = f"{self.base_url}/missions/{urllib.parse.quote(key)}/start"
        request = urllib.request.Request(url, data=b"", method="POST")
        try:
            with urllib.request.urlopen(
                request, timeout=self.request_timeout_s
            ) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            detail = exc.read().decode("utf-8", errors="replace")
            raise MissionInterpreterError(
                f"POST {url} failed: {exc} ({detail})"
            ) from exc
        except (urllib.error.URLError, OSError) as exc:
            raise MissionInterpreterError(f"request to {url} failed: {exc}") from exc
        return self._parse_json_object(body, url)

    def _put_mission(self, key: str, data: bytes) -> dict[str, Any]:
        """`PUT /missions/{key}` with `data` (the `.miz` bytes) ->
        `{"route", "start_kind"}` (`server.py`'s own docstring). Raises
        `MissionInterpreterError` on any failure, including a `400`
        (bad mission file -- carried in the message, not a distinct
        exception type: `_fetch_route`'s own caller treats every failure
        here the same way, "unable briefing")."""
        if len(data) > _MAX_MIZ_BODY_BYTES:
            raise MissionInterpreterError(
                f"mission file ({len(data)} bytes) exceeds {_MAX_MIZ_BODY_BYTES} byte cap"
            )
        url = f"{self.base_url}/missions/{urllib.parse.quote(key)}"
        request = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/zip"},
            method="PUT",
        )
        try:
            with urllib.request.urlopen(
                request, timeout=self.request_timeout_s
            ) as response:
                body = response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise MissionInterpreterError(
                f"PUT {url} failed: {exc} ({detail})"
            ) from exc
        except (urllib.error.URLError, OSError) as exc:
            raise MissionInterpreterError(f"request to {url} failed: {exc}") from exc
        return self._parse_json_object(body, url)

    def _post_full(self, key: str) -> None:
        self._post_empty(f"/readings/{urllib.parse.quote(key)}/full")

    def _fetch_areas(self, key: str, since: int, airborne: bool) -> None:
        """Optionally tell MI the key is airborne first (so the
        last fetch sees the last Send), then `GET .../edits/areas?since=`
        and deposit the parsed picture when it changed. Failures are
        logged; the next poll asks again."""
        quoted = urllib.parse.quote(key)
        if airborne:
            try:
                self._post_empty(f"/missions/{quoted}/airborne")
            except MissionInterpreterError:
                logger.warning("airborne POST failed for key %s (continuing)", key)
        url = f"{self.base_url}/missions/{quoted}/edits/areas?since={since}"
        try:
            with urllib.request.urlopen(
                url, timeout=self.request_timeout_s
            ) as response:
                body = self._parse_json_object(response.read(), url)
        except (urllib.error.URLError, OSError, MissionInterpreterError) as exc:
            logger.warning("areas fetch failed for key %s: %s", key, exc)
            return
        revision = body.get("revision")
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
            logger.warning("areas for key %s: bad revision %r", key, revision)
            return
        if "edits" not in body or revision <= since:
            return
        edits = body["edits"]
        try:
            picture = parse_area_picture(
                edits.get("picture") if isinstance(edits, dict) else None
            )
        except ValueError as exc:
            logger.warning("areas for key %s refused: %s", key, exc)
            return
        self._deposit(AreasResultInput(key=key, revision=revision, picture=picture))

    def _post_cancel_best_effort(self, key: str) -> None:
        try:
            self._post_empty(f"/readings/{urllib.parse.quote(key)}/cancel")
        except MissionInterpreterError:
            logger.warning("cancel POST failed for key %s (continuing)", key)

    def _post_empty(self, path: str) -> None:
        url = f"{self.base_url}{path}"
        request = urllib.request.Request(url, data=b"", method="POST")
        try:
            with urllib.request.urlopen(
                request, timeout=self.request_timeout_s
            ) as response:
                response.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise MissionInterpreterError(
                f"POST {url} failed: {exc} ({detail})"
            ) from exc
        except (urllib.error.URLError, OSError) as exc:
            raise MissionInterpreterError(f"request to {url} failed: {exc}") from exc

    @staticmethod
    def _parse_json_object(body: bytes, url: str) -> dict[str, Any]:
        try:
            result = json.loads(body)
        except json.JSONDecodeError as exc:
            raise MissionInterpreterError(f"invalid JSON from {url}: {exc}") from exc
        if not isinstance(result, dict):
            raise MissionInterpreterError(
                f"expected a JSON object from {url}, got {type(result).__name__}"
            )
        return result


__all__ = [
    "DEFAULT_PORT",
    "ClientResults",
    "MissionInterpreterClient",
    "MissionInterpreterError",
]
