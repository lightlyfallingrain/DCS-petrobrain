"""BL-B154 Stage 0 (`plans/flight-law-one-law/plan.md`, sections 5 and 7): the selection seam
between today's law and the one law, driven through the whole `flight_control.lua` module.

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the "law" here is
the Lua code that flies the simulated Mi-24P for the player's AI copilot.

**Bit for bit off the seam.** `_RULES_DIGEST` is the SHA-256 of every `LoSetCommand` write in
`_DIGEST_DRIVER`'s scenario, recorded on the feature branch's base (`563f1e0a`, before Stage 0
touched `flight_control.lua`). Stage 0 adds estimator signals, trace fields, the seam and a
written-step aid; none of them may change what today's law writes, with the trace on or off, with
the aid loaded but not armed, or with the one-law flag present while no new law exists."""

from __future__ import annotations

import hashlib
from pathlib import Path

import test_flight_control_lua as module

_PETROBRAIN_DIR = Path(__file__).resolve().parent.parent / "dcs-export" / "Petrobrain"
_STEP_AID_LUA = _PETROBRAIN_DIR / "flight_step_aid.lua"
_SIGNALS_LUA = _PETROBRAIN_DIR / "flight_signals.lua"
_PROFILE_LUA = _PETROBRAIN_DIR / "flight_profile.lua"

#: Recorded on `563f1e0a` (the base of `feature/bl-b154-one-law`) with this file's
#: `_DIGEST_DRIVER`, before any Stage 0 change.
_RULES_DIGEST = "a658ee242679018e583a5a5452f8b313c605d41a804d499913c7f98863cbfb35"

#: A take at 200 km/h, five seconds of moving attitude, rates, speed and height, a height and a
#: heading change; the cockpit follows the written command each frame (so the write-bias learner
#: runs). Prints every frame's four writes at full precision.
_DIGEST_DRIVER = """
heading_rad = 0.0
ias_mps = 200.0 / 3.6
ap_seat = "pilot"
ap_parked = false
pilot_args.pitch = 0.10
pilot_args.roll = -0.05
pilot_args.collective = 0.20
pilot_args.pedals = 0.10
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.0)
local function fmt(v)
    if v == nil then return "nil" end
    return string.format("%.17g", v)
end
for i = 1, 600 do
    local t = i / 120.0
    pitch_rad = math.rad(2.0 * math.sin(t * 1.3))
    bank_rad = math.rad(3.0 * math.sin(t * 0.7))
    ang_z = math.rad(1.5 * math.cos(t * 1.3))
    ang_x = math.rad(2.0 * math.cos(t * 0.7))
    ang_y = math.rad(0.5 * math.sin(t * 2.1))
    vs_mps = 0.5 * math.sin(t * 0.9)
    agl_m = 300.0 + 3.0 * math.sin(t * 0.4)
    radar_dist = agl_m
    ias_mps = (200.0 + 5.0 * math.sin(t * 0.5)) / 3.6
    if i == 240 then set_desired(2, { alt_m = 350.0, alt_ref = "agl" }) end
    if i == 360 then set_desired(3, { heading_deg = 30.0 }) end
    written = {}
    flight_control.run_flight_control(t)
    print("W " .. i .. " " .. fmt(written[2001]) .. " " .. fmt(written[2002]) .. " "
        .. fmt(written[2003]) .. " " .. fmt(written[2087]))
    if written[2001] ~= nil then pilot_args.pitch = written[2001] end
    if written[2002] ~= nil then pilot_args.roll = written[2002] end
    if written[2003] ~= nil then pilot_args.pedals = -written[2003] end
    if written[2087] ~= nil then pilot_args.collective = -written[2087] end
end
"""


def _writes(
    driver_prefix: str = "", patches: dict[str, str] | None = None
) -> list[str]:
    lines = module._run(driver_prefix + _DIGEST_DRIVER, patches=patches)
    writes = [line for line in lines if line.startswith("W ")]
    assert len(writes) == 600, lines[:5]
    return writes


def _digest(writes: list[str]) -> str:
    return hashlib.sha256("\n".join(writes).encode("utf-8")).hexdigest()


def _lua_path(path: Path) -> str:
    return str(path).replace("\\", "/")


#: Patches the load-time flag read so the one-law flag file reads as present.
_ONE_LAW_ARMED = {
    "local ONE_LAW_ARMED = (function()": "local ONE_LAW_ARMED = true or (function()"
}

#: The trace on, its line built in full and then discarded (no `lfs` in the harness).
_TRACE_ON = {
    "local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true": (
        "local FLIGHT_TRACE_ENABLED = true"
    ),
    "flight_trace_log(format_trace_line(": "(function(line) end)(format_trace_line(",
}

#: The two new modules loaded the way `Export.lua` loads them, the profile's `one_law` block in
#: the harness's profile mirror, so the added signals are computed on every estimator step.
_NEW_MODULES = f"""
flight_signals = dofile("{_lua_path(_SIGNALS_LUA)}")
flight_step_aid = dofile("{_lua_path(_STEP_AID_LUA)}")
flight_profile.ACTIVE.one_law = dofile("{_lua_path(_PROFILE_LUA)}").PROFILES["Mi-24P"].one_law
"""


def test_todays_law_writes_bit_for_bit_with_the_flag_absent() -> None:
    writes = _writes()
    # The scenario does fly: the writes move away from the captured position.
    assert len({line.split(" ", 2)[2] for line in writes}) > 100
    assert _digest(writes) == _RULES_DIGEST


def test_the_digest_tells_a_changed_law_apart() -> None:
    """The counterfactual: the same scenario with the output stage's rate limit moved gives
    another digest, so an equal digest above is evidence, not a tautology."""
    changed = _writes(
        patches={
            "local OUTPUT_RATE_LIMIT_PER_S = 4.0": "local OUTPUT_RATE_LIMIT_PER_S = 0.5"
        }
    )
    assert _digest(changed) != _RULES_DIGEST


def test_bit_for_bit_with_the_new_modules_loaded_and_the_trace_on() -> None:
    """The added signals run on every estimator step, the written-step aid is loaded (not armed:
    no flag file in the harness) and the full trace line is built: the writes do not change."""
    assert _digest(_writes(_NEW_MODULES, patches=_TRACE_ON)) == _RULES_DIGEST


def test_bit_for_bit_with_the_flag_present_and_no_new_law() -> None:
    """Stage 0 has no new law behind the seam: with the flag file present, today's law flies --
    whether the module is absent or present without the three functions."""
    assert (
        _digest(_writes("flight_law_one = nil\n", patches=_ONE_LAW_ARMED))
        == _RULES_DIGEST
    )
    assert (
        _digest(_writes("flight_law_one = {}\n", patches=_ONE_LAW_ARMED))
        == _RULES_DIGEST
    )


#: A stand-in one law that records its calls. Its state has none of today's law's fields, so if
#: it were ever handed to today's `law_update` or `law_outputs` the harness would fail.
_FAKE_ONE_LAW = """
one_calls = { init_at_take = 0, update = 0, outputs = 0 }
flight_law_one = {
    init_at_take = function(measured, limits, command, seed, profile)
        one_calls.init_at_take = one_calls.init_at_take + 1
        return { fake = true, steps = 0 }
    end,
    update = function(state, dt, measured, limits, profile)
        one_calls.update = one_calls.update + 1
        return { fake = true, steps = state.steps + 1 }
    end,
    outputs = function(state, measured, profile)
        one_calls.outputs = one_calls.outputs + 1
        return { pitch = 0.0, roll = 0.0, pedals = 0.0, collective = 0.0 }
    end,
}
local function report(tag, t)
    flight_control.push_flight_control_state(t)
    print(tag .. " " .. one_calls.init_at_take .. " " .. one_calls.update .. " "
        .. one_calls.outputs .. " " .. sent_lines[#sent_lines])
end
ap_seat = "pilot"
ap_parked = false
heading_rad = 0.0
"""


def _reports(
    driver: str, patches: dict[str, str] | None = None
) -> dict[str, list[str]]:
    lines = module._run(_NEW_MODULES + _FAKE_ONE_LAW + driver, patches=patches)
    out: dict[str, list[str]] = {}
    for line in lines:
        tag, _, rest = line.partition(" ")
        if tag.startswith("R"):
            out[tag] = rest.split(" ", 3)
    return out


_TAKE_AT_200_THEN_SLOW = """
ias_mps = 200.0 / 3.6
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.0)
for i = 1, 30 do flight_control.run_flight_control(i * 0.05) end
report("R1", 1.5)
ias_mps = 50.0 / 3.6
for i = 31, 60 do flight_control.run_flight_control(i * 0.05) end
report("R2", 3.0)
flight_control.request_release(2)
report("R3", 3.0)
flight_control.request_take(3, 3.0)
for i = 61, 90 do flight_control.run_flight_control(i * 0.05) end
report("R4", 4.5)
"""


def test_the_flag_and_a_new_law_fly_the_new_law_for_the_whole_take() -> None:
    reports = _reports(_TAKE_AT_200_THEN_SLOW, patches=_ONE_LAW_ARMED)
    init, update, outputs, status = reports["R1"]
    assert (init, module._field(status, "fc_law_kind")) == ("1", "one")
    assert int(update) > 0 and int(outputs) > 0
    # Slowing to 50 km/h does not swap the law in the air.
    init, update2, _, status = reports["R2"]
    assert module._field(status, "fc_law_kind") == "one"
    assert int(update2) > int(update)
    # A release clears the kind with the law state.
    assert module._field(reports["R3"][3], "fc_law_kind") is None
    # The next take, at 50 km/h, is below `min_take_ias_kmh`: today's law, the stand-in untouched.
    init, update4, outputs4, status = reports["R4"]
    assert module._field(status, "fc_law_kind") == "rules"
    assert (init, update4) == ("1", update2)
    assert outputs4 == reports["R3"][2]


def test_without_the_flag_a_new_law_is_never_called() -> None:
    reports = _reports(_TAKE_AT_200_THEN_SLOW)
    for tag in ("R1", "R2", "R4"):
        init, update, outputs, status = reports[tag]
        assert (init, update, outputs) == ("0", "0", "0")
        assert module._field(status, "fc_law_kind") == "rules"


def test_a_profile_without_the_one_law_block_flies_todays_law() -> None:
    """No `one_law` block (no `min_take_ias_kmh` to check against): today's law, flag or not."""
    reports = _reports(
        "flight_profile.ACTIVE.one_law = nil\n" + _TAKE_AT_200_THEN_SLOW,
        patches=_ONE_LAW_ARMED,
    )
    init, _, _, status = reports["R1"]
    assert (init, module._field(status, "fc_law_kind")) == ("0", "rules")


_LAW_LUA = _PETROBRAIN_DIR / "flight_law_one.lua"

#: BL-B154 Stage 1: the real one law, loaded the way `Export.lua` loads it, with the whole
#: shipped profile (the harness's mirror carries only today's fields).
_REAL_ONE_LAW = f"""
flight_law_one = dofile("{_lua_path(_LAW_LUA)}")
flight_profile.ACTIVE = dofile("{_lua_path(_PROFILE_LUA)}").PROFILES["Mi-24P"]
ap_seat = "pilot"
ap_parked = false
heading_rad = 0.0
ias_mps = 200.0 / 3.6
local function finite(v) return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge end
local function report(tag, t)
    flight_control.push_flight_control_state(t)
    print(tag .. " " .. sent_lines[#sent_lines])
end
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.0)
local all_finite, n_writes = true, 0
for i = 1, 90 do
    written = {{}}
    flight_control.run_flight_control(i * 0.04)
    for _, cmd in ipairs({{ 2001, 2002, 2003, 2087 }}) do
        if written[cmd] ~= nil then
            n_writes = n_writes + 1
            if not finite(written[cmd]) then all_finite = false end
        end
    end
end
print("W " .. tostring(all_finite) .. " " .. n_writes)
report("R1", 3.6)
"""


def _one_law_lines(after: str) -> dict[str, str]:
    lines = module._run(
        _NEW_MODULES + _SIGNAL_MOCKS + _REAL_ONE_LAW + after, patches=_ONE_LAW_ARMED
    )
    out = {}
    for line in lines:
        tag, _, rest = line.partition(" ")
        if tag in ("W", "R1", "R2"):
            out[tag] = rest
    return out


def test_the_one_law_flies_a_take_through_the_seam() -> None:
    """Stage 1: with the flag and the real module, a take at 200 km/h is the one law's, and it
    writes a finite command on every axis every frame."""
    out = _one_law_lines("")
    all_finite, n_writes = out["W"].split()
    assert all_finite == "true" and int(n_writes) == 4 * 90
    assert module._field(out["R1"], "fc_law_kind") == "one"
    assert module._field(out["R1"], "fc_mode") == "active"


def test_the_one_law_hands_back_through_the_existing_release() -> None:
    """Section 3, U71: the nose beyond 30 deg hands back in the same law step through
    `release_take`, with the threshold's own reason (which `flight_desired` turns into the
    urgent line's cause), and the law state and its kind are cleared with it."""
    out = _one_law_lines(
        """
pitch_rad = math.rad(31.0)
for i = 91, 95 do flight_control.run_flight_control(i * 0.04) end
report("R2", 3.8)
"""
    )
    status = out["R2"]
    assert module._field(status, "fc_mode") == "off"
    assert module._field(status, "fc_release_reason") == "handback_nose"
    assert module._field(status, "fc_law_kind") is None


def test_the_one_laws_trace_fields_close_its_trace_lines() -> None:
    """(i): while the one law flies, its own fields (the wanted body rates among them) end the
    law's part of every trace line, right after the Stage 0 fields (`run_flight_control` adds
    its own after that)."""
    lines = module._run(
        _NEW_MODULES + _SIGNAL_MOCKS + _REAL_ONE_LAW,
        patches={
            **_ONE_LAW_ARMED,
            "local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true": (
                "local FLIGHT_TRACE_ENABLED = true"
            ),
            "flight_trace_log(format_trace_line(": "print(format_trace_line(",
        },
    )
    active = [line for line in lines if line.startswith("t=") and " law=one " in line]
    assert active, lines[:3]
    for line in active:
        labels = [
            label for label, _ in module.TestFlightTraceLineS12Fields._pairs(line)
        ]
        assert labels.index("sa_off") < labels.index("ol_left") < labels.index("ol_hb")
        assert labels[labels.index("sa_off") + 1] == "ol_left"
        assert "ol_q_s" in labels


#: BL-B154 Stage 0: the fields appended after BL-B150 Stage 1's `u_c_rate_want=`.
_TRACE_STAGE0_LABELS: tuple[str, ...] = (
    "law",
    "fdt",
    "nfr",
    "m_ias",
    "m_tas",
    "m_agl",
    "m_alt",
    "psi",
    "pb",
    "qb",
    "rb",
    "ck_p",
    "ck_r",
    "ck_c",
    "ck_y",
    "qd",
    "pd",
    "rd",
    "au_lift",
    "n_hat",
    "aoa_hat",
    "cf_p",
    "cf_r",
    "cf_c",
    "cf_y",
    "rpm",
    "rpm_rate",
    "eng",
    "sa",
    "sa_axis",
    "sa_off",
)

#: The DCS reads the added signals need, which the shared harness does not mock: load factor,
#: angle of attack, vector velocity, and the rotor (42) and engine (40, 41) gauge args.
_SIGNAL_MOCKS = """
function LoGetAccelerationUnits() return { x = 0.0, y = 1.05, z = 0.0 } end
function LoGetAngleOfAttack() return 2.5 end
function LoGetVectorVelocity()
    return { x = ias_mps * math.cos(heading_rad), y = vs_mps, z = ias_mps * math.sin(heading_rad) }
end
local real_get_device = GetDevice
function GetDevice(id)
    local device = real_get_device(id)
    local read = device.get_argument_value
    device.get_argument_value = function(self, arg)
        if arg == 42 then return 0.86 end
        if arg == 40 then return 0.85 end
        if arg == 41 then return 0.87 end
        return read(self, arg)
    end
    return device
end
"""


def _stage0_trace_lines() -> list[str]:
    driver = _NEW_MODULES + _SIGNAL_MOCKS + module.TestFlightTraceLineS12Fields._DRIVER
    lines = module._run(
        driver,
        patches={
            "local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true": (
                "local FLIGHT_TRACE_ENABLED = true"
            ),
            "flight_trace_log(format_trace_line(": "print(format_trace_line(",
        },
    )
    trace = [line for line in lines if line.startswith("t=")]
    assert trace, lines[:5]
    return trace


def test_stage0_trace_fields_follow_u_c_rate_want_in_order() -> None:
    """Appended at the END of the law's part of the line, so every existing parser keeps
    working; the harness's `string.format` wrapper fails on a label without an argument."""
    for line in _stage0_trace_lines():
        pairs = module.TestFlightTraceLineS12Fields._pairs(line)
        labels = [label for label, _ in pairs]
        start = labels.index("u_c_rate_want") + 1
        assert tuple(labels[start : start + len(_TRACE_STAGE0_LABELS)]) == (
            _TRACE_STAGE0_LABELS
        )


def test_stage0_trace_fields_are_filled_on_an_active_line() -> None:
    lines = _stage0_trace_lines()
    values = dict(module.TestFlightTraceLineS12Fields._pairs(lines[-1]))
    assert values["law"] == "rules"
    assert int(values["nfr"]) >= 1
    for label in _TRACE_STAGE0_LABELS[1:-3]:
        if label == "nfr":
            continue
        assert values[label] != "nil", f"{label} is nil on an active line"
    assert abs(float(values["rpm"]) - 0.86 * 110.0) < 1e-3
    assert abs(float(values["eng"]) - 0.85 * 110.0) < 1e-3  # the lower engine
    assert float(values["rpm_rate"]) == 0.0
    assert abs(float(values["n_hat"]) - 1.05) < 1e-9
    # The written-step aid is loaded but not armed (no flag file in the harness).
    assert (values["sa"], values["sa_axis"], values["sa_off"]) == ("nil", "nil", "nil")
    # Before the take no law flies: `law=nil`.
    first = dict(module.TestFlightTraceLineS12Fields._pairs(lines[0]))
    assert first["law"] == "nil"


def test_cu_with_min_take_ias_0_a_take_at_50_is_the_one_laws() -> None:
    """Amendment 14 (plan 1.25 D14-1, test (cu)): `min_take_ias_kmh` is the take seam's one
    reader; with it at 0 (card 12 part B's in-flight key) the take at 50 km/h that flies today's
    law at the shipped 100 flies the one law."""
    reports = _reports(
        "flight_profile.ACTIVE.one_law.min_take_ias_kmh = 0.0\n"
        + _TAKE_AT_200_THEN_SLOW,
        patches=_ONE_LAW_ARMED,
    )
    assert module._field(reports["R4"][3], "fc_law_kind") == "one"


#: A stand-in one law whose third update is the speed-up for control (plan 1.25 D14-8): the
#: stored goal becomes 60 km/h and `speed_up_now` is set for that step only.
_SPEED_UP_LAW = """
ups = 0
flight_law_one = {
    init_at_take = function(measured, limits, command, seed, profile)
        return { speed_goal_mps = 0.0 }
    end,
    update = function(state, dt, measured, limits, profile)
        ups = ups + 1
        local nx = { speed_goal_mps = state.speed_goal_mps }
        if ups == 3 then nx.speed_goal_mps = 60.0 / 3.6; nx.speed_up_now = true end
        return nx
    end,
    outputs = function(state, measured, profile)
        return { pitch = 0.0, roll = 0.0, pedals = 0.0, collective = 0.0 }
    end,
}
ap_seat = "pilot"
ap_parked = false
heading_rad = 0.0
ias_mps = 120.0 / 3.6
flight_profile.ACTIVE.one_law.ped_stop_test = 0.1
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.0)
for i = 1, 30 do flight_control.run_flight_control(i * 0.05) end
print("STOP " .. tostring(flight_profile.ACTIVE.one_law.ped_stop_test))
print("DESIRED " .. tostring(desired.ias_kmh) .. " " .. tostring(ups))
"""


def test_the_speed_up_goes_to_the_desired_state_and_a_take_clears_the_stop_test() -> (
    None
):
    """Amendment 14 (plan 1.25 (4), Co-moving Fields): the step the one law's speed-up for
    control changes the stored speed goal, the same 60 km/h goes to the desired state (the
    status, the readback and an unpark carry it). And `ped_stop_test`, the testing aid (D14-11),
    is 0 again after a take."""
    lines = module._run(_NEW_MODULES + _SPEED_UP_LAW, patches=_ONE_LAW_ARMED)
    stop = next(line for line in lines if line.startswith("STOP "))
    desired = next(line for line in lines if line.startswith("DESIRED "))
    assert float(stop.split()[1]) == 0.0
    ias, ups = desired.split()[1:3]
    assert int(ups) >= 3
    assert float(ias) == 60.0


#: Amendment 15 (plan 1.26 D15-1, test (cx)): a stand-in one law that prints the right stop the
#: seam hands it at the take and on every update, with the stop never learnt (`fc_pedal_ceiling`
#: empty: the pedal never pinned).
_STOP_SEEN_LAW = """
flight_law_one = {
    init_at_take = function(measured, limits, command, seed, profile)
        print("TAKE " .. tostring(measured.pedal_ceiling_positive) .. " "
            .. tostring(measured.pedal_ceiling_negative))
        return {}
    end,
    update = function(state, dt, measured, limits, profile)
        print("SEEN " .. tostring(measured.pedal_ceiling_positive) .. " "
            .. tostring(measured.pedal_ceiling_negative))
        return {}
    end,
    outputs = function(state, measured, profile)
        return { pitch = 0.0, roll = 0.0, pedals = 0.0, collective = 0.0 }
    end,
}
ap_seat = "pilot"
ap_parked = false
heading_rad = 0.0
ias_mps = 200.0 / 3.6
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.0)
for i = 1, 10 do flight_control.run_flight_control(i * 0.05) end
print("SEED " .. tostring(flight_profile.ACTIVE.pedal_ceiling_seed_positive) .. " "
    .. tostring(flight_profile.ACTIVE.pedal_ceiling_seed_negative))
"""


def test_cx_the_seam_hands_the_one_law_the_seed_while_no_stop_is_learnt() -> None:
    """(cx), 1.26 D15-1: with the pedal never pinned the learnt stop is empty, and the seam now
    hands the profile's seed (the expression `pedal_ceiling_gate` already uses), at the take and
    on every step. Card 12 flew a whole flight on the empty value."""
    lines = module._run(_NEW_MODULES + _STOP_SEEN_LAW, patches=_ONE_LAW_ARMED)
    seed = next(line for line in lines if line.startswith("SEED ")).split()[1:]
    seen = [line.split()[1:] for line in lines if line.startswith(("TAKE ", "SEEN "))]
    assert len(seen) > 2
    assert all(pair == seed for pair in seen), (seed, seen[:3])
    assert "nil" not in seed


#: The real one law at 40 km/h (`min_take_ias_kmh` 0, card 12 part B's key), the stop never
#: learnt, the trace on.
_REAL_ONE_LAW_40 = _REAL_ONE_LAW.replace(
    "ias_mps = 200.0 / 3.6\n",
    "ias_mps = 40.0 / 3.6\nflight_profile.ACTIVE.one_law.min_take_ias_kmh = 0.0\n",
    1,
)


def test_cx_the_one_law_at_40_kmh_reads_pedal_left_from_the_seed() -> None:
    """(cx), through `flight_control.lua`'s real path: the one law at 40 km/h with no learnt stop
    has right pedal left on every row (the seed, 0.678, less its pedal), the pedal line is not
    the collective's limit, and the trace's `p_ceil+` still reads the learner: empty."""
    assert _REAL_ONE_LAW_40 != _REAL_ONE_LAW
    lines = module._run(
        _NEW_MODULES + _SIGNAL_MOCKS + _REAL_ONE_LAW_40,
        patches={
            **_ONE_LAW_ARMED,
            "local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true": (
                "local FLIGHT_TRACE_ENABLED = true"
            ),
            "flight_trace_log(format_trace_line(": "print(format_trace_line(",
        },
    )
    active = [line for line in lines if line.startswith("t=") and " law=one " in line]
    assert len(active) > 10, lines[:3]
    lams = []
    for line in active:
        values = dict(module.TestFlightTraceLineS12Fields._pairs(line))
        assert values["p_ceil+"] == "nil", line
        assert values["ol_ped_left"] != "nil", line
        assert 0.0 < float(values["ol_ped_left"]) <= 0.678 + 1.0, line
        assert values["ol_lim"] != "ped", line
        if values["ol_lam"] != "nil":
            lams.append(float(values["ol_lam"]))
    # The slow-flight content is in play (λ under 1 at 40 km/h).
    assert lams and max(lams) < 1.0
