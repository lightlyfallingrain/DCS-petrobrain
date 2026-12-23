"""The one law through the whole `flight_control.lua` frame loop (the only law): every take is the one law's, a take
with no law to fly is refused, the hand-back, the speed-up for control, the pedal stop handed to
the law, and the one law's trace fields.

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the "law" here is
the Lua code that flies the simulated Mi-24P for the player's AI copilot. Nothing here controls
real hardware.

The one law's own digest through the frame loop is `test_flight_control_one_law_gate.py`."""

from __future__ import annotations

from pathlib import Path

import test_flight_control_lua as module

from schema.flight_control import FlightControlState

_PETROBRAIN_DIR = Path(__file__).resolve().parent.parent / "dcs-export" / "Petrobrain"
_PROFILE_LUA = _PETROBRAIN_DIR / "flight_profile.lua"
_LAW_LUA = _PETROBRAIN_DIR / "flight_law_one.lua"


def _lua_path(path: Path) -> str:
    return str(path).replace("\\", "/")


_TRACE_PRINTED = {
    "local FLIGHT_TRACE_ENABLED = flight_trace_ok and flight_trace_check == true": (
        "local FLIGHT_TRACE_ENABLED = true"
    ),
    "flight_trace_log(format_trace_line(": "print(format_trace_line(",
}

#: A stand-in one law that records its calls.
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


def _reports(driver: str) -> dict[str, list[str]]:
    lines = module._run(_FAKE_ONE_LAW + driver)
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


def test_every_take_is_the_one_laws_for_the_whole_take() -> None:
    """Section 5's "the law for this whole take", and 1.28 (2): a take at 200 km/h is the one
    law's; slowing to 50 km/h does not swap the law in the air; the next take, at 50 km/h, is
    the one law's again."""
    reports = _reports(_TAKE_AT_200_THEN_SLOW)
    init, update, outputs, status = reports["R1"]
    assert (init, module._field(status, "fc_mode")) == ("1", "active")
    assert int(update) > 0 and int(outputs) > 0
    init, update2, _, status = reports["R2"]
    assert (init, module._field(status, "fc_mode")) == ("1", "active")
    assert int(update2) > int(update)
    assert module._field(reports["R3"][3], "fc_mode") == "off"
    init, update4, _, status = reports["R4"]
    assert (init, module._field(status, "fc_mode")) == ("2", "active")
    assert int(update4) > int(update2)


#: A voice take at 200 km/h with `__NO_LAW__` first; prints the take's answer, the writes on the
#: next frames and the status line.
_NO_LAW_VOICE = """
__NO_LAW__
ap_seat = "pilot"
ap_parked = false
ias_mps = 200.0 / 3.6
flight_control.run_flight_control(0.0)
local answer = flight_control.request_take(1, 0.0)
written = {}
for i = 1, 10 do flight_control.run_flight_control(i * 0.05) end
flight_control.push_flight_control_state(0.5)
print("A " .. tostring(type(answer) == "table" and answer.refused or answer))
print("W " .. tostring(next(written) == nil))
print("S " .. sent_lines[#sent_lines])
"""

#: The same with an unpark-take: armed by a lease while parked, then the wheel unparked.
_NO_LAW_UNPARK = """
__NO_LAW__
ap_seat = "pilot"
ap_parked = true
ias_mps = 200.0 / 3.6
flight_control.handle_flight_lease_command(
    '{"op":"flight_lease","epoch":1,'
    .. '"limits":{"on_ground_agl_threshold_m":10.0,"arm_lease_s":3.0}}', 0.0)
flight_control.run_flight_control(0.1)
written = {}
ap_parked = false
for i = 2, 10 do flight_control.run_flight_control(i * 0.1) end
flight_control.push_flight_control_state(1.0)
print("A nil")
print("W " .. tostring(next(written) == nil))
print("S " .. sent_lines[#sent_lines])
"""

_NO_LAW_CASES = (
    "flight_law_one = nil",
    "flight_law_one = { init_at_take = flight_law_one.init_at_take }",
    "flight_profile.ACTIVE.one_law = nil",
)


def _no_law(driver: str, no_law: str) -> tuple[str, str, str]:
    lines = module._run(driver.replace("__NO_LAW__", no_law))
    out = {line[0]: line[2:] for line in lines if line[:2] in ("A ", "W ", "S ")}
    return out["A"], out["W"], out["S"]


def test_a_voice_take_with_no_law_to_fly_is_refused() -> None:
    """1.28 (2): the module did not load, has not all three functions, or the profile has no
    `one_law` block: the take is refused before any control is captured, through the existing
    refusal ("precondition"), the cause `no_law` on the status line, and nothing is written."""
    for no_law in _NO_LAW_CASES:
        answer, nothing_written, status = _no_law(_NO_LAW_VOICE, no_law)
        assert answer == "precondition", no_law
        assert nothing_written == "true", no_law
        assert module._field(status, "fc_mode") == "off", no_law
        assert module._field(status, "fc_refuse_cause") == "no_law", no_law
    # The counterfactual: with the law there, the same take flies.
    answer, nothing_written, status = _no_law(_NO_LAW_VOICE, "")
    assert (answer, nothing_written) == ("pending", "false")
    assert module._field(status, "fc_mode") == "active"


def test_an_unpark_take_with_no_law_to_fly_is_refused() -> None:
    for no_law in _NO_LAW_CASES:
        _, nothing_written, status = _no_law(_NO_LAW_UNPARK, no_law)
        assert nothing_written == "true", no_law
        assert module._field(status, "fc_mode") == "off", no_law
        assert module._field(status, "fc_refuse_cause") == "no_law", no_law
    _, nothing_written, status = _no_law(_NO_LAW_UNPARK, "")
    assert nothing_written == "false"
    assert module._field(status, "fc_mode") == "active"


#: BL-B154 Stage 1: the real one law (the harness loads it), with the whole shipped profile.
_REAL_ONE_LAW = f"""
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
    lines = module._run(_REAL_ONE_LAW + after)
    out = {}
    for line in lines:
        tag, _, rest = line.partition(" ")
        if tag in ("W", "R1", "R2"):
            out[tag] = rest
    return out


def test_the_one_law_flies_a_take_through_the_seam() -> None:
    """Stage 1: a take at 200 km/h is the one law's, and it writes a finite command on every
    axis every frame."""
    out = _one_law_lines("")
    all_finite, n_writes = out["W"].split()
    assert all_finite == "true" and int(n_writes) == 4 * 90
    assert module._field(out["R1"], "fc_mode") == "active"


def test_the_one_law_hands_back_through_the_existing_release() -> None:
    """Section 3, U71: the nose beyond 30 deg hands back in the same law step through
    `release_take`, with the threshold's own reason (which `flight_desired` turns into the
    urgent line's cause)."""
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


def test_the_one_laws_trace_fields_close_its_trace_lines() -> None:
    """(i): while the one law flies, its own fields (the wanted body rates among them) end the
    law's part of every trace line, right after the Stage 0 fields (`run_flight_control` adds
    its own after that)."""
    lines = module._run(_REAL_ONE_LAW, patches=_TRACE_PRINTED)
    active = [line for line in lines if line.startswith("t=") and " law=one " in line]
    assert active, lines[:3]
    for line in active:
        labels = [
            label for label, _ in module.TestFlightTraceLineS12Fields._pairs(line)
        ]
        assert labels.index("sa_off") < labels.index("ol_left") < labels.index("ol_hb")
        assert labels[labels.index("sa_off") + 1] == "ol_left"
        assert "ol_q_s" in labels


#: BL-B154 Stage 0: the fields appended after the frame's own (since Stage 8, after `tf_offset=`).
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


def _stage0_trace_lines() -> list[str]:
    lines = module._run(
        module.TestFlightTraceLineS12Fields._DRIVER, patches=_TRACE_PRINTED
    )
    trace = [line for line in lines if line.startswith("t=")]
    assert trace, lines[:5]
    return trace


def test_stage0_trace_fields_follow_the_frame_fields_in_order() -> None:
    """Appended after the frame's own fields; the harness's `string.format` wrapper fails on a
    label without an argument."""
    for line in _stage0_trace_lines():
        pairs = module.TestFlightTraceLineS12Fields._pairs(line)
        labels = [label for label, _ in pairs]
        start = labels.index("tf_offset") + 1
        assert tuple(labels[start : start + len(_TRACE_STAGE0_LABELS)]) == (
            _TRACE_STAGE0_LABELS
        )


def test_stage0_trace_fields_are_filled_on_an_active_line() -> None:
    lines = _stage0_trace_lines()
    values = dict(module.TestFlightTraceLineS12Fields._pairs(lines[-1]))
    assert values["law"] == "one"
    assert int(values["nfr"]) >= 1
    for label in _TRACE_STAGE0_LABELS[1:-3]:
        if label == "nfr":
            continue
        assert values[label] != "nil", f"{label} is nil on an active line"
    assert abs(float(values["rpm"]) - 0.86 * 110.0) < 1e-3
    assert abs(float(values["eng"]) - 0.85 * 110.0) < 1e-3  # the lower engine
    assert float(values["rpm_rate"]) == 0.0
    assert abs(float(values["n_hat"]) - 1.05) < 1e-9
    # The written-step aid is not loaded in this harness.
    assert (values["sa"], values["sa_axis"], values["sa_off"]) == ("nil", "nil", "nil")
    # Before the take no law flies: `law=nil`.
    first = dict(module.TestFlightTraceLineS12Fields._pairs(lines[0]))
    assert first["law"] == "nil"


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
    lines = module._run(_SPEED_UP_LAW)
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
    lines = module._run(_STOP_SEEN_LAW)
    seed = next(line for line in lines if line.startswith("SEED ")).split()[1:]
    seen = [line.split()[1:] for line in lines if line.startswith(("TAKE ", "SEEN "))]
    assert len(seen) > 2
    assert all(pair == seed for pair in seen), (seed, seen[:3])
    assert "nil" not in seed


#: The real one law at 40 km/h, the stop never learnt, the trace on.
_REAL_ONE_LAW_40 = _REAL_ONE_LAW.replace(
    "ias_mps = 200.0 / 3.6\n", "ias_mps = 40.0 / 3.6\n", 1
)


def test_cx_the_one_law_at_40_kmh_reads_pedal_left_from_the_seed() -> None:
    """(cx), through `flight_control.lua`'s real path: the one law at 40 km/h with no learnt stop
    has right pedal left on every row (the seed, 0.678, less its pedal), the pedal line is not
    the collective's limit, and the trace's `p_ceil+` still reads the learner: empty."""
    assert _REAL_ONE_LAW_40 != _REAL_ONE_LAW
    lines = module._run(_REAL_ONE_LAW_40, patches=_TRACE_PRINTED)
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


#: BL-B144: a stand-in one law flying a move up for four steps (the height plan rising 1 m a
#: step), then ending it itself at the stop (`hover_end = "floor"`, the plan held at 15 m).
_HOVER_MOVE_LAW = """
ups = 0
flight_law_one = {
    init_at_take = function(measured, limits, command, seed, profile)
        return { alt_goal_m = 10.0, alt_goal_ref = "agl" }
    end,
    update = function(state, dt, measured, limits, profile)
        ups = ups + 1
        print("SEEN_END " .. tostring(state.hover_end))
        local nx = { alt_goal_m = state.alt_goal_m, alt_goal_ref = "agl" }
        if ups <= 4 then
            nx.hover_v = { rate = 2.0, stop_m = 15.0 }
            nx.alt_goal_m = 10.0 + ups
        elseif ups == 5 then
            nx.alt_goal_m = 15.0
            nx.hover_end = "floor"
        end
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
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.0)
local last = nil
for i = 1, 30 do
    flight_control.run_flight_control(i * 0.05)
    if ups ~= last then
        last = ups
        print("STEP " .. ups .. " " .. tostring(desired.alt_m) .. " " .. tostring(desired.hover_end))
    end
end
print("ENDS " .. tostring(desired.hover_end_n))
"""


def test_a_move_up_or_down_carries_its_height_plan_into_the_desired_state() -> None:
    """BL-B144: while a move up or down runs, the desired height follows the law's plan every
    step (the status, a later "climb ..." and a park carry it); the law's own end (the stop)
    reaches the desired state once, with the height it holds, and is not seen by the law again."""
    lines = module._run(_HOVER_MOVE_LAW)
    steps = {
        int(parts[1]): (parts[2], parts[3])
        for parts in (line.split() for line in lines if line.startswith("STEP "))
    }
    for n in range(1, 5):
        assert float(steps[n][0]) == 10.0 + n
    assert float(steps[5][0]) == 15.0
    assert steps[5][1] == "floor"
    assert next(line for line in lines if line.startswith("ENDS ")) == "ENDS 1"
    assert all(line == "SEEN_END nil" for line in lines if line.startswith("SEEN_END"))


_PEDAL_NOTICE = """
report("R0", 0.0)
ias_mps = 200.0 / 3.6
flight_control.run_flight_control(0.0)
flight_control.request_take(1, 0.0)
for i = 1, 30 do flight_control.run_flight_control(i * 0.05) end
report("R1", 1.5)
flight_law_one.update = function(state, dt, measured, limits, profile)
    return { fake = true, steps = state.steps + 1, ped_margin_blocked = true, ped_notice_n = 1 }
end
for i = 31, 32 do flight_control.run_flight_control(i * 0.05) end
report("R2", 1.6)
"""


def test_the_no_right_pedal_readings_reach_the_api() -> None:
    """From the law through the wire line to what `GET /flight_control/latest` answers. The count
    is 0, not null, from a take on: body-layer takes a change from null as no edge, so the first
    "Unable, no right pedal." of a take would be lost."""
    reports = _reports(_PEDAL_NOTICE)
    readings = []
    for tag in ("R0", "R1", "R2"):
        api = FlightControlState.from_json_line(
            reports[tag][3], received_wall_clock_s=0.0
        ).to_api_dict()
        readings.append((api["fc_ped_margin_blocked"], api["fc_ped_notice_n"]))
    assert readings == [(None, None), (None, 0), (True, 1)]
