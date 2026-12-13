"""Mark elevation (user direction, 2026-12-13): a mark is written as
before, then DCS's own ground height (`land.getHeight`, asked through the
flight law's terrain-points channel) is added to it when the answer
arrives -- as a replacement mark that keeps the index and strikes the
original."""

from __future__ import annotations

import math
from collections import deque
from types import SimpleNamespace
from typing import Any

import pytest

from belief.terrain_ahead import MAX_TERRAIN_POINTS
from body import (
    MARK_ELEVATION_GIVE_UP_S,
    _apply_mark_elevations,
    _compose_and_relay_terrain,
    queue_mark_elevation,
)
from mission_memory.entries import MarkPayload
from mission_memory.marks import add_mark_elevation, mark_here
from mission_memory.store import MissionMemory


def test_add_mark_elevation_keeps_the_index_and_strikes_the_original() -> None:
    memory = MissionMemory()
    first = mark_here(memory, 500.0, 1500.0, now_sim=10.0)
    second = mark_here(memory, 0.0, 0.0, now_sim=11.0)

    updated = add_mark_elevation(memory, first, 312.5)

    assert updated is not None
    assert isinstance(updated.payload, MarkPayload)
    assert isinstance(first.payload, MarkPayload)
    assert updated.payload.index == first.payload.index == 1
    assert updated.pos is not None
    assert (updated.pos.x, updated.pos.z, updated.pos.y) == (500.0, 1500.0, 312.5)
    assert updated.t_sim == first.t_sim
    assert updated.strikes == first.seq
    assert memory.is_struck(first.seq)
    # The next new mark still gets the next unused number.
    third = mark_here(memory, 1.0, 1.0, now_sim=12.0)
    assert isinstance(second.payload, MarkPayload)
    assert isinstance(third.payload, MarkPayload)
    assert (second.payload.index, third.payload.index) == (2, 3)


def test_add_mark_elevation_keeps_a_target_marks_belief_ref() -> None:
    memory = MissionMemory()
    first = mark_here(memory, 0.0, 0.0, now_sim=0.0)
    entry = memory.append(
        kind="mark",
        provenance="commanded",
        t_sim=0.0,
        phase=None,
        pos=first.pos,
        seen=None,
        belief_ref="C7",
        strikes=None,
        payload=MarkPayload(index=0, label=None, anchor="target"),
    )
    updated = add_mark_elevation(memory, entry, 100.0)
    assert updated is not None
    assert updated.belief_ref == "C7"
    assert memory.latest_live_seq("C7") == updated.seq


@pytest.mark.parametrize("height", [math.nan, math.inf, -600.0, 9_500.0])
def test_add_mark_elevation_refuses_an_implausible_height(height: float) -> None:
    memory = MissionMemory()
    first = mark_here(memory, 0.0, 0.0, now_sim=0.0)
    assert add_mark_elevation(memory, first, height) is None
    assert not memory.is_struck(first.seq)


def test_add_mark_elevation_twice_writes_only_once() -> None:
    memory = MissionMemory()
    first = mark_here(memory, 0.0, 0.0, now_sim=0.0)
    assert add_mark_elevation(memory, first, 10.0) is not None
    assert add_mark_elevation(memory, first, 11.0) is None


def test_a_mark_may_not_strike_a_non_mark_entry() -> None:
    memory = MissionMemory()
    first = mark_here(memory, 0.0, 0.0, now_sim=0.0)
    other = memory.append(
        kind="fired_on",
        provenance="observed",
        t_sim=0.0,
        phase=None,
        pos=None,
        seen=None,
        belief_ref=None,
        strikes=None,
        payload=first.payload,  # payload shape irrelevant to the guard
    )
    with pytest.raises(ValueError):
        memory.append(
            kind="mark",
            provenance="commanded",
            t_sim=0.0,
            phase=None,
            pos=first.pos,
            seen=None,
            belief_ref=None,
            strikes=other.seq,
            payload=MarkPayload(index=0, label=None, anchor="ownship"),
            keep_struck_mark_index=True,
        )


# -- the terrain-points round trip -------------------------------------


class _FakeClient:
    def __init__(self) -> None:
        self.sent: list[tuple[int, tuple[tuple[int, int], ...]]] = []
        self.answer: dict[str, object] | None = None

    def post_terrain_points(self, seq: int, points: Any) -> None:
        self.sent.append((seq, tuple(points)))

    def get_line_of_sight_latest(self) -> dict[str, object] | None:
        return self.answer


def _runner() -> Any:
    return SimpleNamespace(
        last_ownship_state=SimpleNamespace(x=0.0, z=0.0, heading_true_deg=0.0),
        _terrain_seq=0,
        _terrain_sent={},
        _los_cache=None,
        _mark_heights_pending=[],
        _mark_heights_incoming=deque(),
        _terrain_mark_sent={},
        _mark_heights_answered=[],
    )


def _answer(seq: int, heights: list[object]) -> dict[str, object]:
    import time

    return {
        "terrain": {"seq": seq, "heights": heights},
        "received_wall_clock_s": time.time(),
    }


def test_a_mark_rides_after_the_flight_grid_and_its_answer_is_written() -> None:
    memory = MissionMemory()
    runner = _runner()
    client = _FakeClient()
    mark = mark_here(memory, 1234.4, -567.6, now_sim=5.0)
    queue_mark_elevation(runner, mark)

    _compose_and_relay_terrain(runner, client, 1.0)  # type: ignore[arg-type]
    seq, points = client.sent[-1]
    grid = runner._terrain_sent[seq]
    assert points[: len(grid.points)] == grid.points
    assert points[len(grid.points) :] == ((1234, -568),)
    assert len(points) <= MAX_TERRAIN_POINTS

    # DCS answers that seq: flight grid heights, then the mark's.
    heights: list[object] = [50.0] * len(grid.points) + [321.0]
    client.answer = _answer(seq, heights)
    relay = _compose_and_relay_terrain(runner, client, 2.0)  # type: ignore[arg-type]

    # The flight law's relay carries exactly the grid's points, never the mark.
    assert relay.count(";") + 1 == len(grid.points)
    assert "321.00" not in relay
    assert runner._mark_heights_pending == []

    _apply_mark_elevations(runner, memory)
    latest = memory.entries[-1]
    assert isinstance(latest.payload, MarkPayload)
    assert latest.payload.index == 1
    assert latest.pos is not None and latest.pos.y == 321.0
    assert memory.is_struck(mark.seq)


def test_an_unknown_height_keeps_the_mark_pending_and_resent() -> None:
    memory = MissionMemory()
    runner = _runner()
    client = _FakeClient()
    queue_mark_elevation(runner, mark_here(memory, 0.0, 0.0, now_sim=0.0))

    _compose_and_relay_terrain(runner, client, 1.0)  # type: ignore[arg-type]
    seq, _ = client.sent[-1]
    n_grid = len(runner._terrain_sent[seq].points)
    client.answer = _answer(seq, [50.0] * n_grid + [None])
    _compose_and_relay_terrain(runner, client, 2.0)  # type: ignore[arg-type]

    assert len(runner._mark_heights_pending) == 1
    assert len(client.sent[-1][1]) == n_grid + 1
    _apply_mark_elevations(runner, memory)
    assert len(memory.entries) == 1


def test_a_mark_gives_up_after_the_limit() -> None:
    memory = MissionMemory()
    runner = _runner()
    client = _FakeClient()
    queue_mark_elevation(runner, mark_here(memory, 0.0, 0.0, now_sim=0.0))
    request = runner._mark_heights_incoming.popleft()
    runner._mark_heights_incoming.append(
        type(request)(
            mark=request.mark,
            point=request.point,
            queued_wall=request.queued_wall - MARK_ELEVATION_GIVE_UP_S - 1.0,
        )
    )

    _compose_and_relay_terrain(runner, client, 1.0)  # type: ignore[arg-type]
    seq, points = client.sent[-1]
    assert len(points) == len(runner._terrain_sent[seq].points)
    assert runner._mark_heights_pending == []


def test_pending_marks_never_exceed_the_wire_cap() -> None:
    memory = MissionMemory()
    runner = _runner()
    client = _FakeClient()
    for i in range(MAX_TERRAIN_POINTS):
        queue_mark_elevation(runner, mark_here(memory, float(i), 0.0, now_sim=0.0))

    _compose_and_relay_terrain(runner, client, 1.0)  # type: ignore[arg-type]
    _, points = client.sent[-1]
    assert len(points) == MAX_TERRAIN_POINTS


# -- body's Lua mark closures over a real store --------------------------


def test_mark_ops_get_and_count_see_the_elevation_replacement(tmp_path: Any) -> None:
    from typing import cast

    from aircraft_client import AircraftLayerClient
    from belief.contacts import ContactStore
    from belief.crew_console import CrewConsole
    from belief.enrichment import EnrichmentContext
    from body import ConsolePerceptionRunner, _mark_ops_fn
    from perception.geometry import open_world_model
    from perception.source import OwnshipState
    from store.writer import open_for_build

    db_path = tmp_path / "region.sqlite"
    open_for_build(db_path).close()
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object()), theatre="Syria"
    )
    runner.world_model_conn = open_world_model(db_path)
    runner.enrichment = EnrichmentContext(
        conn=runner.world_model_conn,
        theatre="Syria",
        ownship=OwnshipState(
            t_sim=0.0, x=10.0, z=20.0, alt_m=100.0, heading_true_deg=0.0
        ),
    )
    runner.last_t_sim = 0.0
    memory = MissionMemory()
    ops = _mark_ops_fn(memory, runner, CrewConsole(store=ContactStore()))
    assert ops.get is not None and ops.count is not None and ops.add is not None

    assert ops.here() == {"ok": True, "index": 1}
    assert len(runner._mark_heights_incoming) == 1
    assert ops.get(1)["altitude"] is None

    add_mark_elevation(memory, memory.entries[0], 250.0)
    got = ops.get(1)
    assert (got["found"], got["x"], got["z"], got["altitude"]) == (
        True,
        10.0,
        20.0,
        250.0,
    )
    assert ops.count() == {"ok": True, "count": 1}
    assert ops.get(2) == {"ok": True, "found": False}
    # An empty test store has no built region: a rule's point is off the map.
    assert ops.add(0, 0, None) == {"ok": False, "reason": "OFF_MAP"}


def test_an_out_of_bounds_mark_point_never_reaches_the_wire() -> None:
    memory = MissionMemory()
    runner = _runner()
    client = _FakeClient()
    queue_mark_elevation(runner, mark_here(memory, 2_500_000.0, 0.0, now_sim=0.0))

    _compose_and_relay_terrain(runner, client, 1.0)  # type: ignore[arg-type]
    seq, points = client.sent[-1]
    assert points == runner._terrain_sent[seq].points
    assert runner._mark_heights_pending == []


def test_elevation_does_not_repoint_a_contact_past_a_newer_group_entry() -> None:
    memory = MissionMemory()
    origin = mark_here(memory, 0.0, 0.0, now_sim=0.0)
    target_mark = memory.append(
        kind="mark",
        provenance="commanded",
        t_sim=0.0,
        phase=None,
        pos=origin.pos,
        seen=None,
        belief_ref="C7",
        strikes=None,
        payload=MarkPayload(index=0, label=None, anchor="target"),
    )
    group = memory.append(
        kind="fired_on",
        provenance="observed",
        t_sim=1.0,
        phase=None,
        pos=None,
        seen=None,
        belief_ref="C7",
        strikes=None,
        payload=origin.payload,
    )
    assert add_mark_elevation(memory, target_mark, 10.0) is not None
    assert memory.latest_live_seq("C7") == group.seq
