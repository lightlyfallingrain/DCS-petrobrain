"""Synchronize DCS Gazelle seats and Windows button observations."""

from __future__ import annotations

import logging
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from collector.gazelle_bindings import (
    SavedButton,
    Seat,
    load_buttons,
    valid_profile,
)
from collector.gazelle_windows import Device
from schema.ptt import GAZELLE_TYPES, GazellePttSample

logger = logging.getLogger(__name__)

SEAT_TIMEOUT_S = 0.75
_POLL_TIMEOUT_S = 0.20
_POLL_INTERVAL_S = 0.025
_DISCOVERY_INTERVAL_S = 2.0


@dataclass(frozen=True)
class SeatContext:
    aircraft: str
    seat: Seat
    profile: str | None


@dataclass(frozen=True)
class _SeatObservation:
    context: SeatContext
    model_time: float
    receipt: float
    monotonic: float


@dataclass(frozen=True)
class _ButtonObservation:
    intercom: bool
    radio: bool
    monotonic: float


class GazelleState:
    """One current seat, with button results valid only for its generation."""

    def __init__(
        self,
        *,
        monotonic: Callable[[], float] = time.monotonic,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._lock = threading.Lock()
        self._seat: _SeatObservation | None = None
        self._buttons: _ButtonObservation | None = None
        self._generation = 0
        self._capture_counter = 0
        self._capture_session = uuid4().hex
        self._monotonic = monotonic
        self._clock = clock

    def _reset(self) -> None:
        self._seat = None
        self._buttons = None
        self._generation += 1
        self._capture_counter += 1

    def clear(self) -> None:
        with self._lock:
            self._reset()

    def observe(
        self, aircraft: object, seat: object, profile: object, model_time: object
    ) -> bool:
        if (
            not isinstance(aircraft, str)
            or aircraft not in GAZELLE_TYPES
            or type(seat) is not int
            or seat not in (0, 1)
            or isinstance(model_time, bool)
            or not isinstance(model_time, (int, float))
            or not -sys.float_info.max <= model_time <= sys.float_info.max
        ):
            self.clear()
            return False
        station: Seat = 0 if seat == 0 else 1
        context = SeatContext(
            aircraft,
            station,
            profile if isinstance(profile, str) and valid_profile(profile) else None,
        )
        with self._lock:
            now = self._monotonic()
            self._expire(now)
            if self._seat is None or self._seat.context != context:
                self._reset()
            self._seat = _SeatObservation(
                context, float(model_time), self._clock(), now
            )
        return True

    def _expire(self, now: float) -> None:
        if self._seat is not None and now - self._seat.monotonic >= SEAT_TIMEOUT_S:
            self._reset()
        if self._buttons is not None and (
            now - self._buttons.monotonic >= _POLL_TIMEOUT_S
        ):
            self._buttons = None
            self._generation += 1
            self._capture_counter += 1

    def current(self) -> tuple[SeatContext, int] | None:
        with self._lock:
            self._expire(self._monotonic())
            if self._seat is None:
                return None
            return self._seat.context, self._generation

    def publish(
        self,
        generation: int,
        sampled: float,
        *,
        intercom: bool = False,
        radio: bool = False,
        continuity_changed: bool = False,
    ) -> None:
        with self._lock:
            now = self._monotonic()
            self._expire(now)
            if (
                self._seat is None
                or self._generation != generation
                or now - sampled >= _POLL_TIMEOUT_S
            ):
                return
            if continuity_changed:
                self._capture_counter += 1
            self._buttons = _ButtonObservation(intercom, radio, sampled)

    def latest(self) -> GazellePttSample | None:
        with self._lock:
            self._expire(self._monotonic())
            seat = self._seat
            if seat is None:
                return None
            buttons = self._buttons
            return GazellePttSample(
                seat.model_time,
                seat.receipt,
                seat.context.seat,
                buttons is not None and buttons.intercom,
                buttons is not None and buttons.radio,
                f"{self._capture_session}:{self._capture_counter}",
            )


class GazelleInput(Protocol):
    def focused(self) -> bool: ...
    def devices(
        self, known_live: frozenset[int] = frozenset()
    ) -> tuple[Device, ...]: ...
    def buttons(self, device: Device) -> int | None: ...


@dataclass(frozen=True)
class _Mapping:
    saved: SavedButton
    device: Device


def _map_buttons(
    bindings: tuple[SavedButton, ...], devices: tuple[Device, ...]
) -> tuple[_Mapping, ...]:
    counts = Counter(device.label for device in devices)
    unique = {device.label: device for device in devices if counts[device.label] == 1}
    return tuple(
        _Mapping(binding, device)
        for binding in bindings
        if (device := unique.get(binding.label)) is not None
        and binding.button <= device.button_count
    )


class GazellePoller:
    """One worker owns bindings and polls each mapped WinMM slot once per tick."""

    def __init__(
        self,
        state: GazelleState,
        hardware: GazelleInput,
        known_folder: Callable[[], Path | None],
        override: Path | None = None,
        *,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._state = state
        self._hardware = hardware
        self._known_folder = known_folder
        self._override = override
        self._monotonic = monotonic
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._current: tuple[SeatContext, int] | None = None
        self._cached: dict[Seat, tuple[SavedButton, ...]] = {}
        self._cached_profile: str | None = None
        self._mappings: tuple[_Mapping, ...] = ()
        self._armed: set[_Mapping] = set()
        self._pressed: set[_Mapping] = set()
        self._present: set[_Mapping] = set()
        self._discover_at = 0.0
        self._status: tuple[int, int] | None = None
        self._focused = False

    def open(self) -> None:
        self._thread.start()

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=1)

    def _load(self, context: SeatContext) -> tuple[SavedButton, ...]:
        profile = context.profile if self._override is None else None
        if self._cached_profile != profile:
            self._cached.clear()
            self._cached_profile = profile
        if context.seat not in self._cached:
            root = self._override
            if root is None and profile is not None:
                try:
                    folder = self._known_folder()
                    if folder is not None:
                        folder = folder.resolve(strict=True)
                        candidate = (folder / profile).resolve(strict=True)
                        if candidate.is_relative_to(folder):
                            root = candidate
                except (OSError, RuntimeError):
                    pass
            self._cached[context.seat] = (
                load_buttons(root, context.seat) if root is not None else ()
            )
        return self._cached[context.seat]

    def _run(self) -> None:
        while not self._stop.is_set():
            self.poll()
            self._stop.wait(_POLL_INTERVAL_S)

    def poll(self) -> None:
        current = self._state.current()
        if current != self._current:
            self._current = current
            self._mappings = ()
            self._armed.clear()
            self._pressed.clear()
            self._present.clear()
            self._discover_at = 0.0
            self._status = None
            self._focused = False
        if current is None:
            return

        context, generation = current
        started = self._monotonic()
        if not self._hardware.focused():
            self._state.publish(generation, started, continuity_changed=self._focused)
            self._focused = False
            self._armed.clear()
            self._pressed.clear()
            self._present.clear()
            self._discover_at = 0.0
            return

        bindings = self._load(context)
        if started >= self._discover_at:
            self._mappings = (
                _map_buttons(bindings, self._hardware.devices()) if bindings else ()
            )
            self._discover_at = self._monotonic() + _DISCOVERY_INTERVAL_S
            status = (len(self._mappings), len(bindings))
            if status != self._status:
                self._status = status
                if status[0] == 0 or status[0] < status[1]:
                    logger.warning(
                        "Gazelle seat %d has %d usable joystick PTT assignments "
                        "from %d saved plain buttons",
                        context.seat,
                        *status,
                    )
        sampled = self._monotonic()
        devices = {mapping.device for mapping in self._mappings}
        masks = {device: self._hardware.buttons(device) for device in devices}
        present = {
            mapping for mapping in self._mappings if masks[mapping.device] is not None
        }
        if len(present) != len(self._mappings):
            self._discover_at = min(self._discover_at, sampled + 0.1)
        raw_pressed = {
            mapping
            for mapping in present
            if (mask := masks[mapping.device]) is not None
            and mask & (1 << (mapping.saved.button - 1))
        }
        self._armed.intersection_update(present)
        self._armed.update(present - raw_pressed)
        pressed = raw_pressed & self._armed
        if pressed - self._pressed:
            # At the start of a press, discover any new same-name device
            # without polling slots that have already supplied this sample.
            known_live = frozenset(
                device.slot for device in devices if masks[device] is not None
            )
            verified = set(_map_buttons(bindings, self._hardware.devices(known_live)))
            if not present <= verified:
                self._discover_at = sampled
                present.intersection_update(verified)
                raw_pressed.intersection_update(present)
                pressed.intersection_update(present)
                self._armed.intersection_update(present)
        # A release still has an audio tail. Device loss must invalidate
        # continuity even after the buttons have returned to neutral.
        interrupted = not self._present <= present
        channels = {mapping.saved.channel for mapping in pressed}
        physical_channels = {mapping.saved.channel for mapping in raw_pressed}
        previous = {mapping.saved.channel for mapping in self._pressed}
        if len(physical_channels) > 1 or (
            channels and previous and channels != previous
        ):
            interrupted = True
            self._armed.difference_update(raw_pressed)
            pressed.clear()
            channels.clear()
        self._focused = self._hardware.focused()
        if not self._focused:
            interrupted = True
            self._armed.clear()
            pressed.clear()
            channels.clear()
            present.clear()
        self._pressed = pressed
        self._present = present
        self._state.publish(
            generation,
            sampled,
            intercom="ics" in channels,
            radio="radio" in channels,
            # A second press may occur entirely inside the first clip's
            # release tail. Each press needs its own continuity ID.
            continuity_changed=interrupted or (bool(channels) and not previous),
        )
