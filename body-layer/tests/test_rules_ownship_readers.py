"""`param.ownship_attitude()` / `param.ownship_velocity()` (BL-B189)."""

from __future__ import annotations

import pytest

from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from perception.source import OwnshipState
from rules.actions import PARAMS, ActionContext


def _state(t: float, x: float, z: float, alt: float, **kw: float) -> OwnshipState:
    return OwnshipState(
        t_sim=t,
        x=x,
        z=z,
        alt_m=alt,
        heading_true_deg=kw.get("heading", 0.0),
        pitch_deg=kw.get("pitch", 0.0),
        bank_deg=kw.get("bank", 0.0),
    )


def _ctx(now: OwnshipState | None, before: OwnshipState | None) -> ActionContext:
    return ActionContext(
        console=CrewConsole(store=ContactStore()),
        ownship_pair=lambda: (before, now),
    )


def test_bare_context_reads_nil() -> None:
    ctx = ActionContext(console=CrewConsole(store=ContactStore()))
    assert PARAMS["ownship_attitude"](ctx) is None
    assert PARAMS["ownship_velocity"](ctx) is None


def test_attitude() -> None:
    now = _state(1.0, 0, 0, 0, heading=90.0, pitch=5.0, bank=-12.0)
    assert PARAMS["ownship_attitude"](_ctx(now, None)) == {
        "heading_deg": 90.0,
        "pitch_deg": 5.0,
        "bank_deg": -12.0,
    }
    assert PARAMS["ownship_attitude"](_ctx(None, None)) is None


def test_velocity_is_latest_delta_unsmoothed() -> None:
    before = _state(10.0, 100.0, 200.0, 50.0)
    now = _state(11.0, 130.0, 160.0, 53.0)
    assert PARAMS["ownship_velocity"](_ctx(now, before)) == {
        "x": 30.0,
        "y": 3.0,
        "z": -40.0,
    }


def test_velocity_scales_by_sim_time_gap() -> None:
    before = _state(10.0, 0.0, 0.0, 0.0)
    now = _state(10.5, 10.0, 0.0, 0.0)
    assert PARAMS["ownship_velocity"](_ctx(now, before)) == {
        "x": 20.0,
        "y": 0.0,
        "z": 0.0,
    }


@pytest.mark.parametrize("dt", [0.0, -1.0])
def test_velocity_nil_without_forward_time(dt: float) -> None:
    before = _state(10.0, 0.0, 0.0, 0.0)
    now = _state(10.0 + dt, 5.0, 0.0, 0.0)
    assert PARAMS["ownship_velocity"](_ctx(now, before)) is None


def test_velocity_nil_with_one_snapshot() -> None:
    assert PARAMS["ownship_velocity"](_ctx(_state(1.0, 0, 0, 0), None)) is None


def test_attitude_and_velocity_read_one_coherent_pair() -> None:
    """Both readers take one `ownship_pair()` call each, never separate samples."""
    calls: list[str] = []
    a, b = _state(1.0, 0, 0, 0), _state(2.0, 10, 0, 0)

    def pair() -> tuple[OwnshipState | None, OwnshipState | None]:
        calls.append("read")
        return (a, b)

    ctx = ActionContext(console=CrewConsole(store=ContactStore()), ownship_pair=pair)
    assert PARAMS["ownship_velocity"](ctx) == {"x": 10.0, "y": 0.0, "z": 0.0}
    assert len(calls) == 1
