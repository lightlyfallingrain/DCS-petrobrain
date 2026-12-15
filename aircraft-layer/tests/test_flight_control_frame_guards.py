"""Frame-loop guards that every take relies on, whichever law flies: the output stage's
non-finite hold and its hand-back (U44), the envelope's release on a NaN bank, the rotor and
engine RPM reads, the estimator's rate reads, and the pedal-stop learner's gate.

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the "law" here is
the Lua code that flies the simulated Mi-24P for the player's AI copilot. Nothing here controls
real hardware.

Moved here at BL-B154 Stage 8 (`plans/flight-law-one-law/plan.md`, 1.28 (1)) from
`test_flight_control_law_review_2026_12_01.py`, which went with today's law. Each runs through
the whole `flight_control.lua` (`test_flight_control_lua.py`'s harness), now with the one law
flying. The review file's guard tests that no longer tell their guard apart under the one law
(each passes, or each fails, whether its guard is in place or reverted) were not moved; the
measurement is in `plans/flight-law-one-law/implementation-stage8.md`.
"""

from __future__ import annotations

import pytest
import test_flight_control_lua as module


def test_a_steady_unpinned_pedal_does_not_walk_the_believed_ceiling_down() -> None:
    """Finding 1. The plant here has NO pedal stop. The pedal is simply held steady at 0.64,
    then 0.60, then 0.56 (each inside `pedal_ceiling_margin` of the current belief), 30 s
    each. A belief about a physical stop must not move: nothing was pinned. A `null` status
    field means nothing was ever learnt, i.e. the belief is still the seed."""
    driver = (
        module._PEDAL_PLANT
        + """
flight_profile.ACTIVE.pedal_ceiling_seed_positive = 0.678
flight_profile.ACTIVE.pedal_ceiling_seed_negative = -0.678
local t, seq = 0.0, 1
for _, held in ipairs({0.64, 0.60, 0.56}) do
    pilot_args.pedals = -held  -- p_meas = SIGN.pedals * arg = +held (right pedal)
    flight_control.request_take(seq, t); seq = seq + 1
    t = fly(t, 30.0, 60.0, -held, 0.0)
    flight_control.request_release(seq); seq = seq + 1
    t = fly(t, 1.0, 60.0, 0.0, 0.0)
end
flight_control.push_flight_control_state(t)
print(sent_lines[#sent_lines])
"""
    )
    learnt = module._field(module._run(driver)[0], "fc_pedal_ceiling_positive")
    ceiling = 0.678 if learnt is None else float(learnt)
    assert ceiling >= 0.66, ceiling  # measured at review: 0.560


#: Finding 7 driver: a take in level flight, then `__BAD__` (a mock telemetry read set
#: non-finite) for 1 s, then the read restored for 1 s. Prints, per frame, whether every
#: axis written so far is finite, and the mode at the end.
_FINITE_WRITE_DRIVER = """
pilot_args.collective = 0.2
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
local t = 0.0
local bad_frames = 0
for i = 1, 50 do
    t = t + 0.04
    if i == 1 then __BAD__ end
    if i == 26 then __GOOD__ end
    flight_control.run_flight_control(t)
    for _, cmd in ipairs({ 2001, 2002, 2003, 2087 }) do
        local v = written[cmd]
        if v ~= nil and (v ~= v or v == math.huge or v == -math.huge) then
            bad_frames = bad_frames + 1
        end
    end
end
flight_control.push_flight_control_state(t)
print(bad_frames)
print(sent_lines[#sent_lines])
"""


@pytest.mark.parametrize(
    ("bad", "good"),
    [
        ("pitch_rad = 0.0 / 0.0", "pitch_rad = 0.0"),
        ("pitch_rad = math.huge", "pitch_rad = 0.0"),
        ("pitch_rad = -math.huge", "pitch_rad = 0.0"),
        ("vs_mps = 0.0 / 0.0", "vs_mps = 0.0"),
        ("vs_mps = math.huge", "vs_mps = 0.0"),
        ("vs_mps = -math.huge", "vs_mps = 0.0"),
        ("radar_dist = math.huge", "radar_dist = 200.0"),
        ("radar_dist = -math.huge", "radar_dist = 200.0"),
        ("radar_valid, agl_m = false, math.huge", "radar_valid, agl_m = true, 200.0"),
    ],
)
def test_a_non_finite_read_never_reaches_an_axis(bad: str, good: str) -> None:
    """Finding 7. A non-finite pitch, vertical speed or height read never reaches an axis
    as a non-finite write. Since Stage 8 the take need not stay active: the one law holds a
    control whose input it cannot read, and the output stage hands back past
    `output_hold_release_s` (`test_an_axis_held_for_a_non_finite_target_releases_...`). What
    this holds is the output stage's own non-finite hold, as R2 noted it always did."""
    lines = module._run(
        _FINITE_WRITE_DRIVER.replace("__BAD__", bad).replace("__GOOD__", good)
    )
    assert int(lines[0]) == 0, (bad, lines[0])
    assert module._field(lines[1], "fc_mode") in ("active", "off"), bad


def test_a_non_finite_law_output_holds_the_previous_write() -> None:
    """Finding 7, the output stage. Whatever the law hands `write_outputs`, a non-finite
    target holds the axis at its previous written value; finite targets resume after."""
    poison = {
        "local function write_outputs(command, dt)\n": (
            "local function write_outputs(command, dt)\n"
            "    if poison_pitch then\n"
            "        command = { pitch = poison_pitch, roll = command.roll,\n"
            "            pedals = command.pedals, collective = command.collective }\n"
            "    end\n"
        )
    }
    lines = module._run(
        """
pilot_args.pitch = 0.3
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.04)
local before = written[2001]
local held = true
for i, p in ipairs({ 0.0 / 0.0, math.huge, -math.huge }) do
    poison_pitch = p
    flight_control.run_flight_control(0.04 + i * 0.04)
    if written[2001] ~= written[2001] or math.abs(written[2001] - before) > 0.0021 then
        held = false
    end
end
poison_pitch = nil
flight_control.run_flight_control(0.2)
print(tostring(held))
print(string.format("%.6f", written[2001]))
""",
        patches=poison,
    )
    assert lines[0] == "true", lines
    assert abs(float(lines[1]) - 0.3) < 0.05, lines


#: U44 driver: the law's pitch target is forced non-finite (`write_outputs` sees NaN) on the
#: frames `bad(i)` names, 0.04 s apart, from a take at frame 0. Prints the frame the take was
#: released on (or -1) and the status line at the end.
_HELD_OUTPUT_PATCH = {
    "local function write_outputs(command, dt)\n": (
        "local function write_outputs(command, dt)\n"
        "    if poison_pitch then\n"
        "        command = { pitch = 0.0 / 0.0, roll = command.roll,\n"
        "            pedals = command.pedals, collective = command.collective }\n"
        "    end\n"
    )
}

_HELD_OUTPUT_DRIVER = """
pilot_args.pitch = 0.1
pilot_args.collective = 0.2
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
flight_control.run_flight_control(0.0)
local released_at = -1
local function bad(i) __BAD__ end
for i = 1, 100 do
    poison_pitch = bad(i)
    flight_control.run_flight_control(i * 0.04)
    flight_control.push_flight_control_state(i * 0.04)
    if released_at < 0 and sent_lines[#sent_lines]:find('"fc_mode":"off"', 1, true) then
        released_at = i
    end
end
print(released_at)
print(sent_lines[#sent_lines])
"""


def _held_output_run(bad: str) -> tuple[int, str]:
    lines = module._run(
        _HELD_OUTPUT_DRIVER.replace("__BAD__", bad), patches=_HELD_OUTPUT_PATCH
    )
    return int(lines[0]), lines[1]


def test_an_axis_held_for_a_non_finite_target_releases_the_take_within_about_a_second() -> (
    None
):
    """U44 (`plans/flight-lift-vector/plan.md`, "Full law review decisions (2026-12-01)"):
    held from frame 10 on, released once the hold passes `output_hold_release_s` (1.0 s,
    25 frames), with its cause on the status line."""
    released_at, status = _held_output_run("return i >= 10")
    assert 10 + 25 <= released_at <= 10 + 27, released_at
    assert module._field(status, "fc_mode") == "off", status
    assert module._field(status, "fc_release_reason") == "output_hold", status


def test_a_single_bad_frame_does_not_release_the_take() -> None:
    released_at, status = _held_output_run("return i == 10")
    assert released_at == -1, released_at
    assert module._field(status, "fc_mode") == "active", status


def test_a_hold_broken_by_one_good_frame_starts_counting_again() -> None:
    """0.8 s held, one finite frame, 0.8 s held: never "more than about a second" in a row."""
    released_at, status = _held_output_run(
        "return (i >= 10 and i < 30) or (i >= 31 and i < 51)"
    )
    assert released_at == -1, released_at
    assert module._field(status, "fc_mode") == "active", status


class TestReadMeasuredGuards:
    """R2 (re-review 2026-12-01): the `read_measured` and RPM-read guards whose test still
    goes red with the guard reverted."""

    def test_the_envelope_releases_on_a_nan_bank_read(self) -> None:
        """`bank_valid` (`law_is_finite(bank_rad)`) is `check_envelope`'s own release
        gate -- not merely "a number": NaN's own Lua type IS "number", so the pre-finding-7
        form never caught it. A NaN bank read must release the envelope (`fc_mode` "off",
        `fc_release_reason` "nan"); with the guard reverted to the type check, the bank
        never reads as invalid and the aircraft keeps flying on the corrupted read. Red with
        the guard reverted (`released` stays `false` for the whole 30-frame window)."""
        driver = """
pilot_args.collective = 0.2
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
local t = 0.0
local released = false
for i = 1, 30 do
    t = t + 0.04
    if i == 10 then bank_rad = 0.0 / 0.0 end
    flight_control.run_flight_control(t)
    flight_control.push_flight_control_state(t)
    local line = sent_lines[#sent_lines]
    if line:find('"fc_mode":"off"', 1, true)
        and line:find('"fc_release_reason":"nan"', 1, true)
    then
        released = true
    end
end
print(tostring(released))
"""
        lines = module._run(driver)
        assert lines[0] == "true", lines  # guard reverted: never releases

    @pytest.mark.parametrize("bad", ["0.0 / 0.0", "math.huge", "-math.huge"])
    def test_rotor_rpm_read_fails_soft_on_a_non_finite_arg(self, bad: str) -> None:
        """Rotor RPM (`read_rotor_rpm_pct`'s own `raw ~= raw or math.abs(raw) == math.huge`
        check, added by finding 7 alongside the pre-existing `type(raw) ~= "number"` one).
        Direct call, like `TestReadRotorRpmPct` above (which only exercises `nil`, the
        pre-existing disjunct) -- isolates the two NEW disjuncts specifically. Red with the
        guard reverted to the type check alone (NaN/+-inf pass it, `valid` wrongly `true`)."""
        driver = f"""
function GetDevice(id)
    return {{ get_argument_value = function(self, arg) return {bad} end }}
end
local pct, valid = flight_control.read_rotor_rpm_pct()
print(pct, valid)
"""
        lines = module._run(driver, rotor_rpm_source="arg_proxy")
        pct, valid = lines[0].split()
        assert float(pct) == 90.0, (
            lines
        )  # guard reverted: the raw non-finite value itself
        assert valid == "false", lines

    @pytest.mark.parametrize("bad", ["0.0 / 0.0", "math.huge", "-math.huge"])
    def test_engine_rpm_read_fails_soft_on_a_non_finite_arg(self, bad: str) -> None:
        """Engine RPM (`read_engine_rpm_pct`'s own pair of NaN/+-inf checks, same shape as
        rotor's above, one per engine). Direct call -- no existing test covers this reader
        at all. Red with the guard reverted to the type check alone."""
        driver = f"""
function GetDevice(id)
    return {{ get_argument_value = function(self, arg) return {bad} end }}
end
local pct, valid = flight_control.read_engine_rpm_pct()
print(pct, valid)
"""
        lines = module._run(driver, rotor_rpm_source="arg_proxy")
        pct, valid = lines[0].split()
        assert float(pct) == 100.0, (
            lines
        )  # guard reverted: the raw non-finite value itself
        assert valid == "false", lines


#: Q-b (`review-2026-12-01-u42-u44.md`): `read_estimator_raw`'s own reads, each poisoned on
#: the estimator's read alone. `read_measured` reads the same mocks and has its own guards
#: (a NaN bank there releases the envelope), so this patch shadows the getters inside
#: `read_estimator_raw` only and lets `est_bad[key]` replace one field of one read.
_EST_READ_PATCH = {
    "local function read_estimator_raw(t, velocity_source)\n": (
        "local function read_estimator_raw(t, velocity_source)\n"
        "    local LoGetSelfData = function()\n"
        "        local d = LoGetSelfData()\n"
        "        if d ~= nil then\n"
        "            if est_bad.heading ~= nil then d.Heading = est_bad.heading end\n"
        "            if est_bad.pos_x ~= nil then d.Position.x = est_bad.pos_x end\n"
        "            if est_bad.pos_y ~= nil then d.Position.y = est_bad.pos_y end\n"
        "            if est_bad.pos_z ~= nil then d.Position.z = est_bad.pos_z end\n"
        "        end\n"
        "        return d\n"
        "    end\n"
        "    local LoGetADIPitchBankYaw = function()\n"
        "        local p, b, y = LoGetADIPitchBankYaw()\n"
        "        return est_bad.pitch or p, est_bad.bank or b, y\n"
        "    end\n"
        "    local LoGetAngularVelocity = function()\n"
        "        local a = LoGetAngularVelocity()\n"
        "        return { x = est_bad.ang_x or a.x, y = est_bad.ang_y or a.y,\n"
        "            z = est_bad.ang_z or a.z }\n"
        "    end\n"
        "    local LoGetVectorVelocity = function()\n"
        "        return { x = est_bad.vec_x or ias_mps * math.cos(heading_rad),\n"
        "            y = est_bad.vec_y or 0.0,\n"
        "            z = est_bad.vec_z or ias_mps * math.sin(heading_rad) }\n"
        "    end\n"
        "    local GetDevice = function(id)\n"
        "        local real = GetDevice(id)\n"
        "        return { get_argument_value = function(self, arg)\n"
        "            if arg == SLIP_BALL_ARGS.pilot and est_bad.ball ~= nil then\n"
        "                return est_bad.ball\n"
        "            end\n"
        "            return real:get_argument_value(arg)\n"
        "        end }\n"
        "    end\n"
    )
}

#: Take in level flight; the estimator's `__KEY__` read is `__BAD__` for frames 10-50
#: (1.64 s, past U44's 1.0 s `output_hold_release_s`), then restored; the nose is put 11
#: degrees up at frame 100. Prints the pitch stick's movement after that, the largest
#: departure of any axis from its frame-9 write while the read was bad, then the status.
_EST_READ_DRIVER = """
est_bad = {}
flight_profile.ACTIVE.velocity_source = "__SOURCE__"
pilot_args.collective = 0.2
pilot_args.pitch = 0.1
ap_parked = false
ap_seat = "pilot"
flight_control.request_take(1, 0.0)
local t = 0.0
local at_restore = nil
local before_bad = {}
local swing = 0.0
for i = 1, 150 do
    t = t + 0.04
    if i == 10 then est_bad.__KEY__ = __BAD__ end
    if i == 51 then est_bad.__KEY__ = nil end
    if i == 100 then pitch_rad = 0.2 end
    flight_control.run_flight_control(t)
    for _, cmd in ipairs({ 2001, 2002, 2003, 2087 }) do
        if i == 9 then before_bad[cmd] = written[cmd] end
        if i >= 10 and i <= 50 then
            swing = math.max(swing, math.abs(written[cmd] - before_bad[cmd]))
        end
    end
    if i == 99 then at_restore = written[2001] end
end
flight_control.push_flight_control_state(t)
print(math.abs(written[2001] - at_restore))
print(swing)
print(sent_lines[#sent_lines])
"""


def _est_read_run(
    key: str, bad: str, source: str, patches: dict[str, str] | None = None
) -> tuple[float, float, str]:
    driver = (
        _EST_READ_DRIVER.replace("__KEY__", key)
        .replace("__BAD__", bad)
        .replace("__SOURCE__", source)
    )
    lines = module._run(driver, patches={**_EST_READ_PATCH, **(patches or {})})
    return float(lines[0]), float(lines[1]), lines[2]


#: The estimator reads whose guard the one law's flying depends on, under the shipped vector
#: source. Measured at Stage 8 with each guard reverted to its type check: `ang_x` and `ang_z`
#: then reach the ring sums and the take is handed back ("output_hold") within the bad window.
#: The other reads' guards (heading, pitch, bank, the yaw rate, the ball) changed nothing this
#: harness can see under the one law, and the vector velocity's own guard hands the take back
#: either way (the one law holds the controls that need a speed it cannot read); see
#: `plans/flight-law-one-law/implementation-stage8.md`.
_EST_READS: tuple[str, ...] = ("ang_x", "ang_z")


@pytest.mark.parametrize("bad", ["0.0 / 0.0", "math.huge", "-math.huge"])
@pytest.mark.parametrize("key", _EST_READS)
def test_the_take_survives_a_non_finite_estimator_read(key: str, bad: str) -> None:
    """Q-b. A non-finite roll or pitch rate read by the estimator takes the same path as a
    missing one (`law_is_finite` in `read_estimator_raw`), so 1.64 s of it neither leaves a NaN
    in a ring sum nor holds an axis long enough to hand the take back, and no axis swings. Red
    with that read's own guard put back to its type check (released, "output_hold")."""
    _, swing, status = _est_read_run(key, bad, "vector")
    assert module._field(status, "fc_mode") == "active", (key, bad, status)
    assert swing < 0.1, (key, bad, swing)
