"""Simulation LOS reuse and bounded wingman-specific requests for visual draws."""

from __future__ import annotations

import math
import secrets
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Final, NamedTuple, Protocol

import tuning
from aircraft_client import AircraftLayerError
from perception.association import WorldObjectCandidate
from perception.cockpit_mask import wingbrain_mask_for
from perception.geometry import GeoPosition
from perception.naked_eye_source import _resolve_los_by_unit_name
from perception.source import OwnshipState
from perception.unit_sight import within_mask
from perception.wingman_source import Sightline
from wingbrain.status import nonnegative_number

#: Three-dimensional distance within which wingmen reuse fresh player LOS.
PLAYER_SHARE_RADIUS_M: Final[float] = tuning.real(
    "wingbrain.sightlines.PLAYER_SHARE_RADIUS_M",
    500.0,
    lo=0.0,
    hi=1500.0,
    status="judgement",
)
#: Simulation lifetime of a wingman sightline, measured from its world sample.
CACHE_LIFETIME_S: Final[float] = tuning.real(
    "wingbrain.sightlines.CACHE_LIFETIME_S",
    3.0,
    lo=2.0,
    hi=10.0,
    status="judgement",
)
MAX_RAYS: Final[int] = 12

_Ray = tuple[float, float, float, float, float, float]


class _Identity(NamedTuple):
    object_id: int
    unit_name: str | None
    object_type: str
    is_ownship: bool | None
    mission_unit_id: int | None


@dataclass(frozen=True)
class _Point:
    key: int
    position: GeoPosition


class SightlineFeeds(Protocol):
    def get_wingman_sightlines_latest(self) -> dict[str, Any] | None: ...

    def post_wingman_sightlines(
        self, request_id: int, rays: Sequence[_Ray]
    ) -> None: ...


@dataclass(frozen=True)
class _Key:
    observer: object
    own_identity: _Identity
    target_identity: _Identity | _Point
    warm: bool = False


@dataclass(frozen=True)
class _Request:
    key: _Key
    t_sim: float
    ray: _Ray


@dataclass(frozen=True)
class _Batch:
    request_id: int
    requests: tuple[_Request | None, ...]

    @property
    def warm_only(self) -> bool:
        return all(request is None or request.key.warm for request in self.requests)


def _fresh(current: float, tested: float) -> bool:
    return 0 <= current - tested < CACHE_LIFETIME_S


class WingmanSightlines:
    """Owns one in-flight batch and fresh independent answers for one flight."""

    def __init__(self, feeds: SightlineFeeds) -> None:
        self._feeds = feeds
        self._batch: _Batch | None = None
        self._cache: dict[_Key, tuple[float, Sightline]] = {}
        self._queued: list[_Request] = []
        self._remaining: dict[object, int] = {}
        self._identities: dict[int, _Identity] = {}
        self._player_verdicts: dict[int, bool] = {}
        self._player: WorldObjectCandidate | None = None
        self._round = 0
        self._warm_cursor: dict[object, int] = {}
        self._fog_sample: tuple[float, float] | None = None

    def reset(self) -> None:
        self._batch = None
        self._cache.clear()
        self._warm_cursor.clear()
        self._queued.clear()
        self._remaining.clear()
        self._identities.clear()
        self._player_verdicts.clear()
        self._player = None
        self._round = 0
        self._fog_sample = None

    def flare_visibility(self, now_sim: float | None) -> float | None:
        sample = self._fog_sample
        if sample is not None and now_sim is not None and _fresh(now_sim, sample[0]):
            return sample[1]
        return None

    def begin(
        self,
        world: dict[str, Any],
        candidates: tuple[WorldObjectCandidate, ...],
        t_sim: float,
        roster_started_at: float | None,
        active: Sequence[object],
        due: Sequence[object],
        *,
        mission_ids: Mapping[int, int] | None = None,
    ) -> None:
        raw = world.get("objects")
        objects = (
            [item for item in raw if isinstance(item, dict)]
            if isinstance(raw, list)
            else []
        )
        names = {
            item["object_id"]: item["unit_name"]
            for item in objects
            if type(item.get("object_id")) is int
            and isinstance(item.get("unit_name"), str)
        }
        ids = mission_ids or {}
        self._identities = {
            candidate.object_id: _Identity(
                candidate.object_id,
                names.get(candidate.object_id),
                candidate.object_type,
                candidate.is_ownship,
                ids.get(candidate.object_id),
            )
            for candidate in candidates
        }
        identities = set(self._identities.values())
        active_set = set(active)

        def current_key(key: _Key) -> bool:
            target = key.target_identity
            return (
                key.observer in active_set
                and key.own_identity in identities
                and (isinstance(target, _Point) or target in identities)
            )

        self._warm_cursor = {
            observer: cursor
            for observer, cursor in self._warm_cursor.items()
            if observer in active_set
        }
        self._player = (
            next(
                (candidate for candidate in candidates if candidate.is_ownship is True),
                None,
            )
            if sum(item.get("is_ownship") is True for item in objects) == 1
            else None
        )
        self._cache = {
            key: value
            for key, value in self._cache.items()
            if current_key(key) and _fresh(t_sim, value[0])
        }

        try:
            snapshot = (
                self._feeds.get_wingman_sightlines_latest()
                if due or self._batch
                else None
            )
        except AircraftLayerError:
            snapshot = None
        player_snapshot = snapshot
        if player_snapshot is not None and roster_started_at is not None:
            receipt = nonnegative_number(player_snapshot.get("received_wall_clock_s"))
            if receipt is None or receipt < roster_started_at:
                player_snapshot = None
        joined, _, _, _ = _resolve_los_by_unit_name(objects, t_sim, player_snapshot)
        self._player_verdicts = {
            object_id: verdict.live_los_clear for object_id, verdict in joined.items()
        }

        batch = self._batch
        if batch is not None:
            current_requests = tuple(
                request
                if request is not None
                and current_key(request.key)
                and _fresh(t_sim, request.t_sim)
                else None
                for request in batch.requests
            )
            response = (snapshot or {}).get("wingman_sightlines")
            reply = response if isinstance(response, dict) else {}
            reply_time = nonnegative_number(reply.get("dcs_model_time_s"))
            reply_receipt = nonnegative_number(reply.get("received_wall_clock_s"))
            answers = reply.get("clear")
            if (
                type(reply.get("request_id")) is int
                and reply["request_id"] == batch.request_id
                and reply_time is not None
                and reply_receipt is not None
                and (roster_started_at is None or reply_receipt >= roster_started_at)
                and isinstance(answers, list)
                and len(answers) == len(current_requests)
                and all(answer is None or type(answer) is bool for answer in answers)
            ):
                self._batch = None
                ordinary = any(
                    request is not None and not request.key.warm
                    for request in current_requests
                )
                if ordinary or (not any(current_requests) and not batch.warm_only):
                    visibility = nonnegative_number(reply.get("fog_visibility_m"))
                    self._fog_sample = (
                        (reply_time, visibility)
                        if visibility is not None and ordinary
                        else None
                    )
                for request, clear in zip(current_requests, answers, strict=True):
                    if (
                        request is not None
                        and type(clear) is bool
                        and _fresh(reply_time, request.t_sim)
                    ):
                        self._cache[request.key] = (
                            request.t_sim,
                            Sightline.CLEAR if clear else Sightline.BLOCKED,
                        )
            elif any(current_requests):
                self._batch = _Batch(batch.request_id, current_requests)
            else:
                self._batch = None

        self._remaining.clear()
        self._queued.clear()
        if due and (self._batch is None or self._batch.warm_only):
            per_observer, extra = divmod(MAX_RAYS, len(due))
            for index in range(len(due)):
                observer = due[(index + self._round) % len(due)]
                self._remaining[observer] = per_observer + (index < extra)
            self._round = (self._round + 1) % len(due)

    def check(
        self,
        observer: object,
        ownship: OwnshipState,
        own_object_id: int,
        candidate: WorldObjectCandidate,
        deferred_at: float | None,
        *,
        independent: bool = False,
    ) -> Sightline:
        own_identity = self._identities.get(own_object_id)
        target_identity = self._identities.get(candidate.object_id)
        if own_identity is None or target_identity is None:
            return Sightline.UNKNOWN
        key = _Key(observer, own_identity, target_identity)
        shared = None
        player = self._player
        if (
            not independent
            and player is not None
            and math.dist(
                (ownship.x, ownship.z, ownship.alt_m),
                (player.x, player.z, player.alt_m),
            )
            <= PLAYER_SHARE_RADIUS_M
        ):
            shared = self._player_verdicts.get(candidate.object_id)
        return self._check(
            key,
            ownship,
            GeoPosition(candidate.x, candidate.z, candidate.alt_m),
            deferred_at,
            shared,
        )

    def rule_visible_units(
        self,
        observer: object,
        ownship: OwnshipState,
        own_object_id: int,
        candidates: tuple[WorldObjectCandidate, ...],
    ) -> frozenset[int]:
        """Read direct LOS evidence and use leftover slots for mask-admitted units."""
        own_identity = self._identities.get(own_object_id)
        if own_identity is None or not candidates:
            return frozenset()
        warm = self._batch is None or (
            self._batch.warm_only
            and any(not request.key.warm for request in self._queued)
        )
        mask = wingbrain_mask_for(ownship.aircraft_type or "")
        cursor = self._warm_cursor.get(observer, 0) % len(candidates)
        visible: set[int] = set()
        for index in range(len(candidates)):
            item = (cursor + index) % len(candidates)
            candidate = candidates[item]
            target = self._identities.get(candidate.object_id)
            if (
                target is None
                or target.mission_unit_id is None
                or candidate.object_id == own_object_id
            ):
                continue
            key = _Key(observer, own_identity, target)
            warm_key = replace(key, warm=True)
            evidence = self._cache.get(key) or self._cache.get(warm_key)
            if evidence is not None and evidence[1] is Sightline.BLOCKED:
                continue
            if evidence is None and (not warm or self._remaining.get(observer, 0) <= 0):
                continue
            if not within_mask(ownship, candidate, mask):
                continue
            if evidence is not None:
                visible.add(target.mission_unit_id)
            elif (
                self._check(
                    warm_key,
                    ownship,
                    GeoPosition(candidate.x, candidate.z, candidate.alt_m),
                    None,
                    None,
                )
                is Sightline.WAITING
            ):
                self._warm_cursor[observer] = item + 1
        return frozenset(visible)

    def check_point(
        self,
        observer: object,
        ownship: OwnshipState,
        own_object_id: int,
        point_key: int,
        point: GeoPosition,
        deferred_at: float | None,
    ) -> Sightline:
        own_identity = self._identities.get(own_object_id)
        if own_identity is None:
            return Sightline.UNKNOWN
        return self._check(
            _Key(observer, own_identity, _Point(point_key, point)),
            ownship,
            point,
            deferred_at,
            None,
        )

    def _check(
        self,
        key: _Key,
        ownship: OwnshipState,
        point: GeoPosition,
        deferred_at: float | None,
        shared: bool | None,
    ) -> Sightline:
        cached = self._cache.get(key)
        batch = self._batch
        waiting = batch is not None and any(
            request is not None
            and request.key == key
            and _fresh(ownship.t_sim, request.t_sim)
            and (deferred_at is None or deferred_at == request.t_sim)
            for request in batch.requests
        )
        if (
            deferred_at is not None
            and not waiting
            and (cached is None or cached[0] != deferred_at)
        ):
            return Sightline.UNKNOWN
        if shared is not None:
            return Sightline.CLEAR if shared else Sightline.BLOCKED
        if cached is not None:
            return cached[1]
        if waiting:
            return Sightline.WAITING if deferred_at is not None else Sightline.UNKNOWN
        observer = key.observer
        if deferred_at is None and self._remaining.get(observer, 0) > 0:
            ray: _Ray = (
                ownship.x,
                ownship.z,
                ownship.alt_m,
                point.x,
                point.z,
                point.alt_m,
            )
            if all(-2_000_000 <= value <= 2_000_000 for value in ray):
                self._remaining[observer] -= 1
                self._queued.append(_Request(key, ownship.t_sim, ray))
                return Sightline.WAITING
        return Sightline.UNKNOWN

    def send(self) -> None:
        if not self._queued:
            return
        requests = tuple(self._queued)
        self._queued.clear()
        request_id = 1 + secrets.randbelow(2**48 - 1)
        try:
            self._feeds.post_wingman_sightlines(
                request_id, [request.ray for request in requests]
            )
        except AircraftLayerError:
            return
        self._batch = _Batch(request_id, requests)
