"""`tools/flight_test.py` (testing aid; DCS World video game add-on): the measured-IAS
fallback and the `law` command's own input check. The rest of the tool talks to a live
collector and is exercised in flight, not here."""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

_TOOL = Path(__file__).resolve().parent.parent / "tools" / "flight_test.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("flight_test_tool", _TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["flight_test_tool"] = module
    spec.loader.exec_module(module)
    return module


ft = _load()


def test_with_ias_falls_back_to_the_measured_speed() -> None:
    row: dict[str, Any] = {"ias": None, "m_ias": 50.0}
    assert ft.with_ias(row)["ias"] == pytest.approx(180.0)


def test_with_ias_reads_the_measured_speed_alone() -> None:
    """The trace's own `ias` is not read."""
    row: dict[str, Any] = {"ias": 200.0, "m_ias": 50.0}
    assert ft.with_ias(row)["ias"] == pytest.approx(180.0)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, True, "50", None])
def test_with_ias_never_turns_a_non_finite_speed_into_a_number(bad: object) -> None:
    """A non-finite or non-numeric `m_ias` leaves `ias` empty, so the guard and the settle
    check see "no speed" rather than a confident wrong one."""
    row: dict[str, Any] = {"m_ias": bad, "ias": 200.0}
    assert ft.with_ias(row).get("ias") is None


@pytest.mark.parametrize("value", [None, math.nan, math.inf, -math.inf])
def test_law_refuses_a_missing_or_non_finite_value_before_sending(
    value: float | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[object] = []
    monkeypatch.setattr(ft, "_call", lambda *a: sent.append(a))
    with pytest.raises(SystemExit):
        ft.cmd_law(argparse.Namespace(key="k_rate_pitch", value=value))
    assert sent == []


def _row(**over: Any) -> dict[str, Any]:
    row = {
        "t": 1.0,
        "mode": "active",
        "pitch": 0.0,
        "bank": 0.0,
        "v_u": 0.0,
        "thetadot": 0.0,
        "psidot": 0.0,
        "m_agl": 500.0,
        "m_ias": 27.8,
        "vg": 27.8,
    }
    result: dict[str, Any] = ft.with_ias({**row, **over})
    return result


@pytest.mark.parametrize(
    "over, gazelle, trips",
    [
        # Over his own 30 deg of turn bank, under his 45 deg hand-back.
        ({"bank": 40.0}, True, True),
        ({"bank": 40.0}, False, False),
        ({"bank": -40.0}, True, True),
        ({"bank": 33.0}, True, False),
        ({"pitch": -27.0}, True, True),
        ({"pitch": -27.0}, False, False),
        # 10 km/h over the ground, 3.5 m/s sink: under his own 4.5 m/s hand-back.
        ({"vg": 2.8, "v_u": -3.5}, True, True),
        ({"vg": 2.8, "m_ias": 2.8, "v_u": -3.5}, False, False),
        ({"vg": 2.8, "v_u": -2.0}, True, False),
        ({"m_agl": 290.0}, True, True),
        ({"tq": 95.0}, True, True),
        ({"tq": 95.0}, False, False),
        ({"tq": 93.6, "tq_lit": False}, True, False),
        ({"tq": 91.0}, True, False),
        ({"tq": 91.0, "vg": 5.0}, True, True),
        ({"tq_lit": True}, True, True),
        ({"tq_lit": "true"}, True, True),
    ],
)
def test_goal_watch_asks_for_recovery_speed_once(
    over: dict[str, Any], gazelle: bool, trips: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    tool = _load()
    if gazelle:
        tool._set_gazelle()
    said: list[str] = []
    calls: list[object] = []
    monkeypatch.setattr(tool, "latest", lambda: _row(**over))
    monkeypatch.setattr(tool, "send", lambda text, *_: said.append(text))
    monkeypatch.setattr(tool, "_call", lambda *a: calls.append(a))
    with tool.GoalWatch(300.0) as watch:
        time.sleep(0.6)
        if trips:
            with pytest.raises(tool.Aborted):
                watch.check()
        else:
            watch.check()
    assert said == (["speed one zero zero"] if trips else [])
    assert calls == []


@pytest.mark.parametrize(
    "over, expected",
    [
        ({"tq": 92.0, "vg": 5.0}, []),
        ({"tq": 95.0, "vg": 5.0}, ["speed six zero"]),
        ({"tq": 95.0, "vg": 22.0}, ["speed eight zero"]),
        ({"m_alt": 496.0, "vg": 5.0}, []),
        ({"m_alt": 494.0, "vg": 5.0}, ["speed six zero"]),
        ({"pitch": -19.0, "vg": 15.0}, []),
        ({"pitch": -26.0, "vg": 25.0}, ["speed nine zero"]),
    ],
)
def test_brisk_watch_keeps_the_speed_flown(
    over: dict[str, Any], expected: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    tool = _load()
    tool._set_gazelle()
    said: list[str] = []
    monkeypatch.setattr(tool, "latest", lambda: _row(**{"m_alt": 500.0, **over}))
    monkeypatch.setattr(tool, "send", lambda text, *_: said.append(text))
    with tool.GoalWatch(300.0, _row(m_alt=500.0)):
        time.sleep(0.4)
    assert said == expected


def test_brisk_trip_asks_for_recovery_when_the_next_read_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tool = _load()
    tool._set_gazelle()
    rows = [_row(tq=95.0, vg=22.0)]
    said: list[str] = []

    def latest() -> dict[str, Any]:
        if not rows:
            raise SystemExit("cannot reach the collector")
        return rows.pop()

    monkeypatch.setattr(tool, "latest", latest)
    monkeypatch.setattr(tool, "send", lambda text, *_: said.append(text))
    with tool.GoalWatch(300.0, _row(m_alt=500.0)):
        time.sleep(0.4)
    assert said == ["speed eight zero"]


def test_held_goal_marks_its_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    tool = _load()
    monkeypatch.setattr(tool, "latest", lambda: _row(out_collective=0.0))
    monkeypatch.setattr(tool, "say", lambda *_, **__: [])
    monkeypatch.setattr(tool, "session_dir", lambda *_: tmp_path)
    monkeypatch.setattr(tool, "SETTLE_S", 0.1)
    monkeypatch.setattr(
        sys, "argv", ["x", "--gazelle", "goal", "--speed", "100", "--hold", "0.3"]
    )
    tool.main()
    (line,) = (tmp_path / "events.jsonl").read_text().splitlines()
    marked = json.loads(line)
    assert (marked["op"], marked["result"]) == ("goal", "ok")
    assert marked["params"]["speed"] == 100.0


def test_nothing_is_sent_after_a_tripped_watch_asked_for_recovery(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A trip while the goal's phrases are still going out: the recovery speed is last."""
    tool = _load()
    sent: list[str] = []
    tokens = {"fly": "turn_heading", "alt": "set_altitude", "spe": "set_speed"}

    def call(_url: str, body: Any = None) -> Any:
        if body is None:
            return {"said": []}
        sent.append(body["text"])
        return {
            "token": tokens[body["text"][:3]],
            "slots": {"heading_deg": 90.0, "altitude_m": 500.0},
        }

    monkeypatch.setattr(tool, "_call", call)
    monkeypatch.setattr(tool, "_adapter", lambda: "http://adapter")
    monkeypatch.setattr(tool, "latest", lambda: _row(bank=40.0))
    monkeypatch.setattr(tool, "session_dir", lambda *_: tmp_path)
    goal = ["goal", "--hdg", "90", "--agl", "500", "--speed", "60", "--hold", "5"]
    monkeypatch.setattr(sys, "argv", ["x", "--gazelle", *goal])
    with pytest.raises(SystemExit):
        tool.main()
    assert sent[-1] == "speed one zero zero"
    assert "speed six zero" not in sent


def test_a_late_read_is_tried_again_quickly(monkeypatch: pytest.MonkeyPatch) -> None:
    tool = _load()
    timeouts: list[float] = []

    def call(_url: str, _body: object = None, timeout: float = 5.0) -> Any:
        timeouts.append(timeout)
        if len(timeouts) < 3:
            raise SystemExit("cannot reach the collector: timed out")
        return {"rows": [{"t": 1.0, "m_ias": 10.0}]}

    monkeypatch.setattr(tool, "_collector", lambda: "http://collector")
    monkeypatch.setattr(tool, "_call", call)
    assert tool.latest()["t"] == 1.0
    assert timeouts == [tool.READ_TIMEOUT_S] * 3


def test_a_late_answer_ends_a_call_as_unreachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def late(*_: object, **__: object) -> Any:
        raise TimeoutError("timed out")

    monkeypatch.setattr("urllib.request.urlopen", late)
    with pytest.raises(SystemExit, match="cannot reach"):
        ft._call("http://collector/debug/trace")


def test_the_recovery_order_waits_for_no_read(monkeypatch: pytest.MonkeyPatch) -> None:
    urls: list[str] = []

    def call(url: str, *_: object, **__: object) -> Any:
        urls.append(url)
        return {"token": "set_speed"}

    monkeypatch.setenv("AUDIO_ADAPTER_IP", "127.0.0.1")
    monkeypatch.setattr(ft, "_call", call)
    ft.GoalWatch(0.0)._on_trip({"vg": 10.0})
    assert [u.rsplit("/", 1)[1] for u in urls] == ["say"]


def test_a_late_recovery_order_says_to_take_the_controls(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def late(*_: object, **__: object) -> Any:
        raise TimeoutError("timed out")

    monkeypatch.setenv("AUDIO_ADAPTER_IP", "127.0.0.1")
    monkeypatch.setenv("DCS_COLLECTOR_IP", "127.0.0.1")
    monkeypatch.setattr("urllib.request.urlopen", late)
    ft.GoalWatch(0.0)._on_trip({"vg": 10.0})
    assert "take the controls" in capsys.readouterr().out


def test_the_gazelle_guard_trips_on_a_fast_rotor() -> None:
    assert ft.gazelle_power_trip({"tq": 30.0, "rpm": 100.2}) is None
    assert ft.gazelle_power_trip({"tq": 30.0, "rpm": 103.0}) == "rotor 103.0 %"
    assert ft.gazelle_power_trip({"tq": 30.0, "rpm": None}) is None
