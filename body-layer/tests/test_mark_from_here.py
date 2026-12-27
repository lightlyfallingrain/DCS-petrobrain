"""`[[BL-B167]]` "set mark bearing B [distance] D": the shipped
`set_mark_bearing` rule and `body.py`'s `mark.from_here` closure, an offset
from ownship at PTT release. DCS World video game add-on; marks are in-game
map points."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pytest

import body
from aircraft_client import AircraftLayerClient
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.enrichment import EnrichmentContext
from body import ConsolePerceptionRunner, _mark_ops_fn
from mission_memory.entries import MarkPayload
from mission_memory.mark_geometry import offset_from_mark
from mission_memory.store import MissionMemory
from perception.geometry import open_world_model
from perception.source import OwnshipState
from rules.actions import ACTION_NAMESPACES, ActionContext, MarkActionOps
from rules.engine import RuleSet, run_rule
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox
from store.models import Region
from store.writer import open_for_build

_REGION = Region(
    name="test",
    theatre="Syria",
    centre_x=0.0,
    centre_z=0.0,
    half_extent_x_m=2_000_000.0,
    half_extent_z_m=2_000_000.0,
    built_at="2026-12-23",
)


def _runner(
    live_xz: tuple[float, float] | None, db_dir: Path | None = None
) -> ConsolePerceptionRunner:
    runner = ConsolePerceptionRunner(
        aircraft_client=cast(AircraftLayerClient, object()), theatre="Syria"
    )
    runner.last_t_sim = 0.0
    runner.world_model_conn = cast(Any, object())
    if live_xz is not None:
        assert db_dir is not None
        db_path = db_dir / "region.sqlite"
        open_for_build(db_path).close()
        runner.enrichment = EnrichmentContext(
            conn=open_world_model(db_path),
            theatre="Syria",
            ownship=OwnshipState(
                t_sim=0.0, x=live_xz[0], z=live_xz[1], alt_m=100.0, heading_true_deg=0.0
            ),
        )
    return runner


def _mark_xz(memory: MissionMemory) -> tuple[float, float]:
    entry = memory.entries[-1]
    assert isinstance(entry.payload, MarkPayload) and entry.pos is not None
    return entry.pos.x, entry.pos.z


def test_offsets_from_ownship_at_ptt_release(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(body, "load_only_region", lambda _conn: _REGION)
    runner = _runner(live_xz=(9000.0, 9000.0), db_dir=tmp_path)
    runner.ownship_history.extend([(10.0, 1000.0, 2000.0), (20.0, 3000.0, 4000.0)])
    console = CrewConsole(store=ContactStore())
    console.ptt_release_wall = 15.0
    memory = MissionMemory()
    ops = _mark_ops_fn(memory, runner, console)
    assert ops.from_here is not None

    assert ops.from_here(0, 2000) == {"ok": True, "index": 1}

    expected = offset_from_mark(1000.0, 2000.0, 0.0, 2000.0, "Syria", _REGION)
    assert expected is not None
    assert _mark_xz(memory) == pytest.approx(expected)
    assert len(runner._mark_heights_incoming) == 1


def test_falls_back_to_live_ownship(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(body, "load_only_region", lambda _conn: _REGION)
    runner = _runner(live_xz=(9000.0, -500.0), db_dir=tmp_path)
    memory = MissionMemory()
    ops = _mark_ops_fn(memory, runner, CrewConsole(store=ContactStore()))
    assert ops.from_here is not None

    assert ops.from_here(90, 1500) == {"ok": True, "index": 1}

    expected = offset_from_mark(9000.0, -500.0, 90.0, 1500.0, "Syria", _REGION)
    assert expected is not None
    assert _mark_xz(memory) == pytest.approx(expected)


def test_not_ready_before_the_first_poll() -> None:
    ops = _mark_ops_fn(
        MissionMemory(), _runner(live_xz=None), CrewConsole(store=ContactStore())
    )
    assert ops.from_here is not None
    assert ops.from_here(0, 2000) == {"ok": False, "reason": "NOT_READY"}


def _run_shipped(
    slots: dict[str, Any], result: dict[str, object], calls: list[tuple[int, int]]
) -> list[str]:
    def unused(*_args: object) -> dict[str, object]:
        return {"ok": False, "reason": "NOT_READY"}

    def from_here(bearing_deg: int, distance_m: int) -> dict[str, object]:
        calls.append((bearing_deg, distance_m))
        return result

    ops = MarkActionOps(
        here=unused,
        target=unused,
        target_referent=unused,
        exists=unused,
        from_mark=unused,
        from_waypoint=unused,
        snail=unused,
        fly_to=unused,
        from_here=from_here,
    )
    console = CrewConsole(store=ContactStore())
    ctx = ActionContext(console=console, mark_ops=ops)
    sandbox = RuleSandbox()
    rule_set = RuleSet.load(DEFAULT_RULES_DIR, sandbox, ACTION_NAMESPACES, ctx)
    outcome = run_rule(rule_set, "set_mark_bearing", slots, sandbox)
    assert outcome.error is False, outcome.lines
    return list(outcome.lines)


def test_shipped_rule_marks_and_reads_back() -> None:
    calls: list[tuple[int, int]] = []
    lines = _run_shipped(
        {"anchor": "bearing", "bearing_deg": 0, "distance": 2000},
        {"ok": True, "index": 3},
        calls,
    )
    assert calls == [(0, 2000)]
    assert lines == ["mark 3."]


def test_shipped_rule_off_map_is_unable() -> None:
    lines = _run_shipped(
        {"anchor": "bearing", "bearing_deg": 45, "distance": 900_000},
        {"ok": False, "reason": "OFF_MAP"},
        [],
    )
    assert len(lines) == 1 and lines[0].lower().startswith("unable")
