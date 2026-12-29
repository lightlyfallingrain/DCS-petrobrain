"""BL-21 stage 2f review, point 6: the Mi-8's profile (`flight_profile.lua`'s
`PROFILES["Mi-8MT"]`) is built from the Mi-24P's by `profile_with` (a deep copy plus named
overrides), never by pasting and editing a copy of the Mi-24P's ~1000 lines. These tests run the
real `flight_profile.lua` in a Lua interpreter and prove no table is shared between the two
profiles -- mutating one must never change the other -- plus that the Mi-24P's own values stay
bit-identical and the Mi-8's overrides (point 1/4/5 fixes) land as intended.

A DCS World video game add-on: the aircraft are the simulated Mi-24P and Mi-8MTV2; no real
hardware. Skips without a Lua interpreter on `PATH`.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

_PROFILE_LUA = (
    Path(__file__).resolve().parent.parent
    / "dcs-export"
    / "Petrobrain"
    / "flight_profile.lua"
)
_EXEC_TOOLS: tuple[str, ...] = ("luajit", "lua5.5", "lua5.1", "lua")


def _run(driver: str) -> list[str]:
    exe = next((p for t in _EXEC_TOOLS if (p := shutil.which(t))), None)
    if exe is None:
        pytest.skip("no Lua interpreter on PATH")
    script = f'local M = dofile("{_PROFILE_LUA.as_posix()}")\n{driver}'
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".lua", delete=False, encoding="utf-8"
    ) as handle:
        handle.write(script)
        path = handle.name
    try:
        result = subprocess.run(
            [exe, path], capture_output=True, text=True, check=False, timeout=60
        )
    finally:
        Path(path).unlink(missing_ok=True)
    assert result.returncode == 0, result.stderr
    return result.stdout.split()


def test_mutating_the_mi8_profiles_table_never_touches_the_mi24p() -> None:
    """A nested table inside the Mi-8's profile (`one_law.alpha_level_table`) is a different
    Lua table object from the Mi-24P's own -- mutating one must not move the other."""
    out = _run(
        """
local p8 = M.PROFILES["Mi-8MT"]
local p24 = M.PROFILES["Mi-24P"]
print(p8.one_law.alpha_level_table == p24.one_law.alpha_level_table)
local before24 = p24.one_law.alpha_level_table[1][2]
p8.one_law.alpha_level_table[1][2] = -999.0
print(p24.one_law.alpha_level_table[1][2] == before24)
local before8 = p8.one_law.a_p
p24.one_law.a_p = -999.0
print(p8.one_law.a_p == before8)
"""
    )
    same_table, mi24p_untouched, mi8_untouched = out
    assert same_table == "false"
    assert mi24p_untouched == "true"
    assert mi8_untouched == "true"


def test_mi24p_values_stay_bit_identical() -> None:
    """Regression guard: the Mi-24P's own carried values, as documented in its own module
    header (`flight_profile.lua`), must never shift from building the Mi-8's profile."""
    out = _run(
        """
local p = M.PROFILES["Mi-24P"]
print(p.one_law.a_p, p.one_law.a_r, p.one_law.lift_cell, p.one_law.rpm_zero_pct,
    p.one_law.beta_rest_a, p.one_law.beta_rest_b, p.write_bias_seed.pedals,
    p.one_law.best_climb_kmh, p.one_law.handback_vrs_sink_mps)
"""
    )
    a_p, a_r, lift_cell, rpm_zero, beta_a, beta_b, pedal_bias, best_climb, vrs_sink = (
        float(x) for x in out
    )
    assert a_p == 29.0
    assert a_r == 60.0
    assert lift_cell == 6.5
    assert rpm_zero == 88.0
    assert beta_a == 256000.0
    assert beta_b == -4.3
    assert pedal_bias == 0.32
    assert best_climb == 135.0
    assert vrs_sink == 6.0


def test_mi8_a_p_a_r_do_not_double_count_the_load_cell() -> None:
    """Point 1-fix: the law computes `k_v(V) * (a_p + b_p*load)` for pitch and `a_r +
    b_r*load` for roll (`flight_law_one.lua`'s own `cells`); at load 1.0 g this must equal the
    third flight's own measured total (rad/s^2 -> deg/s^2), not that total plus `b_p`/`b_r`
    again on top."""
    out = _run(
        """
local p = M.PROFILES["Mi-8MT"].one_law
local function interp(tbl, x)
    if x <= tbl[1][1] then return tbl[1][2] end
    for i = 2, #tbl do
        if x <= tbl[i][1] then
            local x0, y0, x1, y1 = tbl[i - 1][1], tbl[i - 1][2], tbl[i][1], tbl[i][2]
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        end
    end
    return tbl[#tbl][2]
end
local n = 1.0
for _, v in ipairs({ 100.0, 150.0, 200.0 }) do
    local gp = interp(p.k_v_table, v) * (p.a_p + p.b_p * n)
    local gr = p.a_r + p.b_r * n
    print(gp, gr)
end
"""
    )
    vals = [float(x) for x in out]
    gp100, gr100, gp150, gr150, gp200, gr200 = vals
    measured_p = {100.0: 2.6 * 57.29578, 150.0: 2.6 * 57.29578, 200.0: 2.2 * 57.29578}
    assert gp100 == pytest.approx(measured_p[100.0], abs=0.1)
    assert gp150 == pytest.approx(measured_p[150.0], abs=0.1)
    assert gp200 == pytest.approx(measured_p[200.0], abs=0.1)
    # Roll has no speed-scaling cell in the law: a single constant stands in for three
    # measured totals (149.0/269.3/280.8 deg/s^2) -- it must equal their mean, not any one
    # of them plus a second helping of `b_r`.
    assert gr100 == gr150 == gr200
    assert gr100 == pytest.approx((2.6 + 4.7 + 4.9) / 3.0 * 57.29578, abs=0.5)


def test_mi8_profile_never_shares_the_mi24ps_write_bias_seed_table() -> None:
    """The Mi-8's `write_bias_seed = {}` override must be its own empty table, not an alias of
    the Mi-24P's `{ pedals = 0.32 }` left half-overwritten."""
    out = _run(
        """
local p8 = M.PROFILES["Mi-8MT"]
local p24 = M.PROFILES["Mi-24P"]
print(p8.write_bias_seed == p24.write_bias_seed)
print(next(p8.write_bias_seed) == nil)
print(p24.write_bias_seed.pedals)
"""
    )
    same, empty, mi24p_pedal = out
    assert same == "false"
    assert empty == "true"
    assert float(mi24p_pedal) == 0.32
