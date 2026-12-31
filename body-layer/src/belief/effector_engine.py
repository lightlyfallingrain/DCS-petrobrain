"""Execute queued cockpit switch tables and single-switch requests once per poll.

A table takes one cockpit snapshot on its first row that needs readback,
then another after each wait. If readback times out, only confirmed
absolute switches can write without a reading. Registered blind-write
switches bypass readback entirely.

Successful writes are shared across the table queue and single-switch
requests. A write this poll can supersede an earlier snapshot of the
same arg. If a switch write fails, any later request to that switch waits
until the next poll. The engine reports completed-row speech once per
poll, including switches already found in the requested position.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from itertools import pairwise
from typing import Final, Literal

import tuning
from aircraft_client import AircraftLayerClient, AircraftLayerError
from belief.effector_registry import EffectorDef
from belief.effector_sequences import (
    EffectorTable,
    EffectorTrigger,
    Row,
    SwitchRow,
    WaitRow,
)

logger = logging.getLogger(__name__)

__all__ = ["EffectorTrigger"]

#: Minimum seconds between writes within one table, overridable with `step_delay_s`.
#: Allows the DCS switch animation to settle before the next write.
EFFECTOR_SEQUENCE_STEP_DELAY_S: Final[float] = tuning.real(
    "belief.effector_engine.EFFECTOR_SEQUENCE_STEP_DELAY_S",
    1.0,
    lo=0.5,
    hi=5.0,
    status="derived",
)

#: Maximum simulated seconds to wait for one-shot cockpit readback
#: before treating the switch position as unknown.
EFFECTOR_CONDITION_READBACK_WAIT_S: Final[float] = tuning.real(
    "belief.effector_engine.EFFECTOR_CONDITION_READBACK_WAIT_S",
    5.0,
    lo=1.0,
    hi=30.0,
    status="derived",
)

#: Half the smallest gap between an effector's named values, used when
#: there are fewer than two distinct values to compute a real gap from
#: (never happens for any shipped effector -- every one has at least an
#: on/off or armed/safe pair -- but `EffectorDef.values` is not typed to
#: forbid it). Matches the pre-existing two-position switch threshold
#: (`_SWITCH_ON_THRESHOLD` in aircraft-layer's `schema.cockpit_switch`).
_FALLBACK_HALF_GAP: Final[float] = 0.5


def _half_gap(values: Mapping[str, float]) -> float:
    """Half the smallest gap between an effector's distinct named raw
    values. `_FALLBACK_HALF_GAP` when
    there are fewer than two distinct values to take a gap between."""
    distinct = sorted(set(values.values()))
    if len(distinct) < 2:
        return _FALLBACK_HALF_GAP
    return min(b - a for a, b in pairwise(distinct)) / 2.0


def _speak_text(text: str) -> str:
    """Capitalise the first character and add terminal punctuation."""
    if not text:
        return text
    text = text[0].upper() + text[1:]
    if text[-1] not in ".!?":
        text += "."
    return text


def _matches(effector_def: EffectorDef, raw: float, value_name: str) -> bool:
    """`True` iff the observed raw value `raw` is within half the
    smallest inter-value gap of the named value `value_name`'s own raw
    number."""
    target = effector_def.values[value_name]
    return abs(raw - target) < _half_gap(effector_def.values)


def observed_switch_position(effector: EffectorDef, raw: float) -> str | None:
    """Resolve an observed value, using declaration order for aliases."""
    return next(
        (name for name in effector.values if _matches(effector, raw, name)), None
    )


@dataclass(frozen=True, slots=True)
class _RunCursor:
    """Progress through one effector table.
    Replaced wholesale, never mutated -- same discipline as
    `GuidanceUnitState`.

    `snapshot`/`snapshot_sim` are the one-shot read taken
    at run start and re-taken after each `WaitRow`; `snapshot is None`
    means "a read is owed before the next row can be evaluated".
    `read_first_attempt_sim` latches the sim time of the *first* failed
    read attempt this snapshot cycle, so the run knows how long it has
    been waiting without a second field -- cleared whenever a read
    succeeds or the snapshot is reset by a `WaitRow`."""

    row_index: int
    next_due_sim: float
    snapshot: Mapping[str, float] | None = None
    snapshot_sim: float | None = None
    read_first_attempt_sim: float | None = None


@dataclass(frozen=True, slots=True)
class _AdHocEffectorCursor:
    """One rule-originated single-target write, keyed by a
    caller-minted request id in `EffectorRunState.ad_hoc_runs` --
    mirrors `_RunCursor`'s own read/write progress fields, minus
    `row_index` (there is exactly one target, never a sequence of
    rows). `status` is introspection only -- `advance` sets it, nothing
    branches on it; `"succeeded"` is never actually observed on a
    *stored* cursor, since a successful run is removed from `ad_hoc_runs`
    rather than kept with that status, but it is part of the same closed
    vocabulary."""

    effector: str
    value: str
    says: str | None
    next_due_sim: float
    status: Literal["pending", "succeeded", "failed_write", "failed_no_readback"] = (
        "pending"
    )
    snapshot: Mapping[str, float] | None = None
    snapshot_sim: float | None = None
    read_first_attempt_sim: float | None = None


@dataclass(frozen=True, slots=True)
class _TableRun:
    """One queued Lua-built table and its progress. Only the queue head's
    cursor moves; the others wait their turn."""

    table: EffectorTable
    cursor: _RunCursor


@dataclass(frozen=True, slots=True)
class EffectorRunState:
    """Pending work and per-mission cockpit write history.

    `table_queue` is FIFO. `fired` holds undelivered events in firing order,
    with one entry per call. `assumed_writes` records successful writes by
    arg as (raw value, sim time). `spoken` holds only the latest poll's lines.
    """

    commanded_values: Mapping[str, str] = field(default_factory=dict)
    assumed_writes: Mapping[int, tuple[float, float]] = field(default_factory=dict)
    spoken: tuple[str, ...] = ()
    ad_hoc_runs: Mapping[str, _AdHocEffectorCursor] = field(default_factory=dict)
    table_queue: tuple[_TableRun, ...] = ()
    fired: tuple[EffectorTrigger, ...] = ()


def fire_trigger(state: EffectorRunState, trigger: EffectorTrigger) -> EffectorRunState:
    """Record a trigger for rule dispatch during the next drain."""
    return replace(state, fired=(*state.fired, trigger))


def has_pending_trigger(state: EffectorRunState, trigger: EffectorTrigger) -> bool:
    """Check undelivered firings and matching work anywhere in the queue."""
    return trigger in state.fired or any(
        run.table.origin is trigger for run in state.table_queue
    )


def drain_fired(
    state: EffectorRunState,
) -> tuple[EffectorRunState, tuple[EffectorTrigger, ...]]:
    """Every trigger fired since the last drain, in firing order, and the
    state with `fired` emptied. `body.py` calls this once per poll,
    before `advance`, to run the rules bound to each."""
    return replace(state, fired=()), state.fired


def enqueue_table(
    state: EffectorRunState, table: EffectorTable, now_sim: float
) -> EffectorRunState:
    """Appends a Lua-built table to the serial queue. An empty table is a
    no-op."""
    if not table.rows:
        return state
    run = _TableRun(table=table, cursor=_RunCursor(row_index=0, next_due_sim=now_sim))
    return replace(state, table_queue=(*state.table_queue, run))


def request_write(
    state: EffectorRunState,
    request_id: str,
    name: str,
    value: str,
    says: str | None,
    now_sim: float,
) -> EffectorRunState:
    """Queue an ad hoc write.

    A pending request for the same switch and value is reused. A different
    value supersedes the earlier request for that switch.
    """
    existing_id = next(
        (
            request_id_in_flight
            for request_id_in_flight, ad_hoc in state.ad_hoc_runs.items()
            if ad_hoc.effector == name
        ),
        None,
    )
    new_ad_hoc_runs = dict(state.ad_hoc_runs)
    if existing_id is not None:
        if state.ad_hoc_runs[existing_id].value == value:
            logger.debug(
                "ad hoc write to effector %r already pending at the same "
                "value; no-op (mirrors D1)",
                name,
            )
            return state
        logger.debug(
            "ad hoc write to effector %r already pending at a different "
            "value (%r); replacing with the latest request (%r) -- "
            "latest wins (U21)",
            name,
            state.ad_hoc_runs[existing_id].value,
            value,
        )
        del new_ad_hoc_runs[existing_id]
    new_ad_hoc_runs[request_id] = _AdHocEffectorCursor(
        effector=name, value=value, says=says, next_due_sim=now_sim
    )
    return replace(state, ad_hoc_runs=new_ad_hoc_runs)


def _effective_value(
    arg: int,
    snapshot: Mapping[str, float] | None,
    snapshot_sim: float | None,
    assumed_writes: Mapping[int, tuple[float, float]],
) -> float | None:
    """The value a row/request sees for arg `arg` (a bare `snapshot`/
    `snapshot_sim` pair, so `_execute_switch_row` can share it between
    `_RunCursor` and `_AdHocEffectorCursor`): an `assumed_writes` entry
    written at `sim >= snapshot_sim` wins over the snapshot (a write this
    run or an earlier table/request made this poll, or a previous
    poll, settled before this snapshot was taken); otherwise the
    snapshot's own reading; otherwise unknown (`None`). `snapshot_sim` is
    only `None` while `snapshot` is also `None`, so this is never called
    in that state (every caller always attempts a read first)."""
    assumed = assumed_writes.get(arg)
    if assumed is not None and snapshot_sim is not None and assumed[1] >= snapshot_sim:
        return assumed[0]
    if snapshot is not None:
        return snapshot.get(str(arg))
    return None


_RowResult = Literal[
    "self_matched",
    "unknown_readback",
    "blocked",
    "write_failed",
    "written",
]


@dataclass(frozen=True, slots=True)
class _RowOutcome:
    """What `_execute_switch_row` decided for one target. The two
    callers below read `result` differently -- see each one's own
    comment at its call site; this type and `_execute_switch_row` itself
    do not know or care which kind of run called them."""

    result: _RowResult
    spoken: str | None = None


def _execute_switch_row(
    effector_def: EffectorDef,
    value_name: str,
    says_text: str,
    snapshot: Mapping[str, float] | None,
    snapshot_sim: float | None,
    assumed_writes: dict[int, tuple[float, float]],
    commanded_values: dict[str, str],
    failed_effectors: set[str],
    now_sim: float,
    client: AircraftLayerClient,
) -> _RowOutcome:
    """Execute one switch target and report its confirmed readback line."""
    # `blind_write` skips the self-check entirely -- neither
    # the "already matches" short-circuit below nor the "unknown
    # readback" skip applies, so this row writes unconditionally, every
    # fire. See `EffectorDef.blind_write`'s own docstring for why this
    # is safe for the momentary-button shapes it is used on.
    if not effector_def.blind_write:
        # R12: the implicit self-check -- is this target's own effector
        # already at the value this row/request would write?
        self_raw = _effective_value(
            effector_def.arg, snapshot, snapshot_sim, assumed_writes
        )
        if self_raw is not None and _matches(effector_def, self_raw, value_name):
            # Found already in position still counts as completing (user's
            # rule -- the line confirms the state is as commanded either
            # way).
            return _RowOutcome(
                "self_matched", spoken=_speak_text(says_text) if says_text else None
            )
        if self_raw is None and not effector_def.absolute_write:
            # Never a blind write on an unverified-absolute shape -- a
            # toggle/press could land the wrong way with no information to
            # go on.
            logger.warning(
                "effector %r (arg %d, shape %r) has no readback; skipping "
                "(never a blind write on an unconfirmed-absolute shape)",
                effector_def.name,
                effector_def.arg,
                effector_def.shape,
            )
            return _RowOutcome("unknown_readback")

    if effector_def.name in failed_effectors:
        # A write to this same effector already failed this poll (an
        # earlier table/request); hold here and retry
        # next poll rather than risk landing out of order.
        return _RowOutcome("blocked")

    value = effector_def.values[value_name]
    try:
        client.write_cockpit_switch(effector_def.device, effector_def.cmd, value)
    except AircraftLayerError:
        logger.warning(
            "effector %r write failed; retrying next poll",
            effector_def.name,
            exc_info=True,
        )
        failed_effectors.add(effector_def.name)
        return _RowOutcome("write_failed")

    commanded_values[effector_def.name] = value_name
    assumed_writes[effector_def.arg] = (value, now_sim)
    # The row/request completed by a successful write.
    return _RowOutcome("written", spoken=_speak_text(says_text) if says_text else None)


def _run_rows(
    cursor: _RunCursor,
    rows: tuple[Row, ...],
    read_args: frozenset[int],
    step_delay_s: float | None,
    label: str,
    now_sim: float,
    client: AircraftLayerClient,
    registry: Mapping[str, EffectorDef],
    assumed_writes: dict[int, tuple[float, float]],
    commanded_values: dict[str, str],
    failed_effectors: set[str],
    spoken: list[str],
) -> _RunCursor:
    """Run due rows, retaining the current row on a failed write."""
    step_s = (
        step_delay_s if step_delay_s is not None else EFFECTOR_SEQUENCE_STEP_DELAY_S
    )
    while cursor.row_index < len(rows):
        if now_sim < cursor.next_due_sim:
            break

        row = rows[cursor.row_index]
        # Waits and blind writes do not need a cockpit snapshot.
        effector_def = (
            registry.get(row.effector) if isinstance(row, SwitchRow) else None
        )
        needs_snapshot = (
            isinstance(row, SwitchRow)
            and effector_def is not None
            and row.value in effector_def.values
            and not effector_def.blind_write
        )
        if needs_snapshot and cursor.snapshot is None:
            try:
                values = client.read_args(sorted(read_args))
            except AircraftLayerError:
                if cursor.read_first_attempt_sim is None:
                    cursor = replace(cursor, read_first_attempt_sim=now_sim)
                    break
                if (
                    now_sim - cursor.read_first_attempt_sim
                    < EFFECTOR_CONDITION_READBACK_WAIT_S
                ):
                    break
                logger.warning(
                    "no switch readback for %s after %.1fs; "
                    "treating every arg as unknown",
                    label,
                    EFFECTOR_CONDITION_READBACK_WAIT_S,
                )
                cursor = replace(cursor, snapshot={}, read_first_attempt_sim=None)
                continue
            cursor = replace(
                cursor,
                snapshot=values,
                snapshot_sim=now_sim,
                read_first_attempt_sim=None,
            )
            # Falls through into row evaluation this same poll (a read
            # succeeds -> rows run the same poll).

        if isinstance(row, WaitRow):
            cursor = replace(
                cursor,
                row_index=cursor.row_index + 1,
                next_due_sim=now_sim + row.wait_s,
                snapshot=None,
                snapshot_sim=None,
                read_first_attempt_sim=None,
            )
            continue

        assert isinstance(row, SwitchRow)

        # Already resolved above (`needs_snapshot`'s own lookup) --
        # not re-fetched, so the two can never disagree.
        if effector_def is None or row.value not in effector_def.values:
            # A queued row must still resolve against the active registry.
            cursor = replace(cursor, row_index=cursor.row_index + 1)
            continue

        outcome = _execute_switch_row(
            effector_def=effector_def,
            value_name=row.value,
            says_text=row.petrovich_says,
            snapshot=cursor.snapshot,
            snapshot_sim=cursor.snapshot_sim,
            assumed_writes=assumed_writes,
            commanded_values=commanded_values,
            failed_effectors=failed_effectors,
            now_sim=now_sim,
            client=client,
        )
        if outcome.result in ("blocked", "write_failed"):
            # Hold this row and retry next poll.
            break
        if outcome.spoken:
            spoken.append(outcome.spoken)
        cursor = replace(
            cursor,
            row_index=cursor.row_index + 1,
            next_due_sim=(
                now_sim + step_s if outcome.result == "written" else cursor.next_due_sim
            ),
        )

    return cursor


def advance(
    state: EffectorRunState,
    now_sim: float,
    client: AircraftLayerClient,
    registry: Mapping[str, EffectorDef],
) -> EffectorRunState:
    """Advance the table queue, then the pending single-switch requests.

    When the queue head finishes, the next table starts in the same poll.
    """
    commanded_values = dict(state.commanded_values)
    assumed_writes = dict(state.assumed_writes)
    spoken: list[str] = []
    failed_effectors: set[str] = set()

    table_queue = list(state.table_queue)
    while table_queue:
        head = table_queue[0]
        table_cursor = _run_rows(
            head.cursor,
            head.table.rows,
            head.table.read_args,
            head.table.step_delay_s,
            f"table {head.table.label}",
            now_sim,
            client,
            registry,
            assumed_writes,
            commanded_values,
            failed_effectors,
            spoken,
        )
        if table_cursor.row_index >= len(head.table.rows):
            table_queue.pop(0)
            continue
        table_queue[0] = replace(head, cursor=table_cursor)
        break

    # Single-switch requests share the table pass's readback and write history.
    new_ad_hoc_runs: dict[str, _AdHocEffectorCursor] = {}
    for request_id, ad_hoc in state.ad_hoc_runs.items():
        if now_sim < ad_hoc.next_due_sim:
            new_ad_hoc_runs[request_id] = ad_hoc
            continue

        ad_hoc_effector_def = registry.get(ad_hoc.effector)
        if (
            ad_hoc_effector_def is None
            or ad_hoc.value not in ad_hoc_effector_def.values
        ):
            # Validated against this same registry at `effector.write`
            # dispatch time (`rules.actions._write_effector`); unreachable
            # in practice. Drop it rather than retry forever on a name
            # or value that can never resolve.
            continue

        snapshot = ad_hoc.snapshot
        snapshot_sim = ad_hoc.snapshot_sim
        if snapshot is None and not ad_hoc_effector_def.blind_write:
            try:
                values = client.read_args([ad_hoc_effector_def.arg])
            except AircraftLayerError:
                if ad_hoc.read_first_attempt_sim is None:
                    new_ad_hoc_runs[request_id] = replace(
                        ad_hoc, read_first_attempt_sim=now_sim
                    )
                    continue
                if (
                    now_sim - ad_hoc.read_first_attempt_sim
                    < EFFECTOR_CONDITION_READBACK_WAIT_S
                ):
                    new_ad_hoc_runs[request_id] = ad_hoc
                    continue
                logger.warning(
                    "no switch readback for ad hoc write %r (effector %r) "
                    "after %.1fs; treating as unknown",
                    request_id,
                    ad_hoc.effector,
                    EFFECTOR_CONDITION_READBACK_WAIT_S,
                )
                snapshot = {}
                snapshot_sim = now_sim
                ad_hoc = replace(
                    ad_hoc,
                    snapshot=snapshot,
                    snapshot_sim=snapshot_sim,
                    read_first_attempt_sim=None,
                )
            else:
                snapshot = values
                snapshot_sim = now_sim
                ad_hoc = replace(
                    ad_hoc,
                    snapshot=snapshot,
                    snapshot_sim=snapshot_sim,
                    read_first_attempt_sim=None,
                )

        ad_hoc_outcome = _execute_switch_row(
            effector_def=ad_hoc_effector_def,
            value_name=ad_hoc.value,
            says_text=ad_hoc.says or "",
            snapshot=snapshot,
            snapshot_sim=snapshot_sim,
            assumed_writes=assumed_writes,
            commanded_values=commanded_values,
            failed_effectors=failed_effectors,
            now_sim=now_sim,
            client=client,
        )
        if ad_hoc_outcome.result in ("self_matched", "written"):
            if ad_hoc_outcome.spoken:
                spoken.append(ad_hoc_outcome.spoken)
            # Done -- not carried into `new_ad_hoc_runs`.
            continue
        if ad_hoc_outcome.result == "unknown_readback":
            # Unlike a sequence row (which simply moves on to its
            # next row forever once it cannot resolve a non-absolute
            # effector's unknown readback), a rule-originated write is a
            # command the pilot explicitly asked for -- kept and retried
            # with a fresh read next poll rather than silently abandoned.
            new_ad_hoc_runs[request_id] = replace(
                ad_hoc,
                status="failed_no_readback",
                snapshot=None,
                snapshot_sim=None,
            )
            continue
        # "blocked" or "write_failed": hold at the current snapshot and
        # retry next poll -- the same-poll collision rule applies here
        # too, via the `failed_effectors` set shared with the table pass.
        new_ad_hoc_runs[request_id] = replace(ad_hoc, status="failed_write")

    return replace(
        state,
        commanded_values=commanded_values,
        assumed_writes=assumed_writes,
        spoken=tuple(spoken),
        ad_hoc_runs=new_ad_hoc_runs,
        table_queue=tuple(table_queue),
    )
