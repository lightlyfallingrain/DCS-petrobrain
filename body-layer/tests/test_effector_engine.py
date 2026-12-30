"""Pure-function tests for `belief.effector_engine`, including the one-shot
snapshot read, `assumed_writes` and `absolute_write`. No live
DCS/aircraft-layer needed -- every write and every read goes through a fake
`AircraftLayerClient` double, same posture as `test_sight_effector.py`.

Real-poll-loop integration tests (the takeoff edge, mission restart,
the startup-error banner/audio line) live in `test_body.py` instead --
this file is only the engine's own transition logic against hand-built
`EffectorTable`/`EffectorDef` fixtures."""

from __future__ import annotations

from typing import cast

from aircraft_client import AircraftLayerClient, AircraftLayerError
from belief.effector_engine import (
    EFFECTOR_CONDITION_READBACK_WAIT_S,
    EFFECTOR_SEQUENCE_STEP_DELAY_S,
    EffectorRunState,
    EffectorTrigger,
    advance,
    enqueue_table,
    has_pending_trigger,
    request_write,
)
from belief.effector_registry import EffectorDef
from belief.effector_sequences import (
    EffectorTable,
    Row,
    SwitchRow,
    WaitRow,
    make_effector_table,
)


class _FakeAircraftClient:
    """Records every cockpit-switch write and every `read_args` request.
    `read_values` is the fake's own "ground truth" (`arg -> raw value`)
    that `read_args` serves from, keyed by the real DCS arg number (an
    `int`, unlike the wire's string keys -- this fake does the string
    conversion itself, so test bodies can stay in arg-number terms).
    `fail_reads`/`fail_device_cmds` are mutated directly by a test
    between `advance` calls to simulate a failing read/write."""

    def __init__(self) -> None:
        self.writes: list[tuple[int, int, float]] = []
        self.fail_device_cmds: set[tuple[int, int]] = set()
        self.read_values: dict[int, float] = {}
        self.fail_reads = False
        self.read_calls: list[list[int]] = []

    def write_cockpit_switch(self, device: int, cmd: int, value: float) -> None:
        if (device, cmd) in self.fail_device_cmds:
            raise AircraftLayerError("simulated write failure")
        self.writes.append((device, cmd, value))

    def read_args(self, args: list[int]) -> dict[str, float]:
        self.read_calls.append(list(args))
        if self.fail_reads:
            raise AircraftLayerError("simulated read failure")
        return {str(a): self.read_values[a] for a in args if a in self.read_values}


def _client(fake: _FakeAircraftClient) -> AircraftLayerClient:
    return cast(AircraftLayerClient, fake)


_MISSILE_POWER = EffectorDef(
    name="missile_power",
    source_element="MISSILE-POWER-PTR",
    device=6,
    cmd=3028,
    arg=773,
    values={"on": 1.0, "off": 0.0},
    shape="default_2_position_tumb",
)
_CPLR_DISTR = EffectorDef(
    name="cplr_distr",
    source_element="CPLR-DISTR-PTR",
    device=16,
    cmd=3015,
    arg=761,
    values={"on": 1.0, "off": 0.0},
    shape="default_2_position_tumb",
    unverified=True,
)
_SIGHT_POWER = EffectorDef(
    name="sight_power",
    source_element="SIGHT-POWER-PTR",
    device=7,
    cmd=3001,
    arg=885,
    values={"on": 1.0, "off": 0.0},
    shape="default_2_position_tumb",
)
_SCHO_PWR_B1 = EffectorDef(
    name="scho_pwr_b1",
    source_element="SCHO-PWR-PTR",
    device=6,
    cmd=3030,
    arg=955,
    values={"on": 1.0, "off": 0.0},
    shape="default_2_position_tumb",
)
_OBSERV = EffectorDef(
    name="observ",
    source_element="OBSERVE-PTR",
    device=7,
    cmd=3002,
    arg=886,
    values={"on": 1.0, "off": 0.0},
    shape="default_2_position_tumb",
)
_WEAPON_SAFETY = EffectorDef(
    name="weapon_safety",
    source_element="WEAPON-SAFETY-PTR",
    device=6,
    cmd=3020,
    arg=673,
    values={"armed": 1.0, "safe": 0.0},
    shape="default_2_position_tumb",
)
#: A non-absolute shape (anything other than `default_2_position_tumb`)
#: -- used by the "never a blind write" tests (R12's fail-safe for an
#: unconfirmed shape).
_COVERED_BUTTON = EffectorDef(
    name="covered_button",
    source_element="COVERED-BUTTON-PTR",
    device=9,
    cmd=4001,
    arg=500,
    values={"pressed": 1.0, "released": 0.0},
    shape="default_blue_cover",
)

#: A non-absolute, `blind_write` shape (a momentary button whose own arg
#: is the click pulse, not a persisted state): used by the "writes
#: regardless of readback" tests, the opposite fixture to `_COVERED_BUTTON`
#: above.
_BLIND_BUTTON = EffectorDef(
    name="blind_button",
    source_element="BLIND-BUTTON-PTR",
    device=10,
    cmd=3007,
    arg=236,
    values={"on": 1.0, "off": 0.0},
    shape="default_square_button",
    blind_write=True,
)

_REGISTRY = {
    "missile_power": _MISSILE_POWER,
    "cplr_distr": _CPLR_DISTR,
    "sight_power": _SIGHT_POWER,
    "scho_pwr_b1": _SCHO_PWR_B1,
    "observ": _OBSERV,
    "weapon_safety": _WEAPON_SAFETY,
    "covered_button": _COVERED_BUTTON,
    "blind_button": _BLIND_BUTTON,
}

_TAKEOFF_ROWS = (
    SwitchRow(
        effector="missile_power",
        value="on",
    ),
    SwitchRow(effector="cplr_distr", value="on"),
    SwitchRow(
        effector="sight_power",
        value="on",
    ),
    SwitchRow(
        effector="scho_pwr_b1",
        value="on",
    ),
)


def _sequence(
    trigger: EffectorTrigger,
    rows: tuple[Row, ...],
    registry: dict[str, EffectorDef] = _REGISTRY,
    step_delay_s: float | None = None,
) -> EffectorTable:
    return make_effector_table(
        list(rows), step_delay_s, "fake.lua", registry, origin=trigger
    )


_SEQUENCES = {
    EffectorTrigger.TAKEOFF: _sequence(EffectorTrigger.TAKEOFF, _TAKEOFF_ROWS),
    EffectorTrigger.OBSERV_ON: _sequence(
        EffectorTrigger.OBSERV_ON,
        (
            SwitchRow(
                effector="observ",
                value="on",
            ),
        ),
    ),
    EffectorTrigger.OBSERV_OFF: _sequence(
        EffectorTrigger.OBSERV_OFF,
        (
            SwitchRow(
                effector="observ",
                value="off",
            ),
        ),
    ),
    EffectorTrigger.WEAPONS_ARM: _sequence(
        EffectorTrigger.WEAPONS_ARM,
        (
            SwitchRow(
                effector="weapon_safety",
                value="armed",
            ),
        ),
    ),
    EffectorTrigger.WEAPONS_SAFE: _sequence(
        EffectorTrigger.WEAPONS_SAFE,
        (
            SwitchRow(
                effector="weapon_safety",
                value="safe",
            ),
        ),
    ),
}


# --- E1: a read succeeds -> rows run the same poll ---------------------------


def test_e1_successful_read_runs_rows_the_same_poll() -> None:
    client = _FakeAircraftClient()
    client.read_values = {773: 0.0, 761: 0.0, 885: 0.0, 955: 0.0}
    state = enqueue_table(EffectorRunState(), _SEQUENCES[EffectorTrigger.TAKEOFF], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)

    # The first row's write lands the very same poll the read succeeded.
    assert client.writes == [(6, 3028, 1.0)]
    assert client.read_calls == [[761, 773, 885, 955]]


def test_cold_takeoff_writes_four_switches_in_order_with_spacing() -> None:
    client = _FakeAircraftClient()
    client.read_values = {773: 0.0, 761: 0.0, 885: 0.0, 955: 0.0}
    state = enqueue_table(EffectorRunState(), _SEQUENCES[EffectorTrigger.TAKEOFF], 0.0)

    now = 0.0
    for _ in range(4):
        state = advance(state, now, _client(client), _REGISTRY)
        now += EFFECTOR_SEQUENCE_STEP_DELAY_S

    assert client.writes == [
        (6, 3028, 1.0),
        (16, 3015, 1.0),
        (7, 3001, 1.0),
        (6, 3030, 1.0),
    ]
    assert not has_pending_trigger(state, EffectorTrigger.TAKEOFF)
    assert state.commanded_values == {
        "missile_power": "on",
        "cplr_distr": "on",
        "sight_power": "on",
        "scho_pwr_b1": "on",
    }
    # Exactly one read for the whole run (E1's own "no per-tick cost").
    assert client.read_calls == [[761, 773, 885, 955]]


def test_step_delay_s_override_writes_every_row_the_same_poll() -> None:
    """User's rule: the SAU channel rows must go out "right away," with no
    gap -- a file's own `step-delay-s` header param
    (`SequenceFile.step_delay_s`) overrides
    `EFFECTOR_SEQUENCE_STEP_DELAY_S` for every write in that file. Same
    four-switch fixture as `test_cold_takeoff_writes_four_switches_in_
    order_with_spacing` above, but `step_delay_s=0.0`: all four writes land
    from a single `advance` call, not one per call."""
    client = _FakeAircraftClient()
    client.read_values = {773: 0.0, 761: 0.0, 885: 0.0, 955: 0.0}
    no_gap_trigger = EffectorTrigger.OBSERV_ON
    sequences = {
        no_gap_trigger: _sequence(no_gap_trigger, _TAKEOFF_ROWS, step_delay_s=0.0)
    }
    state = enqueue_table(EffectorRunState(), sequences[no_gap_trigger], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)

    assert client.writes == [
        (6, 3028, 1.0),
        (16, 3015, 1.0),
        (7, 3001, 1.0),
        (6, 3030, 1.0),
    ]
    assert not has_pending_trigger(state, no_gap_trigger)


def test_other_sequences_keep_the_default_spacing_unaffected() -> None:
    """A file with no `step-delay-s` header param (`step_delay_s=None`,
    every pre-existing sequence) keeps the engine's own default -- one
    write per poll, exactly as `test_cold_takeoff_writes_four_switches_
    in_order_with_spacing` already pins; this just confirms the override
    added for the SAU rows did not change that default anywhere else."""
    client = _FakeAircraftClient()
    client.read_values = {773: 0.0, 761: 0.0, 885: 0.0, 955: 0.0}
    state = enqueue_table(EffectorRunState(), _SEQUENCES[EffectorTrigger.TAKEOFF], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)

    # Only the first row's write landed this poll -- the other three are
    # still spaced EFFECTOR_SEQUENCE_STEP_DELAY_S apart, unaffected by
    # the override that exists for other files.
    assert client.writes == [(6, 3028, 1.0)]
    assert has_pending_trigger(state, EffectorTrigger.TAKEOFF)


# --- R12: implicit self-check -----------------------------------------------


def test_second_takeoff_with_everything_already_on_writes_nothing_one_read() -> None:
    """Second takeoff: exactly one read_args with the four takeoff args,
    zero writes, nothing spoken."""
    client = _FakeAircraftClient()
    client.read_values = {773: 1.0, 761: 1.0, 885: 1.0, 955: 1.0}
    state = enqueue_table(EffectorRunState(), _SEQUENCES[EffectorTrigger.TAKEOFF], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)

    assert client.writes == []
    assert not has_pending_trigger(state, EffectorTrigger.TAKEOFF)
    assert state.commanded_values == {}
    assert client.read_calls == [[761, 773, 885, 955]]


def test_one_switch_off_among_four_on_writes_exactly_one() -> None:
    client = _FakeAircraftClient()
    client.read_values = {773: 1.0, 761: 0.0, 885: 1.0, 955: 1.0}
    state = enqueue_table(EffectorRunState(), _SEQUENCES[EffectorTrigger.TAKEOFF], 0.0)

    now = 0.0
    for _ in range(4):
        state = advance(state, now, _client(client), _REGISTRY)
        now += EFFECTOR_SEQUENCE_STEP_DELAY_S

    assert client.writes == [(16, 3015, 1.0)]
    assert not has_pending_trigger(state, EffectorTrigger.TAKEOFF)
    assert state.commanded_values == {"cplr_distr": "on"}


# --- E2: read fails then succeeds / fails >= 5s -------------------------------


def test_e2_read_fails_then_succeeds_before_timeout_writes_once_it_arrives() -> None:
    client = _FakeAircraftClient()
    client.fail_reads = True
    state = enqueue_table(
        EffectorRunState(), _SEQUENCES[EffectorTrigger.OBSERV_ON], 100.0
    )

    state = advance(state, 100.0, _client(client), _REGISTRY)
    assert client.writes == []

    state = advance(
        state,
        100.0 + EFFECTOR_CONDITION_READBACK_WAIT_S - 1.0,
        _client(client),
        _REGISTRY,
    )
    assert client.writes == []
    assert has_pending_trigger(state, EffectorTrigger.OBSERV_ON)

    client.fail_reads = False
    client.read_values = {886: 0.0}
    state = advance(
        state,
        100.0 + EFFECTOR_CONDITION_READBACK_WAIT_S - 0.5,
        _client(client),
        _REGISTRY,
    )
    assert client.writes == [(7, 3002, 1.0)]
    assert not has_pending_trigger(state, EffectorTrigger.OBSERV_ON)


def test_e2_implicit_self_check_writes_absolute_after_timeout() -> None:
    """A read that never succeeds: an absolute-position effector's row
    writes once `EFFECTOR_CONDITION_READBACK_WAIT_S` elapses (R12) --
    the opposite outcome from an explicit `condition`'s timeout."""
    client = _FakeAircraftClient()
    client.fail_reads = True
    state = enqueue_table(
        EffectorRunState(), _SEQUENCES[EffectorTrigger.OBSERV_ON], 100.0
    )

    state = advance(state, 100.0, _client(client), _REGISTRY)
    state = advance(
        state,
        100.0 + EFFECTOR_CONDITION_READBACK_WAIT_S - 1.0,
        _client(client),
        _REGISTRY,
    )
    assert client.writes == []

    state = advance(
        state,
        100.0 + EFFECTOR_CONDITION_READBACK_WAIT_S + 1.0,
        _client(client),
        _REGISTRY,
    )
    assert client.writes == [(7, 3002, 1.0)]
    assert not has_pending_trigger(state, EffectorTrigger.OBSERV_ON)


def test_e2_non_absolute_unknown_readback_skips_with_warning() -> None:
    """A non-absolute shape (`_COVERED_BUTTON`) never blind-writes on an
    unknown self-check readback, unlike an absolute one."""
    client = _FakeAircraftClient()
    client.fail_reads = True
    sequences = {
        EffectorTrigger.OBSERV_ON: _sequence(
            EffectorTrigger.OBSERV_ON,
            (
                SwitchRow(
                    effector="covered_button",
                    value="pressed",
                ),
            ),
        )
    }
    state = enqueue_table(EffectorRunState(), sequences[EffectorTrigger.OBSERV_ON], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)
    state = advance(
        state, EFFECTOR_CONDITION_READBACK_WAIT_S + 1.0, _client(client), _REGISTRY
    )

    assert client.writes == []
    assert not has_pending_trigger(state, EffectorTrigger.OBSERV_ON)


def test_blind_write_writes_even_on_unknown_readback() -> None:
    """The opposite of the test above: `_BLIND_BUTTON` is a non-absolute
    shape too, but `blind_write=True` means an unknown self-check readback
    does not skip the write (a readback timeout must not silently drop the
    SAU channel-off presses).

    A `blind_write` row with no `condition` needs no snapshot at all
    (`_execute_switch_row` never reads it for that case), so `advance` does
    not make it wait on `client.read_args` first -- it writes on the very
    first call, even with every read failing. The no-wait shape is
    `test_blind_write_never_waits_on_a_failing_readback` below; this test
    pins, with a failing-reads client, that the write lands
    immediately."""
    client = _FakeAircraftClient()
    client.fail_reads = True
    sequences = {
        EffectorTrigger.OBSERV_ON: _sequence(
            EffectorTrigger.OBSERV_ON,
            (
                SwitchRow(
                    effector="blind_button",
                    value="on",
                ),
            ),
        )
    }
    state = enqueue_table(EffectorRunState(), sequences[EffectorTrigger.OBSERV_ON], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)

    assert client.writes == [(10, 3007, 1.0)]
    assert client.read_calls == []  # never needed a read at all
    assert state.commanded_values == {"blind_button": "on"}
    assert not has_pending_trigger(state, EffectorTrigger.OBSERV_ON)


def test_blind_write_never_waits_on_a_failing_readback() -> None:
    """A `blind_write` row must not block on `client.read_args` before it
    writes: the give-up clock for such a block
    (`EFFECTOR_CONDITION_READBACK_WAIT_S`) is measured in **sim** time, so
    a connectivity gap that also stalls telemetry (freezing `now_sim`)
    would freeze the give-up clock right along with it, and the row would
    never be evaluated at all, however long real time passed. Reproduces
    that exact shape: reads fail every call and `now_sim` never advances
    past the very first call (frozen sim clock) for 50 calls -- far more
    than `EFFECTOR_CONDITION_READBACK_WAIT_S` worth of *real* retries, but
    zero sim-seconds. The engine writes on the first call regardless,
    because the row never needed the read in the first place."""
    client = _FakeAircraftClient()
    client.fail_reads = True
    sequences = {
        EffectorTrigger.OBSERV_ON: _sequence(
            EffectorTrigger.OBSERV_ON,
            (
                SwitchRow(
                    effector="blind_button",
                    value="on",
                ),
            ),
        )
    }
    state = enqueue_table(EffectorRunState(), sequences[EffectorTrigger.OBSERV_ON], 0.0)

    for _ in range(50):
        state = advance(state, 0.0, _client(client), _REGISTRY)

    assert client.writes == [(10, 3007, 1.0)]
    assert client.read_calls == []
    assert state.commanded_values == {"blind_button": "on"}
    assert not has_pending_trigger(state, EffectorTrigger.OBSERV_ON)


def test_blind_write_press_then_release_survives_a_frozen_sim_clock() -> None:
    """The SAU hand-back shape: press, `wait_s(0.5)`, release, all three
    rows `blind_write` (the real `controls-to-player.md`/`controls-to-
    petrovich.md` shape). `WaitRow` clears the cursor's own snapshot, so an
    engine that needed a fresh `client.read_args` to look at the release
    row would, if that read failed forever and `now_sim` also never
    advanced (a connectivity gap that stalls telemetry stalls the give-up
    clock right along with it), never attempt the release, leaving the
    button believed pressed. The engine never asks for that read at all:
    the press lands on the first call, the wait elapses on the second (sim
    time advances normally here -- only the *read* is broken, not the
    clock), and the release lands on the third, with zero reads ever
    issued."""
    client = _FakeAircraftClient()
    client.fail_reads = True
    sequences = {
        EffectorTrigger.OBSERV_ON: _sequence(
            EffectorTrigger.OBSERV_ON,
            (
                SwitchRow(
                    effector="blind_button",
                    value="on",
                ),
                WaitRow(wait_s=0.5),
                SwitchRow(
                    effector="blind_button",
                    value="off",
                ),
            ),
            # `step-delay-s | 0`, matching the real `controls-to-player.md`/
            # `controls-to-petrovich.md` header -- without it the default
            # `EFFECTOR_SEQUENCE_STEP_DELAY_S` (1.0 s) pushes the wait row
            # itself a poll later, which is real but not what this test is
            # pinning.
            step_delay_s=0.0,
        )
    }
    state = enqueue_table(EffectorRunState(), sequences[EffectorTrigger.OBSERV_ON], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)
    assert client.writes == [(10, 3007, 1.0)]  # press landed immediately

    # The wait row is due at `now_sim=0.5` (it was scheduled, same call, right
    # after the press above) -- a poll at exactly that sim time is when the
    # real engine would next see the release row due.
    state = advance(state, 0.5, _client(client), _REGISTRY)
    assert client.writes == [(10, 3007, 1.0), (10, 3007, 0.0)]  # release too
    assert client.read_calls == []
    assert state.commanded_values == {"blind_button": "off"}
    assert not has_pending_trigger(state, EffectorTrigger.OBSERV_ON)


def test_blind_write_writes_even_when_already_matching() -> None:
    """`blind_write` skips the "already matches" self-check too, not
    only the unknown-readback case -- "regardless of readback OR
    earlier state" (user's rule)."""
    client = _FakeAircraftClient()
    client.read_values = {236: 1.0}  # already "on" -- an ordinary
    # self-check would report `self_matched` and never write.
    sequences = {
        EffectorTrigger.OBSERV_ON: _sequence(
            EffectorTrigger.OBSERV_ON,
            (
                SwitchRow(
                    effector="blind_button",
                    value="on",
                ),
            ),
        )
    }
    state = enqueue_table(EffectorRunState(), sequences[EffectorTrigger.OBSERV_ON], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)

    assert client.writes == [(10, 3007, 1.0)]
    assert state.commanded_values == {"blind_button": "on"}


# --- E3: a wait row -> a second read -----------------------------------------


def test_e3_wait_row_triggers_a_second_read() -> None:
    client = _FakeAircraftClient()
    client.read_values = {773: 0.0, 886: 0.0}
    waiting_sequences = dict(_SEQUENCES)
    waiting_sequences[EffectorTrigger.TAKEOFF] = _sequence(
        EffectorTrigger.TAKEOFF,
        (
            SwitchRow(
                effector="missile_power",
                value="on",
            ),
            WaitRow(wait_s=3.0),
            SwitchRow(
                effector="observ",
                value="on",
            ),
        ),
    )
    state = enqueue_table(
        EffectorRunState(), waiting_sequences[EffectorTrigger.TAKEOFF], 0.0
    )

    state = advance(state, 0.0, _client(client), _REGISTRY)
    assert client.writes == [(6, 3028, 1.0)]
    assert client.read_calls == [[773, 886]]

    state = advance(state, EFFECTOR_SEQUENCE_STEP_DELAY_S, _client(client), _REGISTRY)
    assert client.writes == [(6, 3028, 1.0)]  # still waiting out the WaitRow

    state = advance(
        state, EFFECTOR_SEQUENCE_STEP_DELAY_S + 3.0, _client(client), _REGISTRY
    )
    assert client.writes == [(6, 3028, 1.0), (7, 3002, 1.0)]
    # A second, independent read after the wait row.
    assert client.read_calls == [[773, 886], [773, 886]]


def test_e3_wait_row_old_snapshot_mutation_would_use_stale_state() -> None:
    """*Mutation*: if the wait row did not reset the snapshot, the
    post-wait row would see the pre-wait reading of `observ` (0.0, i.e.
    off) rather than re-reading it -- harmless here since the engine never
    reads `observ`'s own pre-wait value for this row (there is no
    condition on it), but demonstrated via the read-call count: a correct
    implementation issues a second `read_args` call."""
    client = _FakeAircraftClient()
    client.read_values = {773: 0.0, 886: 0.0}
    waiting_sequences = {
        EffectorTrigger.TAKEOFF: _sequence(
            EffectorTrigger.TAKEOFF,
            (
                SwitchRow(
                    effector="missile_power",
                    value="on",
                ),
                WaitRow(wait_s=1.0),
                SwitchRow(
                    effector="observ",
                    value="on",
                ),
            ),
        )
    }
    state = enqueue_table(
        EffectorRunState(), waiting_sequences[EffectorTrigger.TAKEOFF], 0.0
    )
    # t=0: first read + write; next_due_sim=1.0 (the row's own step delay).
    state = advance(state, 0.0, _client(client), _REGISTRY)
    # t=2.0: >= 1.0, so the WaitRow itself is now reached and processed
    # (resetting the snapshot, next_due_sim=2.0+1.0=3.0) -- no second
    # read yet, since the row *after* the wait has not been reached.
    state = advance(
        state, EFFECTOR_SEQUENCE_STEP_DELAY_S + 1.0, _client(client), _REGISTRY
    )
    assert len(client.read_calls) == 1
    # t=3.0: the wait has elapsed; the post-wait row triggers the second
    # read.
    state = advance(
        state, 2 * EFFECTOR_SEQUENCE_STEP_DELAY_S + 1.0, _client(client), _REGISTRY
    )
    assert len(client.read_calls) == 2


# --- E5: a file writing the same switch twice ---------------------------------


def test_e5_file_writing_the_same_switch_on_then_off_both_write() -> None:
    client = _FakeAircraftClient()
    client.read_values = {886: 0.0}
    sequences = {
        EffectorTrigger.OBSERV_ON: _sequence(
            EffectorTrigger.OBSERV_ON,
            (
                SwitchRow(
                    effector="observ",
                    value="on",
                ),
                SwitchRow(
                    effector="observ",
                    value="off",
                ),
            ),
        )
    }
    state = enqueue_table(EffectorRunState(), sequences[EffectorTrigger.OBSERV_ON], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)
    assert client.writes == [(7, 3002, 1.0)]

    state = advance(state, EFFECTOR_SEQUENCE_STEP_DELAY_S, _client(client), _REGISTRY)
    # The second row sees the first row's own write (1.0), not the
    # stale snapshot (0.0) -- so it correctly writes "off" rather than
    # skipping on a self-check that reads its own earlier write as the
    # ambient state (R12's "second row sees the first row's own write").
    assert client.writes == [(7, 3002, 1.0), (7, 3002, 0.0)]


# --- a failed write leaves assumed_writes unchanged --------------------------


def test_e6_failed_write_leaves_assumed_writes_unchanged_retries_next_poll() -> None:
    client = _FakeAircraftClient()
    client.read_values = {886: 0.0}
    client.fail_device_cmds.add((7, 3002))
    state = enqueue_table(
        EffectorRunState(), _SEQUENCES[EffectorTrigger.OBSERV_ON], 0.0
    )

    state = advance(state, 0.0, _client(client), _REGISTRY)
    assert client.writes == []
    assert state.assumed_writes == {}
    assert has_pending_trigger(state, EffectorTrigger.OBSERV_ON)

    client.fail_device_cmds.clear()
    state = advance(state, EFFECTOR_SEQUENCE_STEP_DELAY_S, _client(client), _REGISTRY)
    assert client.writes == [(7, 3002, 1.0)]
    assert 886 in state.assumed_writes


def test_d9_failed_on_then_off_ends_off() -> None:
    """Fire OBSERV_ON then OBSERV_OFF. While the write to `observ`
    keeps failing, neither trigger's write lands; once writes succeed
    again, both land within the same poll, in fire order, so the state
    ends at "off"."""
    client = _FakeAircraftClient()
    client.read_values = {886: 1.0}  # on, so the self-check does not skip "on"
    client.fail_device_cmds.add((7, 3002))

    state = enqueue_table(
        EffectorRunState(), _SEQUENCES[EffectorTrigger.OBSERV_ON], 0.0
    )
    state = enqueue_table(state, _SEQUENCES[EffectorTrigger.OBSERV_OFF], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)
    assert client.writes == []

    state = advance(state, EFFECTOR_SEQUENCE_STEP_DELAY_S, _client(client), _REGISTRY)
    # OBSERV_ON's own self-check still reads "on" (1.0) from the fresh
    # snapshot, so it skips with no write at all; OBSERV_OFF's self-check
    # sees "on", differs, and attempts to write -- the failing client
    # blocks it.
    assert client.writes == []
    assert has_pending_trigger(state, EffectorTrigger.OBSERV_OFF)

    client.fail_device_cmds.clear()
    state = advance(
        state, 2 * EFFECTOR_SEQUENCE_STEP_DELAY_S, _client(client), _REGISTRY
    )

    assert client.writes == [(7, 3002, 0.0)]
    assert state.commanded_values["observ"] == "off"
    assert not has_pending_trigger(state, EffectorTrigger.OBSERV_ON)
    assert not has_pending_trigger(state, EffectorTrigger.OBSERV_OFF)


# --- E8: absolute_write is true only for default_2_position_tumb ------------


def test_e8_absolute_write_true_only_for_default_2_position_tumb() -> None:
    assert _MISSILE_POWER.absolute_write is True
    assert _COVERED_BUTTON.absolute_write is False


# --- wait rows ---------------------------------------------------------------


def test_wait_row_overrides_the_gap_for_one_transition() -> None:
    client = _FakeAircraftClient()
    client.read_values = {773: 0.0, 886: 0.0}
    waiting_sequences = dict(_SEQUENCES)
    waiting_sequences[EffectorTrigger.TAKEOFF] = _sequence(
        EffectorTrigger.TAKEOFF,
        (
            SwitchRow(
                effector="missile_power",
                value="on",
            ),
            WaitRow(wait_s=3.0),
            SwitchRow(
                effector="observ",
                value="on",
            ),
        ),
    )
    state = enqueue_table(
        EffectorRunState(), waiting_sequences[EffectorTrigger.TAKEOFF], 0.0
    )

    state = advance(state, 0.0, _client(client), _REGISTRY)
    assert client.writes == [(6, 3028, 1.0)]

    state = advance(state, EFFECTOR_SEQUENCE_STEP_DELAY_S, _client(client), _REGISTRY)
    assert client.writes == [(6, 3028, 1.0)]

    state = advance(
        state, EFFECTOR_SEQUENCE_STEP_DELAY_S + 2.9, _client(client), _REGISTRY
    )
    assert client.writes == [(6, 3028, 1.0)]

    state = advance(
        state, EFFECTOR_SEQUENCE_STEP_DELAY_S + 3.0, _client(client), _REGISTRY
    )
    assert client.writes == [(6, 3028, 1.0), (7, 3002, 1.0)]


# --- missing table ----------------------------------------------------


# --- mission reset drops assumed_writes too ----------------------------------


def test_mission_reset_drops_assumed_writes() -> None:
    assert EffectorRunState().assumed_writes == {}


def test_mission_reset_drops_spoken_too() -> None:
    """`spoken` is a field on `EffectorRunState`, so the
    `field(default_factory=EffectorRunState)` mission reset drops it
    exactly like `assumed_writes` -- no reset-specific code needed."""
    assert EffectorRunState().spoken == ()


# --- a completed row speaks its own `petrovich-says` line --------------------


def test_bl_b119_written_row_reports_its_line_once() -> None:
    client = _FakeAircraftClient()
    client.read_values = {886: 0.0}
    sequences = {
        EffectorTrigger.OBSERV_ON: _sequence(
            EffectorTrigger.OBSERV_ON,
            (
                SwitchRow(
                    effector="observ",
                    value="on",
                    petrovich_says="observ on",
                ),
            ),
        )
    }
    state = enqueue_table(EffectorRunState(), sequences[EffectorTrigger.OBSERV_ON], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)

    assert client.writes == [(7, 3002, 1.0)]
    assert state.spoken == ("Observ on.",)


def test_bl_b119_self_check_skip_still_reports_its_line() -> None:
    """Pilot's choice: found already at the target value still speaks -- a
    confirmation the commanded state holds, not only a confirmation a
    write just happened."""
    client = _FakeAircraftClient()
    client.read_values = {886: 1.0}
    sequences = {
        EffectorTrigger.OBSERV_ON: _sequence(
            EffectorTrigger.OBSERV_ON,
            (
                SwitchRow(
                    effector="observ",
                    value="on",
                    petrovich_says="observ on",
                ),
            ),
        )
    }
    state = enqueue_table(EffectorRunState(), sequences[EffectorTrigger.OBSERV_ON], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)

    assert client.writes == []
    assert state.spoken == ("Observ on.",)


def test_bl_b119_empty_petrovich_says_cell_reports_nothing() -> None:
    """`_SEQUENCES`' own `observ-on` row carries an empty `petrovich_says`
    (the fixture default throughout this file) -- the row still writes,
    but reports no line."""
    client = _FakeAircraftClient()
    client.read_values = {886: 0.0}
    state = enqueue_table(
        EffectorRunState(), _SEQUENCES[EffectorTrigger.OBSERV_ON], 0.0
    )

    state = advance(state, 0.0, _client(client), _REGISTRY)

    assert client.writes == [(7, 3002, 1.0)]
    assert state.spoken == ()


def test_bl_b119_non_absolute_unknown_readback_reports_nothing() -> None:
    """A non-absolute shape's unknown-readback skip (R12's fail-safe,
    same fixture as `test_e2_non_absolute_unknown_readback_skips_with_
    warning`) reports nothing, even though its own `petrovich_says` cell
    is non-empty -- the row never completes."""
    client = _FakeAircraftClient()
    client.fail_reads = True
    sequences = {
        EffectorTrigger.OBSERV_ON: _sequence(
            EffectorTrigger.OBSERV_ON,
            (
                SwitchRow(
                    effector="covered_button",
                    value="pressed",
                    petrovich_says="button pressed",
                ),
            ),
        )
    }
    state = enqueue_table(EffectorRunState(), sequences[EffectorTrigger.OBSERV_ON], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)
    state = advance(
        state, EFFECTOR_CONDITION_READBACK_WAIT_S + 1.0, _client(client), _REGISTRY
    )

    assert client.writes == []
    assert state.spoken == ()


def test_bl_b119_failed_write_reports_nothing_until_it_succeeds() -> None:
    client = _FakeAircraftClient()
    client.read_values = {886: 0.0}
    client.fail_device_cmds.add((7, 3002))
    sequences = {
        EffectorTrigger.OBSERV_ON: _sequence(
            EffectorTrigger.OBSERV_ON,
            (
                SwitchRow(
                    effector="observ",
                    value="on",
                    petrovich_says="observ on",
                ),
            ),
        )
    }
    state = enqueue_table(EffectorRunState(), sequences[EffectorTrigger.OBSERV_ON], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)
    assert client.writes == []
    assert state.spoken == ()

    client.fail_device_cmds.clear()
    state = advance(state, EFFECTOR_SEQUENCE_STEP_DELAY_S, _client(client), _REGISTRY)
    assert client.writes == [(7, 3002, 1.0)]
    assert state.spoken == ("Observ on.",)


def test_two_tables_completed_in_one_poll_report_in_queue_order() -> None:
    client = _FakeAircraftClient()
    # Both effectors already at their own row's target -- a same-poll
    # self-check-skip "completion" for each, no write ordering to settle.
    client.read_values = {886: 1.0, 673: 1.0}
    sequences = {
        EffectorTrigger.OBSERV_ON: _sequence(
            EffectorTrigger.OBSERV_ON,
            (
                SwitchRow(
                    effector="observ",
                    value="on",
                    petrovich_says="observ on",
                ),
            ),
        ),
        EffectorTrigger.WEAPONS_ARM: _sequence(
            EffectorTrigger.WEAPONS_ARM,
            (
                SwitchRow(
                    effector="weapon_safety",
                    value="armed",
                    petrovich_says="weapons armed",
                ),
            ),
        ),
    }
    state = enqueue_table(
        EffectorRunState(), sequences[EffectorTrigger.WEAPONS_ARM], 0.0
    )
    state = enqueue_table(state, sequences[EffectorTrigger.OBSERV_ON], 0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)

    assert client.writes == []
    assert state.spoken == ("Weapons armed.", "Observ on.")


# -- `[[BL-17]]`: rule-originated ad hoc effector writes (`request_write`/
# `EffectorRunState.ad_hoc_runs`), sharing `_execute_switch_row` with the
# sequence-row passes above -- no table involved in any of these.


def test_request_write_enqueues_an_idle_ad_hoc_run() -> None:
    state = request_write(
        EffectorRunState(), "req-1", "observ", "on", "Observ on.", now_sim=0.0
    )
    assert set(state.ad_hoc_runs) == {"req-1"}
    cursor = state.ad_hoc_runs["req-1"]
    assert cursor.effector == "observ"
    assert cursor.value == "on"
    assert cursor.says == "Observ on."
    assert cursor.status == "pending"


def test_request_write_to_an_already_pending_effector_is_a_no_op() -> None:
    """Mirrors `fire_trigger`'s own "fire while already running" shape
    -- a second dispatch naming the *same effector* while one is still
    pending is dropped, even though it mints a fresh request id (every
    real dispatch does)."""
    state = request_write(
        EffectorRunState(), "req-1", "observ", "on", "Observ on.", now_sim=0.0
    )
    state = request_write(
        state, "req-2", "observ", "on", "Observ on, again.", now_sim=1.0
    )
    assert set(state.ad_hoc_runs) == {"req-1"}
    assert state.ad_hoc_runs["req-1"].says == "Observ on."


def test_request_write_with_a_differing_value_replaces_the_pending_request() -> None:
    """A second `effector.write` naming the same effector as an
    already-pending ad hoc run, but a *different* target value, replaces
    the pending entry (latest wins, nothing lost --
    `AiPilotWheelGoal`'s existing convention for this same kind of
    arbitration), unlike the same-value case above where a repeated
    command really is the same request twice."""
    state = request_write(
        EffectorRunState(), "req-1", "observ", "on", "Observ on.", now_sim=0.0
    )
    state = request_write(state, "req-2", "observ", "off", "Observ off.", now_sim=1.0)
    assert set(state.ad_hoc_runs) == {"req-2"}
    cursor = state.ad_hoc_runs["req-2"]
    assert cursor.value == "off"
    assert cursor.says == "Observ off."


def test_advance_ad_hoc_self_check_match_speaks_and_removes() -> None:
    client = _FakeAircraftClient()
    client.read_values = {886: 1.0}  # "observ" already "on"
    state = request_write(
        EffectorRunState(), "req-1", "observ", "on", "Observ on.", now_sim=0.0
    )

    state = advance(state, 0.0, _client(client), _REGISTRY)

    assert client.writes == []
    assert state.spoken == ("Observ on.",)
    assert state.ad_hoc_runs == {}


def test_advance_ad_hoc_real_write_succeeds_and_speaks() -> None:
    client = _FakeAircraftClient()
    client.read_values = {886: 0.0}  # "observ" currently "off"
    state = request_write(
        EffectorRunState(), "req-1", "observ", "on", "Observ on.", now_sim=0.0
    )

    state = advance(state, 0.0, _client(client), _REGISTRY)

    assert client.writes == [(7, 3002, 1.0)]
    assert state.spoken == ("Observ on.",)
    assert state.ad_hoc_runs == {}
    assert state.commanded_values["observ"] == "on"


def test_advance_ad_hoc_no_says_speaks_nothing_on_success() -> None:
    """The synchronous answer is "queued"; the rule's own handler says
    nothing on dispatch (the silent-on-dispatch convention the
    observ/weapons handlers already follow) -- `says=None` must not
    manufacture a line out of nowhere once the write resolves."""
    client = _FakeAircraftClient()
    client.read_values = {886: 1.0}
    state = request_write(
        EffectorRunState(), "req-1", "observ", "on", None, now_sim=0.0
    )

    state = advance(state, 0.0, _client(client), _REGISTRY)

    assert state.spoken == ()
    assert state.ad_hoc_runs == {}


def test_advance_ad_hoc_failed_write_retries_silently_then_succeeds() -> None:
    client = _FakeAircraftClient()
    client.read_values = {886: 0.0}
    client.fail_device_cmds.add((7, 3002))
    state = request_write(
        EffectorRunState(), "req-1", "observ", "on", "Observ on.", now_sim=0.0
    )

    state = advance(state, 0.0, _client(client), _REGISTRY)
    assert client.writes == []
    assert state.spoken == ()
    assert state.ad_hoc_runs["req-1"].status == "failed_write"

    client.fail_device_cmds.clear()
    state = advance(state, 1.0, _client(client), _REGISTRY)
    assert client.writes == [(7, 3002, 1.0)]
    assert state.spoken == ("Observ on.",)
    assert state.ad_hoc_runs == {}


def test_advance_ad_hoc_unknown_readback_on_non_absolute_effector_retries_forever() -> (
    None
):
    """A deliberate departure from a sequence row's behaviour: a
    non-absolute effector with no readback ever arriving is kept and
    retried with a fresh read next poll, not silently abandoned the way a
    sequence row would skip past it for good."""
    client = _FakeAircraftClient()
    client.fail_reads = True
    state = request_write(
        EffectorRunState(),
        "req-1",
        "covered_button",
        "pressed",
        "Pressed.",
        now_sim=0.0,
    )

    now_sim = 0.0
    state = advance(state, now_sim, _client(client), _REGISTRY)
    now_sim += EFFECTOR_CONDITION_READBACK_WAIT_S
    state = advance(state, now_sim, _client(client), _REGISTRY)

    assert client.writes == []
    assert state.spoken == ()
    assert state.ad_hoc_runs["req-1"].status == "failed_no_readback"
    assert state.ad_hoc_runs["req-1"].snapshot is None  # re-armed for a fresh read


def test_advance_ad_hoc_and_sequence_row_same_poll_collision_shares_failed_effectors() -> (
    None
):
    """The same-poll collision rule applies across the two passes, not
    just within one of them: once a sequence row's write to `observ`
    fails this poll, an ad hoc write to the same effector in the same
    `advance()` call must not also attempt to write -- it holds too."""
    client = _FakeAircraftClient()
    client.read_values = {886: 0.0}
    client.fail_device_cmds.add((7, 3002))
    sequences = {
        EffectorTrigger.OBSERV_ON: _sequence(
            EffectorTrigger.OBSERV_ON,
            (
                SwitchRow(
                    effector="observ",
                    value="on",
                    petrovich_says="observ on",
                ),
            ),
        )
    }
    state = enqueue_table(EffectorRunState(), sequences[EffectorTrigger.OBSERV_ON], 0.0)
    state = request_write(state, "req-1", "observ", "on", "Observ on.", now_sim=0.0)

    state = advance(state, 0.0, _client(client), _REGISTRY)

    assert client.writes == []
    assert state.spoken == ()
    assert state.ad_hoc_runs["req-1"].status == "failed_write"
