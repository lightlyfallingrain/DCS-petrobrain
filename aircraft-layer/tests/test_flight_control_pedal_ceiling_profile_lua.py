"""`pedal_ceiling_gate` / `learn_pedal_ceiling` read the `profile` they are
handed, not `flight_profile.ACTIVE` (BL-B154 amendment 15 review: D15-1 named
only the seam's two lines, and these two functions had picked up an unscoped
`ACTIVE` read; harmless while the sole caller passes ACTIVE, wrong the moment
it passes anything else). A DCS World video game add-on: the aircraft is the
simulated Mi-24P.

The two local functions are extracted textually and run in a minimal chunk
whose `flight_profile.ACTIVE` seed (1.0) differs from the passed profile's
(0.5), so only a function reading its `profile` argument can produce the
asserted result.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

_FLIGHT_CONTROL_LUA = (
    Path(__file__).resolve().parent.parent
    / "dcs-export"
    / "Petrobrain"
    / "flight_control.lua"
)
_EXEC_TOOLS: tuple[str, ...] = ("luajit", "lua5.5", "lua5.1", "lua")


def _extract(name: str) -> str:
    text = _FLIGHT_CONTROL_LUA.read_text(encoding="utf-8")
    start = re.search(rf"local function {name}\(", text)
    assert start is not None, f"{name} not found"
    depth = 1
    for tok in re.finditer(
        r"--[^\n]*|\b(function|if|for|while|end)\b", text[start.end() :]
    ):
        kw = tok.group(1)
        if kw is None:
            continue
        depth += -1 if kw == "end" else 1
        if depth == 0:
            return text[start.start() : start.end() + tok.end()]
    raise AssertionError(f"unbalanced body for {name}")


def _run(driver: str) -> list[str]:
    exe = next((p for t in _EXEC_TOOLS if (p := shutil.which(t))), None)
    if exe is None:
        pytest.skip("no Lua interpreter on PATH")
    chunk = "\n".join(
        [
            (
                "flight_profile = { ACTIVE = { pedal_ceiling_seed_positive = 1.0,"
                " pedal_ceiling_seed_negative = -1.0 } }"
            ),
            "local fc_pedal_ceiling = {}",
            "local fc_write_bias_anchor = {}",
            "local fc_last_command = { pedals = 0.8 }",
            _extract("law_clamp"),
            _extract("law_is_finite"),
            _extract("pedal_ceiling_gate"),
            _extract("learn_pedal_ceiling"),
            driver,
        ]
    )
    result = subprocess.run(
        [exe, "-"], input=chunk, capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


_PROFILE = """
local profile = {
    pedal_ceiling_seed_positive = 0.5, pedal_ceiling_seed_negative = -0.5,
    pedal_ceiling_margin = 0.05, write_bias_settle_band = 0.02,
    write_bias_settle_s = 1.0, pedal_ceiling_tau_s = 10.0,
    pedal_ceiling_bound_lo = 0.3, pedal_ceiling_bound_hi = 1.0,
}
"""


def test_gate_judges_the_pin_against_the_passed_profiles_seed() -> None:
    # p_meas 0.5 is at the profile's seed (0.5) but far under ACTIVE's (1.0):
    # reading ACTIVE returns false at the margin test, both calls.
    lines = _run(
        _PROFILE
        + """
local first = pedal_ceiling_gate(0.5, 1.0, 10.0, profile)
local second = pedal_ceiling_gate(0.5, 1.0, 12.0, profile)
print(tostring(first), tostring(second))
"""
    )
    assert lines == ["false\ttrue"]


def test_learner_steps_from_the_passed_profiles_seed() -> None:
    lines = _run(
        _PROFILE
        + """
learn_pedal_ceiling(0.9, 0.1, profile)
print(string.format("%.6f", fc_pedal_ceiling.positive))
learn_pedal_ceiling(-0.9, 0.1, profile)
print(string.format("%.6f", fc_pedal_ceiling.negative))
"""
    )
    # cur 0.5 + 0.01 * (0.9 - 0.5); ACTIVE's 1.0 would give 0.999.
    assert float(lines[0]) == pytest.approx(0.504, abs=1e-6)
    assert float(lines[1]) == pytest.approx(-0.504, abs=1e-6)
