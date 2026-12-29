"""Route speech and opaque data between simulated radio participants."""

from __future__ import annotations

import json
import logging
from collections import deque
from collections.abc import Callable
from threading import Lock
from time import monotonic
from typing import IO, NotRequired, TypedDict
from uuid import uuid4

logger = logging.getLogger(__name__)
MATCH_HZ = 1_000
MEMBER_LEASE_S = 15


Transmission = TypedDict(
    "Transmission",
    {
        "seq": int,
        "from": str,
        "speech": str,
        "data": dict[str, object],
        "frequency_hz": int | None,
        "correlation_id": NotRequired[str],
    },
)


class Radio:
    def __init__(
        self,
        player_frequency: Callable[[], int | None],
        speak: Callable[[str, int, str | None], bool],
        transmission_log: IO[str] | None = None,
        *,
        speak_petrovich: Callable[[str, int, str | None], bool] | None = None,
    ) -> None:
        self._player_frequency = player_frequency
        self._speak = speak
        self._speak_petrovich = speak_petrovich
        self._transmission_log = transmission_log
        self._lock = Lock()
        self._members: dict[str, tuple[float, dict[str, int]]] = {}
        self._seq = 0
        self._epoch = uuid4().hex
        self._ring: deque[tuple[Transmission, dict[str, list[str]]]] = deque(maxlen=128)

    def register(self, host: str, members: dict[str, int]) -> None:
        with self._lock:
            self._expire()
            if members:
                if host not in self._members and len(self._members) >= 64:
                    raise ValueError("too many radio hosts")
                self._members[host] = (monotonic() + MEMBER_LEASE_S, members)
            else:
                self._members.pop(host, None)

    def _expire(self) -> None:
        now = monotonic()
        for host, (expires, _) in tuple(self._members.items()):
            if expires <= now:
                del self._members[host]

    def transmit(
        self,
        sender: str,
        speech: str,
        data: dict[str, object],
        host: str | None,
        correlation_id: str | None = None,
        expected_frequency_hz: int | None = None,
    ) -> dict[str, object]:
        cockpit = sender in {"player", "petrovich"}
        player_hz = self._player_frequency() if cockpit else None
        with self._lock:
            self._expire()
            frequency_hz = player_hz
            if not cockpit:
                if host is not None and host in self._members:
                    frequency_hz = self._members[host][1].get(sender)
                elif host is None:
                    candidates = [
                        (owner, members[sender])
                        for owner, (_, members) in self._members.items()
                        if sender in members
                    ]
                    if len(candidates) == 1:
                        host, frequency_hz = candidates[0]
                if (
                    expected_frequency_hz is not None
                    and frequency_hz is not None
                    and abs(frequency_hz - expected_frequency_hz) > MATCH_HZ
                ):
                    frequency_hz = None

            audiences: dict[str, list[str]] = {}
            if frequency_hz is not None:
                for owner, (_, members) in self._members.items():
                    matches = [
                        member
                        for member, hz in members.items()
                        if (host, sender) != (owner, member)
                        and abs(hz - frequency_hz) <= MATCH_HZ
                    ]
                    if matches:
                        audiences[owner] = matches

            self._seq += 1
            row: Transmission = {
                "seq": self._seq,
                "from": sender,
                "speech": speech,
                "data": data,
                "frequency_hz": frequency_hz,
            }
            if sender == "petrovich" and correlation_id is not None:
                row["correlation_id"] = correlation_id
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
            sender != "player"
            and speak is not None
            and frequency_hz is not None
            and speak(speech, frequency_hz, correlation_id)
        )
        return {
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
                    {**row, "recipients": audiences[host]}
                    for row, audiences in self._ring
                    if row["seq"] > after and host in audiences
                ],
            }

    def state(self) -> dict[str, object]:
        with self._lock:
            self._expire()
            return {
                "epoch": self._epoch,
                "seq": self._seq,
                "members": {
                    host: members for host, (_, members) in self._members.items()
                },
            }
