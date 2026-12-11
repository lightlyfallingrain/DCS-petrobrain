"""`plans/set-mark/plan.md` Stage 3 -- `ConsolePerceptionRunner.
ownship_history` (the PTT-release ring buffer) and `body.
ownship_at_or_before`."""

from __future__ import annotations

from collections import deque
from typing import Any

from test_body import FakeAircraftClient

import body as body_module
from body import ConsolePerceptionRunner, ownship_at_or_before
from perception.source import Observation, OwnshipState


class _FakeSource:
    def poll(self, now_sim: float, ownship_state: OwnshipState) -> list[Observation]:
        return []

    def reset_for_new_mission(self) -> None:
        return None


def _telemetry(x: float, z: float) -> dict[str, Any]:
    return {
        "dcs_model_time_s": 200.0,
        "position_x_m": x,
        "position_y_m": 400.0,
        "position_z_m": z,
        "heading_true_rad": 0.0,
        "pitch_rad": 0.0,
        "bank_rad": 0.0,
        "altitude_msl_m": 350.0,
        "altitude_agl_m": 350.0,
    }


def test_run_once_appends_one_ownship_history_sample_per_poll(
    monkeypatch: Any,
) -> None:
    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(_telemetry(1000.0, 2000.0)),  # type: ignore[arg-type]
        sources=[_FakeSource()],
    )
    monkeypatch.setattr(body_module.time, "time", lambda: 111.0)
    runner.run_once()
    assert list(runner.ownship_history) == [(111.0, 1000.0, 2000.0)]


def test_ownship_history_is_bounded_at_ownship_history_depth() -> None:
    runner = ConsolePerceptionRunner(
        aircraft_client=FakeAircraftClient(_telemetry(0.0, 0.0)),  # type: ignore[arg-type]
        sources=[_FakeSource()],
    )
    for _ in range(body_module.OWNSHIP_HISTORY_DEPTH + 5):
        runner.run_once()
    assert len(runner.ownship_history) == body_module.OWNSHIP_HISTORY_DEPTH


def test_ownship_at_or_before_empty_history_is_none() -> None:
    assert ownship_at_or_before(deque(), 10.0) is None


def test_ownship_at_or_before_picks_the_newest_sample_at_or_before() -> None:
    history: deque[tuple[float, float, float]] = deque(
        [(10.0, 1.0, 1.0), (20.0, 2.0, 2.0), (30.0, 3.0, 3.0)]
    )
    assert ownship_at_or_before(history, 25.0) == (2.0, 2.0)
    assert ownship_at_or_before(history, 20.0) == (2.0, 2.0)
    assert ownship_at_or_before(history, 30.0) == (3.0, 3.0)


def test_ownship_at_or_before_falls_back_to_oldest_when_everything_is_newer() -> None:
    history: deque[tuple[float, float, float]] = deque(
        [(10.0, 1.0, 1.0), (20.0, 2.0, 2.0)]
    )
    assert ownship_at_or_before(history, 5.0) == (1.0, 1.0)


def test_ownship_at_or_before_exact_match() -> None:
    history: deque[tuple[float, float, float]] = deque([(10.0, 1.0, 1.0)])
    assert ownship_at_or_before(history, 10.0) == (1.0, 1.0)
