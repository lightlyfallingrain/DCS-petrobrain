"""Radio-scoped formation recovery and modeled signal flares (WB-B12)."""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from itertools import count
from typing import Final

import tuning
from dcs_coords.snail import dcs_to_snail
from perception.wingman_source import FLARE_LIFETIME_S, ModeledFlare
from wingbrain.radio_client import RADIO_MATCH_HZ, RadioRecoveryCall
from wingbrain.radio_mark import mark_grid_words
from wingbrain.radio_worker import RadioWorker
from wingbrain.recovery_message import FLARE_COLORS, RecoveryMessage

logger = logging.getLogger(__name__)

#: Simulation seconds to turn toward a known cue before calling the lead.
SEARCH_S: Final = tuning.real(
    "wingbrain.recovery_radio.SEARCH_S", 4.0, lo=1.0, hi=20.0, status="judgement"
)
#: Simulation seconds to wait for the addressed position reply.
REQUEST_WAIT_S: Final = tuning.real(
    "wingbrain.recovery_radio.REQUEST_WAIT_S", 8.0, lo=3.0, hi=35.0, status="judgement"
)
#: Retry interval while the radio worker cannot admit the position call.
REQUEST_RETRY_S: Final = tuning.real(
    "wingbrain.recovery_radio.REQUEST_RETRY_S", 1.0, lo=0.25, hi=5.0, status="judgement"
)
#: Earliest flare request after calling for position.
FLARE_DELAY_S: Final = tuning.real(
    "wingbrain.recovery_radio.FLARE_DELAY_S", 3.0, lo=1.0, hi=15.0, status="judgement"
)
#: Maximum age of the transmitting aircraft’s own navigation sample.
SOURCE_MAX_AGE_S: Final = tuning.real(
    "wingbrain.recovery_radio.SOURCE_MAX_AGE_S",
    3.0,
    lo=1.0,
    hi=10.0,
    status="judgement",
)

_CAPABLE = frozenset({"Mi-24P", "Mi-24V", "Mi-8MT", "Mi-8MTV2", "Mi-8MTV-2"})
_NAMES = ("", "One", "Two", "Three", "Four")
_NO_ACTION: dict[str, object] = {"ok": False}


def _callsign(number: int) -> str:
    return _NAMES[number] if 1 <= number <= 4 else f"Number {number}"


@dataclass(frozen=True)
class AircraftPosition:
    identity: object
    aircraft_type: str
    x: float
    z: float
    altitude_m: float
    t_sim: float


@dataclass
class _Release:
    color: str
    presentation_queued: bool = False


@dataclass
class _Stock:
    remaining: dict[str, int] = field(
        default_factory=lambda: dict.fromkeys(FLARE_COLORS, 2)
    )
    accepted: dict[tuple[int, int], _Release] = field(default_factory=dict)

    def choose(self) -> str | None:
        return next(
            (color for color, quantity in self.remaining.items() if quantity > 0),
            None,
        )

    def accept(self, request: tuple[int, int], color: str) -> _Release:
        release = self.accepted[request] = _Release(color)
        self.remaining[color] -= 1
        return release


@dataclass
class _Episode:
    number: int
    generation: int
    lead: int | None
    started: float
    request: int = 0
    frequency: int | None = None
    issued: float | None = None
    reported: bool = False
    flare_requested: bool = False
    heard_color: str | None = None
    flare_applied: bool = False
    flare_notified: bool = False


@dataclass(frozen=True)
class _Receipt:
    call: RadioRecoveryCall
    actor: int | None


class RecoveryRadio:
    """Poll-thread exchanges with explicit sender and heard-recipient authority."""

    def __init__(
        self,
        worker: RadioWorker | None,
        *,
        now: Callable[[], float | None],
        player: Callable[[], int | None],
        source: Callable[[int], AircraftPosition | None],
        status: Callable[[int, float | None], dict[str, object]],
        move: Callable[..., bool],
        sighting: Callable[[int, float | None, str], tuple[float, float] | None],
        present: Callable[[dict[str, object]], None],
        dispatch: Callable[[int | None], None],
        theatre: Callable[[], str | None] = lambda: None,
    ) -> None:
        self._worker = worker
        self._now = now
        self._player = player
        self._source = source
        self._status = status
        self._move = move
        self._sighting = sighting
        self._present = present
        self._dispatch = dispatch
        self._theatre = theatre
        self._mission: tuple[int | None, float | None] = (None, None)
        self._members: Mapping[int, object] = {}
        self._episodes: dict[int, _Episode] = {}
        self._stock: dict[object, _Stock] = {}
        self._effects: list[ModeledFlare] = []
        self._receipt: _Receipt | None = None
        self._requests = count(1)
        self._releases = count(1)
        self._radio_epoch: str | None = None

    def refresh(
        self, mission: int | None, receipt: float | None, members: Mapping[int, object]
    ) -> None:
        identity = (mission, receipt)
        if identity != self._mission:
            self._mission = identity
            self._episodes.clear()
            self._stock.clear()
            self._effects.clear()
        self._radio_epoch = self._worker.epoch if self._worker is not None else None
        for number in tuple(self._episodes):
            if number not in members or members[number] is not self._members.get(
                number
            ):
                del self._episodes[number]
        self._members = members

    def effects(self) -> tuple[ModeledFlare, ...]:
        now = self._now()
        if now is None or self._mission[0] is None:
            return ()
        self._effects[:] = [
            effect
            for effect in self._effects
            if 0 <= now - effect.t_sim <= FLARE_LIFETIME_S
        ]
        return tuple(self._effects)

    def state(self, actor: int | None) -> dict[str, object]:
        if actor is None or actor not in self._members:
            return {}
        now = self._now()
        status = self._status(actor, now).copy()
        status.update(
            search_s=SEARCH_S, wait_s=REQUEST_WAIT_S, flare_delay_s=FLARE_DELAY_S
        )
        return status

    def poll(self) -> None:
        for actor, episode in tuple(self._episodes.items()):
            if (
                episode.heard_color is not None
                and not episode.flare_applied
                and not episode.flare_notified
            ):
                state = self._status(actor, self._now())
                if (
                    state.get("episode") == episode.generation
                    and not state.get("visual")
                    and self._sighting(actor, self._now(), episode.heard_color)
                    is not None
                ):
                    episode.flare_notified = True
                    self._dispatch(actor)

    def receive(self, call: RadioRecoveryCall) -> None:
        if call.transmission[0] != self._radio_epoch:
            return
        if call.cockpit_heard and call.message.recipient == self._player():
            self._with_receipt(call, None)
        for actor in sorted(call.recipients & self._members.keys()):
            # A member already following its element lead continues to do so
            # when both actually heard the flight-level call.
            if (
                call.message.code == "rendezvous"
                and call.message.recipient == "flight"
                and actor == 4
                and 3 in call.recipients
                and self._status(actor, self._now()).get("lead") == 3
            ):
                continue
            self._with_receipt(call, actor)

    def recall_follower(self, actor: int, follower: int) -> bool:
        """Radio the speaking wingman's own position to one intended follower."""
        if (
            self._worker is None
            or actor == follower
            or actor not in self._members
            or follower not in self._members
        ):
            return False
        now = self._now()
        source = self._source(actor)
        frequency = self._worker.recovery_frequency(actor)
        if (
            now is None
            or source is None
            or frequency is None
            or not -0.5 <= now - source.t_sim <= SOURCE_MAX_AGE_S
        ):
            return False
        point = recovery_coordinates(source.x, source.z)
        if point is None:
            return False
        return self._send(
            f"{_callsign(follower)}, {_callsign(actor)}, rejoin here. {self._position_words(point)}",
            RecoveryMessage("recall", follower, 0, *point),
            actor,
            frequency,
        )

    def _with_receipt(self, call: RadioRecoveryCall, actor: int | None) -> None:
        receipt = self._receipt
        self._receipt = _Receipt(call, actor)
        try:
            self._dispatch(actor)
        finally:
            self._receipt = receipt

    def action(
        self, actor: int | None, operation: str, generation: int | None
    ) -> dict[str, object]:
        now = self._now()
        if now is None or not math.isfinite(now):
            return _NO_ACTION
        receipt = self._receipt
        if operation == "receive":
            return {"ok": self._apply_receipt(actor, receipt, now)}
        if operation == "respond":
            return {"ok": self._respond(actor, receipt, now)}
        if actor is None or actor not in self._members:
            return _NO_ACTION
        state = self._status(actor, now)
        lead = state.get("lead")
        target = lead if type(lead) is int else None
        current = state.get("episode")
        if type(current) is not int or current != generation:
            return _NO_ACTION
        if operation == "handoff":
            return {
                "ok": bool(state.get("three_visual"))
                and (
                    not state.get("established") or bool(state.get("three_established"))
                )
                and self._move(actor, "handoff", now, episode=current),
            }
        if state.get("visual") or state.get("waiting_at_point"):
            return _NO_ACTION
        episode = self._episodes.get(actor)
        if episode is None or (episode.generation, episode.lead) != (current, target):
            episode = _Episode(actor, current, target, now)
            self._episodes[actor] = episode
        if operation == "search":
            x, z = recovery_coordinates(
                state.get("expected_x"), state.get("expected_z")
            ) or (None, None)
            return {"ok": self._move(actor, "search", now, episode=current, x=x, z=z)}
        if operation == "request":
            return self._request(episode, now)
        if operation == "flare":
            return {"ok": self._request_flare(episode, now)}
        if operation == "flare_cue":
            return {"ok": self._follow_flare(episode, now)}
        if operation == "fallback":
            unanswered = (
                target == 3
                and actor == 4
                and episode.issued is not None
                and not episode.reported
                and now - episode.issued >= REQUEST_WAIT_S
            )
            return {
                "ok": unanswered and self._move(actor, "fallback", now, episode=current)
            }
        return _NO_ACTION

    def _request(self, episode: _Episode, now: float) -> dict[str, object]:
        elapsed = now - episode.started
        remaining = SEARCH_S + REQUEST_WAIT_S - elapsed
        if (
            self._worker is None
            or episode.lead is None
            or episode.issued is not None
            or elapsed < SEARCH_S
            or remaining < 0
        ):
            return _NO_ACTION
        frequency = self._worker.recovery_frequency(episode.number)
        if frequency is not None:
            if not episode.request:
                episode.request = next(self._requests)
            message = RecoveryMessage(
                "request_position",
                episode.lead,
                episode.request,
                cockpit=episode.lead == self._player(),
            )
            if self._send(
                _ask(episode, "say position"), message, episode.number, frequency
            ):
                episode.frequency, episode.issued = frequency, now
                return {"ok": True}
        if remaining > 0:
            return {"ok": False, "retry_s": min(REQUEST_RETRY_S, remaining)}
        return _NO_ACTION

    def _request_flare(self, episode: _Episode, now: float) -> bool:
        if (
            episode.lead is None
            or episode.issued is None
            or episode.frequency is None
            or now - episode.issued < FLARE_DELAY_S
            or episode.flare_requested
        ):
            return False
        message = RecoveryMessage(
            "request_flare",
            episode.lead,
            episode.request,
            cockpit=episode.lead == self._player(),
        )
        episode.flare_requested = self._send(
            _ask(episode, "signal flare"), message, episode.number, episode.frequency
        )
        return episode.flare_requested

    def _follow_flare(self, episode: _Episode, now: float) -> bool:
        if episode.heard_color is None or episode.flare_applied:
            return False
        sighting = self._sighting(episode.number, now, episode.heard_color)
        point = recovery_coordinates(*sighting) if sighting is not None else None
        if point is None:
            return False
        episode.flare_applied = self._move(
            episode.number,
            "search",
            now,
            episode=episode.generation,
            x=point[0],
            z=point[1],
        )
        return episode.flare_applied

    def _respond(self, actor: int | None, receipt: _Receipt | None, now: float) -> bool:
        if receipt is None or actor != receipt.actor:
            return False
        call = receipt.call
        message = call.message
        if message.code not in {"request_position", "request_flare"}:
            return False
        lead = self._player() if actor is None else actor
        sender = _sender_number(call.sender)
        if lead != message.recipient or sender is None or sender not in self._members:
            return False
        assert lead is not None
        source = self._source(lead)
        if source is None or not -0.5 <= now - source.t_sim <= SOURCE_MAX_AGE_S:
            return False
        point = recovery_coordinates(source.x, source.z)
        if point is None:
            return False
        if message.code == "request_flare":
            color = self._release(lead, source, sender, message.request, now)
            if color is None:
                return False
            response = RecoveryMessage("flare", sender, message.request, color=color)
            words = f"{color.capitalize()} flare."
        else:
            response = RecoveryMessage("position", sender, message.request, *point)
            words = self._position_words(point)
        return self._send(
            f"{_callsign(sender)}, {_callsign(lead)}, {words}",
            response,
            actor,
            call.frequency_hz,
        )

    def _position_words(self, point: tuple[int, int]) -> str:
        theatre = self._theatre()
        if theatre is not None:
            try:
                grid = mark_grid_words(dcs_to_snail(theatre, *point, depth=4))
            except ValueError:
                grid = None
            if grid is not None:
                return f"Position snail {grid}."
        return f"Position {point[0]}, {point[1]}."

    def _release(
        self, lead: int, source: AircraftPosition, sender: int, request: int, now: float
    ) -> str | None:
        sequence = self._mission[0]
        if (
            sequence is None
            or source.aircraft_type not in _CAPABLE
            or not math.isfinite(source.altitude_m)
            or not -1000 <= source.altitude_m <= 20_000
        ):
            return None
        stock = self._stock.setdefault(source.identity, _Stock())
        key = (sender, request)
        accepted = stock.accepted.get(key)
        if accepted is not None:
            return accepted.color
        color = stock.choose()
        if color is None:
            return None
        release = stock.accept(key, color)
        release_id = next(self._releases)
        self._effects.append(
            ModeledFlare(release_id, color, source.x, source.z, source.altitude_m, now)
        )
        try:
            self._present(
                {
                    "sequence": sequence,
                    "number": lead,
                    "goal_id": release_id,
                    "kind": "signal_flare",
                    "color": color,
                }
            )
        except (OSError, RuntimeError, ValueError):
            logger.warning(
                "Wingman signal flare presentation was not confirmed", exc_info=True
            )
        else:
            release.presentation_queued = True
        return color

    def _apply_receipt(
        self, actor: int | None, receipt: _Receipt | None, now: float
    ) -> bool:
        if actor is None or receipt is None or actor != receipt.actor:
            return False
        call = receipt.call
        message = call.message
        if call.sender == "player" and message.code == "rendezvous":
            return self._move(actor, "rendezvous", now, x=message.x, z=message.z)
        state = self._status(actor, now)
        if message.code == "recall":
            sender = (
                self._player()
                if call.sender == "player"
                else _sender_number(call.sender)
            )
            return (
                sender is not None
                and sender == state.get("lead")
                and self._move(actor, "recall", now, x=message.x, z=message.z)
            )
        episode = self._episodes.get(actor)
        if (
            episode is None
            or state.get("episode") != episode.generation
            or state.get("visual")
            or episode.request != message.request
            or episode.frequency is None
            or abs(episode.frequency - call.frequency_hz) > RADIO_MATCH_HZ
            or (
                self._player()
                if call.sender == "petrovich"
                else _sender_number(call.sender)
            )
            != episode.lead
        ):
            return False
        if message.code == "position" and not episode.reported:
            episode.reported = self._move(
                actor,
                "search",
                now,
                episode=episode.generation,
                x=message.x,
                z=message.z,
            )
            if episode.reported and episode.lead is not None:
                self._send(
                    f"{_callsign(episode.lead)}, {_callsign(actor)}, copy position.",
                    RecoveryMessage(
                        "copy",
                        episode.lead,
                        episode.request,
                        cockpit=episode.lead == self._player(),
                    ),
                    actor,
                    call.frequency_hz,
                )
            return episode.reported
        if (
            message.code == "flare"
            and episode.flare_requested
            and episode.heard_color is None
        ):
            episode.heard_color = message.color
            return True
        return False

    def _send(
        self, speech: str, message: RecoveryMessage, actor: int | None, frequency: int
    ) -> bool:
        return self._worker is not None and self._worker.transmit_recovery(
            speech, message, actor=actor, petrovich=actor is None, expected_hz=frequency
        )


def _ask(episode: _Episode, words: str) -> str:
    assert episode.lead is not None
    return f"{_callsign(episode.lead)}, {_callsign(episode.number)}, {words}."


def _sender_number(sender: str) -> int | None:
    suffix = sender.removeprefix("wingman-")
    return (
        int(suffix)
        if suffix != sender
        and 1 <= len(suffix) <= 2
        and suffix.isascii()
        and suffix.isdecimal()
        else None
    )


def recovery_coordinates(x: object, z: object) -> tuple[int, int] | None:
    if (
        isinstance(x, (int, float))
        and not isinstance(x, bool)
        and isinstance(z, (int, float))
        and not isinstance(z, bool)
        and max(abs(x), abs(z)) <= 2_000_000
        and math.isfinite(x)
        and math.isfinite(z)
    ):
        return round(x), round(z)
    return None
