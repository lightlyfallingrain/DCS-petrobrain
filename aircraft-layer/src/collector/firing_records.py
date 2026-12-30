"""Player-bubble firing lifecycle over the firing Hook's loopback UDP channel.

A mission poll carries semicolon-separated observations. S entries contain the
sequence, start time, initiator ID/class/x/y, target ID/class/x/y, and a hex
weapon name. E and H entries carry the sequence and end/hit time. Empty
fields represent unknowns. A complete poll advances outcome settlement.

A final record is retained until acknowledged. A false hit flag means no
correlated hit was observed.
"""

import math
from collections import OrderedDict, defaultdict
from dataclasses import asdict, dataclass
from heapq import heappop, heappush
from itertools import islice
from threading import Lock
from uuid import uuid4

OUTCOME_GRACE_S = 10.0
PAGE_SIZE = 128
MAX_WIRE_CHARS = 8000
CLASSES = {"aircraft", "ship", "infantry", "AAA", "SAM", "armor", "ground"}


@dataclass(slots=True)
class FiringRecord:
    initiator: int
    initiator_position: dict[str, float] | None
    initiator_class: str | None
    target: int | None
    target_position: dict[str, float] | None
    target_class: str | None
    start_time: float
    weapon: str | None
    end_time: float | None = None
    hit: bool = False
    ack: str | None = None


def _number(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("nonfinite firing record field")
    return result


def _id(value: str) -> int:
    result = int(value)
    if not 0 <= result <= 2**53 - 1:
        raise ValueError("invalid firing record ID")
    return result


def _point(x: str, y: str) -> dict[str, float] | None:
    if x == y == "":
        return None
    return {"x": _number(x), "y": _number(y)}


def _class(value: str) -> str | None:
    if not value:
        return None
    if value not in CLASSES:
        raise ValueError("invalid DCS class")
    return value


def _parse_start(t: float, fields: list[str]) -> FiringRecord:
    initiator, source_class, x, y, target, target_class, tx, ty, weapon = fields
    if len(weapon) > 256:
        raise ValueError("weapon name too long")
    return FiringRecord(
        initiator=_id(initiator),
        initiator_position=_point(x, y),
        initiator_class=_class(source_class),
        target=_id(target) if target else None,
        target_position=_point(tx, ty),
        target_class=_class(target_class),
        start_time=t,
        weapon=bytes.fromhex(weapon).decode("utf-8", errors="replace")
        if weapon
        else None,
    )


class FiringRecords:
    def __init__(self) -> None:
        self._lock = Lock()
        self._mission: str | None = None
        self._retired_missions: set[str] = set()
        self._records: dict[int, FiringRecord] = {}
        self._final: dict[str, int] = {}
        self._pending: OrderedDict[int, None] = OrderedDict()
        self._outcome_deadlines: list[tuple[float, int]] = []

    def ingest(
        self, payload: str, now: float, mission: str, *, poll_complete: bool = True
    ) -> None:
        if len(payload) > MAX_WIRE_CHARS or not math.isfinite(now) or now < 0:
            return

        changes: list[tuple[str, int, float, FiringRecord | None]] = []
        for line in payload.split(";") if payload else ():
            try:
                kind, raw_seq, raw_t, *fields = line.split(":")
                seq = _id(raw_seq)
                t = _number(raw_t)
                if kind == "S":
                    changes.append((kind, seq, t, _parse_start(t, fields)))
                elif kind in {"E", "H"} and not fields:
                    changes.append((kind, seq, t, None))
            except ValueError:
                continue

        with self._lock:
            # Mission IDs change at simulation start. A delayed poll cannot reopen one.
            if mission in self._retired_missions:
                return
            if self._mission != mission:
                if self._mission is not None:
                    self._retired_missions.add(self._mission)
                self._records.clear()
                self._final.clear()
                self._pending.clear()
                self._outcome_deadlines.clear()
                self._mission = mission
            for kind, seq, t, start in changes:
                if start is not None:
                    if seq not in self._records:
                        self._records[seq] = start
                        self._pending[seq] = None
                    continue
                record = self._records.get(seq)
                if record is None or record.ack is not None or t < record.start_time:
                    continue
                if kind == "E" and record.end_time is None:
                    record.end_time = t
                    heappush(self._outcome_deadlines, (t + OUTCOME_GRACE_S, seq))
                elif kind == "H" and (
                    record.end_time is None or t <= record.end_time + OUTCOME_GRACE_S
                ):
                    record.hit = True
            if not poll_complete:
                return
            while self._outcome_deadlines and self._outcome_deadlines[0][0] < now:
                _, seq = heappop(self._outcome_deadlines)
                record = self._records[seq]
                record.ack = uuid4().hex
                del self._pending[seq]
                self._final[record.ack] = seq

    def available(self) -> bool:
        with self._lock:
            return bool(self._records)

    def snapshot(self) -> dict[int, list[dict[str, object]]]:
        with self._lock:
            result: dict[int, list[dict[str, object]]] = defaultdict(list)
            # Leave room for pending observations even under a sustained final backlog.
            final_count = min(len(self._final), PAGE_SIZE - bool(self._pending))
            for seq in islice(self._final.values(), final_count):
                record = self._records[seq]
                result[record.initiator].append(asdict(record))
            # Pending entries have no ACK, so rotate them across bounded reads.
            pending_count = min(len(self._pending), PAGE_SIZE - final_count)
            for _ in range(pending_count):
                seq = next(iter(self._pending))
                self._pending.move_to_end(seq)
                record = self._records[seq]
                result[record.initiator].append(asdict(record))
            return dict(result)

    def acknowledge(self, tokens: list[str]) -> None:
        with self._lock:
            for token in tokens:
                seq = self._final.pop(token, None)
                if seq is not None:
                    del self._records[seq]
