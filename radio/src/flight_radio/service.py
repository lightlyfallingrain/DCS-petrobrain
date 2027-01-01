"""Route speech and opaque data between simulated radio participants."""

from __future__ import annotations

import json
import logging
from collections import OrderedDict, deque
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock
from time import monotonic
from typing import IO, NotRequired, TypedDict
from uuid import uuid4

logger = logging.getLogger(__name__)
MATCH_HZ = 1_000
MEMBER_LEASE_S = 15
RECALL_ENTRIES = 128


Transmission = TypedDict(
    "Transmission",
    {
        "seq": int,
        "from": str,
        "speech": str,
        "data": dict[str, object],
        "frequency_hz": int | None,
        "correlation_id": NotRequired[str],
        "sender_host": NotRequired[str],
        "wingman_recovery_cockpit_heard": NotRequired[bool],
    },
)


class _Recall(TypedDict):
    seq: int
    sender: str
    host: str | None
    speech: str


@dataclass(frozen=True)
class PlayerRadio:
    transmit_hz: int | None = None
    receive_hz: int | None = None
    awaiting_mission: tuple[int, float] | None = None


@dataclass(frozen=True)
class _Registration:
    expires: float
    members: dict[str, tuple[int, ...]]
    # The current mission sequence and its authored R-863 channel 0 frequency.
    startup: tuple[tuple[int, float], int] | None


def _transmit_frequency(
    frequencies: tuple[int, ...], expected_hz: int | None
) -> int | None:
    if expected_hz is None:
        return frequencies[0] if frequencies else None
    return next((hz for hz in frequencies if abs(hz - expected_hz) <= MATCH_HZ), None)


class Radio:
    def __init__(
        self,
        read_cockpit: Callable[[], PlayerRadio],
        speak: Callable[[str, int, str | None], bool],
        transmission_log: IO[str] | None = None,
        *,
        speak_petrovich: Callable[[str, int, str | None], bool] | None = None,
    ) -> None:
        self._read_cockpit = read_cockpit
        self._speak = speak
        self._speak_petrovich = speak_petrovich
        self._transmission_log = transmission_log
        self._lock = Lock()
        self._cockpit_lock = Lock()
        self._members: dict[str, _Registration] = {}
        self._seq = 0
        self._epoch = uuid4().hex
        self._recall: OrderedDict[tuple[int, str, str | None], _Recall] = OrderedDict()
        self._ring: deque[tuple[Transmission, dict[str, list[str]]]] = deque(maxlen=128)

    def register(
        self,
        host: str,
        members: Mapping[str, int | tuple[int, ...]],
        *,
        startup: tuple[tuple[int, float], int] | None = None,
    ) -> None:
        with self._lock:
            self._expire()
            if members or startup is not None:
                if host not in self._members and len(self._members) >= 64:
                    raise ValueError("too many radio hosts")
                self._members[host] = _Registration(
                    monotonic() + MEMBER_LEASE_S,
                    {
                        member: (hz,) if isinstance(hz, int) else hz
                        for member, hz in members.items()
                    },
                    startup,
                )
            else:
                self._members.pop(host, None)

    def _expire(self) -> None:
        now = monotonic()
        for host, registration in tuple(self._members.items()):
            if registration.expires <= now:
                del self._members[host]

    @contextmanager
    def _routing(self) -> Iterator[PlayerRadio]:
        # Serialize reading and using the snapshot without holding the membership
        # lock during aircraft-layer I/O.
        with self._cockpit_lock:
            player = self._read_cockpit()
            with self._lock:
                self._expire()
                if player.awaiting_mission is not None:
                    presets = {
                        offer[1]
                        for registration in self._members.values()
                        if (offer := registration.startup) is not None
                        and offer[0] == player.awaiting_mission
                    }
                    if len(presets) == 1:
                        player = PlayerRadio(transmit_hz=presets.pop())
                yield player

    def _latest_recall(
        self, frequency_hz: int | None, data: dict[str, object], host: str | None
    ) -> tuple[_Recall, int] | None:
        after = data.get("after")
        if (
            frequency_hz is None
            or data.get("epoch") != self._epoch
            or type(after) is not int
            or after < 0
        ):
            return None
        sender = None
        if "addressee" in data:
            address = data["addressee"]
            if type(address) is not int or not 1 <= address <= 16 or host is None:
                return None
            sender = f"wingman-{address}"
        # Entries are newest-last even when a sender transmits again.
        for key in reversed(self._recall):
            hz, member, owner = key
            if sender is not None and (member != sender or owner != host):
                continue
            if abs(hz - frequency_hz) > MATCH_HZ:
                continue
            entry = self._recall[key]
            if entry["seq"] <= after:
                return None
            if entry["sender"] == "petrovich":
                return entry, frequency_hz
            owner = entry["host"]
            members = self._members.get(owner) if owner is not None else None
            member_hz = _transmit_frequency(
                members.members.get(entry["sender"], ()) if members else (),
                frequency_hz,
            )
            if member_hz is not None:
                return entry, member_hz
            return None
        return None

    def transmit(
        self,
        sender: str,
        speech: str,
        data: dict[str, object],
        host: str | None,
        correlation_id: str | None = None,
        expected_frequency_hz: int | None = None,
    ) -> dict[str, object]:
        recall = sender == "player" and data.get("command") == "radio_say_again"
        cockpit = sender in {"player", "petrovich"}
        with self._routing() as player:
            frequency_hz = player.transmit_hz if cockpit else None
            if (
                cockpit
                and data.get("kind") == "wingman_recovery"
                and expected_frequency_hz is not None
                and (
                    frequency_hz is None
                    or abs(frequency_hz - expected_frequency_hz) > MATCH_HZ
                )
            ):
                frequency_hz = None
            if recall:
                replay = self._latest_recall(frequency_hz, data, host)
                if replay is None:
                    return {
                        "seq": self._seq,
                        "frequency_hz": None,
                        "recipients": [],
                        "playback_queued": False,
                    }
                entry, frequency_hz = replay
                sender, host, speech = entry["sender"], entry["host"], entry["speech"]
                data = {"kind": "repeat"}
                correlation_id = None
            elif not cockpit:
                if host is not None and host in self._members:
                    frequency_hz = _transmit_frequency(
                        self._members[host].members.get(sender, ()),
                        expected_frequency_hz,
                    )
                elif host is None:
                    candidates = [
                        (owner, registration.members[sender])
                        for owner, registration in self._members.items()
                        if sender in registration.members
                    ]
                    if len(candidates) == 1:
                        host, frequencies = candidates[0]
                        frequency_hz = _transmit_frequency(
                            frequencies, expected_frequency_hz
                        )

            audiences: dict[str, list[str]] = {}
            if frequency_hz is not None:
                for owner, registration in self._members.items():
                    matches = [
                        member
                        for member, frequencies in registration.members.items()
                        if (host, sender) != (owner, member)
                        and _transmit_frequency(frequencies, frequency_hz) is not None
                    ]
                    if matches:
                        audiences[owner] = matches

            epoch = self._epoch
            self._seq += 1
            row: Transmission = {
                "seq": self._seq,
                "from": sender,
                "speech": speech,
                "data": data,
                "frequency_hz": frequency_hz,
            }
            if (
                not recall
                and frequency_hz is not None
                and sender != "player"
                and data.get("callsign_only") is not True
            ):
                key = frequency_hz, sender, host
                self._recall[key] = {
                    "seq": self._seq,
                    "sender": sender,
                    "host": host,
                    "speech": speech,
                }
                self._recall.move_to_end(key)
                if len(self._recall) > RECALL_ENTRIES:
                    self._recall.popitem(last=False)
            if host is not None and sender != "player" and frequency_hz is not None:
                row["sender_host"] = host
            if sender == "petrovich" and correlation_id is not None:
                row["correlation_id"] = correlation_id
            player_hears = (
                sender != "player"
                and frequency_hz is not None
                and player.receive_hz is not None
                and abs(player.receive_hz - frequency_hz) <= MATCH_HZ
            )
            # A request to flight lead can be received even if no wingmen share
            # this frequency. Only the transmitting flight can see its receipt.
            if (
                player_hears
                and host is not None
                and host in self._members
                and not cockpit
                and data.get("kind") == "wingman_recovery"
                and data.get("cockpit") is True
            ):
                row["wingman_recovery_cockpit_heard"] = True
                audiences.setdefault(host, [])
            recipients = [
                member for matches in audiences.values() for member in matches
            ]
            if audiences:
                self._ring.append((row, audiences))
            try:
                print(f"Radio #{self._seq} {sender!a}: {speech!a}", flush=True)
            except OSError:
                logger.exception("radio stdout write failed")

            if self._transmission_log is not None:
                audit = json.dumps({**row, "recipients": audiences}, ensure_ascii=True)
                try:
                    self._transmission_log.write(audit + "\n")
                    self._transmission_log.flush()
                except OSError:
                    logger.exception("radio transmission log write failed")

        speak = self._speak_petrovich if sender == "petrovich" else self._speak
        playback_queued = (
            player_hears
            and speak is not None
            and frequency_hz is not None
            and speak(speech, frequency_hz, correlation_id)
        )
        return {
            "epoch": epoch,
            "seq": row["seq"],
            "frequency_hz": frequency_hz,
            "recipients": recipients,
            "playback_queued": playback_queued,
        }

    def receive(self, host: str, after: int, epoch: str | None) -> dict[str, object]:
        with self._lock:
            if epoch is not None and epoch != self._epoch:
                after = 0
            return {
                "epoch": self._epoch,
                "seq": self._seq,
                "transmissions": [
                    {
                        **(
                            row
                            if (
                                "wingman_recovery_cockpit_heard" not in row
                                or row.get("sender_host") == host
                            )
                            else {
                                key: value
                                for key, value in row.items()
                                if key != "wingman_recovery_cockpit_heard"
                            }
                        ),
                        "recipients": audiences[host],
                    }
                    for row, audiences in self._ring
                    if row["seq"] > after and host in audiences
                ],
            }

    def state(self) -> dict[str, object]:
        with self._routing() as player:
            return {
                "epoch": self._epoch,
                "seq": self._seq,
                "members": {
                    host: {
                        member: frequencies[0] if len(frequencies) == 1 else frequencies
                        for member, frequencies in registration.members.items()
                    }
                    for host, registration in self._members.items()
                    if registration.members
                },
                "player": {
                    "frequencies_hz": []
                    if player.transmit_hz is None
                    else [player.transmit_hz],
                    "receive_hz": player.receive_hz,
                },
            }
