#!/usr/bin/env python3
"""`flight_test` -- fly debug/test flights through the debug API, with guards,
markers and recording (testing aid; DCS World video game add-on, nothing here
controls real hardware). The `debug-flight` skill (`.claude/skills/
debug-flight/SKILL.md`) is how to use it; `dbg.py` stays the raw one-call tool.

Guards against what goes wrong when flights are flown by hand calls: an
inverted collective found mid-flight, a sign checked only afterwards, `climb N`
stacking relative goals, a start with the collective nearly on its stop, no
guard while a manoeuvre runs, run times noted by hand and an ad hoc recorder.

    PYTHONPATH=src:../world-model/src:../dcs-coords/src .venv/bin/python tools/flight_test.py <cmd>

Session and recording (run `record` in the background first; it saves
everything to the repo root's `docs/acceptance/logs-<date>/<session>/`):
    record SESSION          trace.jsonl, acks.jsonl, said.jsonl, state.jsonl
    status                  one line: who flies, where, how, recorder alive
    events                  the session's markers with their metrics

Petrovich's normal command path (typed through the voice matcher):
    take | handback         "you have controls" / "I have controls"
    goal [--hdg H] [--agl A] [--speed S] [--wait]
                            absolute goals only; checks the matcher's slots and
                            his readback; --wait waits until settled there;
                            --hold S then holds it that long under a watch and
                            marks the window (a trip says "speed one zero zero");
                            --brisk for a hard speed-up: no lower torque limit
                            in slow flight, 5 m of height loss trips, and a trip
                            asks for the speed flown instead

Manoeuvres (each: a settled start with collective headroom, a guard while it
runs, a marker with metrics; axes in physical terms):
    steps [--size 0.05]     +-size, 1 s each, on pitch, roll, pedals, collective
    move AXIS DELTA [--ramp R] [--hold S] [--back B] [--stick-held] [--to V]
    spooldown [--eng 82] [--raise 0.4] [--ramp R]
    break left|right|away  through the voice matcher, tracked and printed; a
                            control left under 0.4 ends the row
    release                 hand every hold back to the law now (ramped)
    settle [--timeout S]
    law KEY VALUE | law reset
                            set one of the one law's in-flight values
                            (`debug_api.lua` lists and bounds them), marked in
                            events.jsonl; restored at mission stop

Axes, physical terms (measured 2026-12-04 from +-0.05 steps):
pitch + = aft stick, nose up; roll + = right; pedals + = right yaw;
collective + = up, more lift. The written-command domain is the same except
the collective, which is inverted there (`SIGN.collective = -1`); this tool
converts, so nothing above ever needs the command domain's sign.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, Self

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dbg import BODY_URL, _adapter, _call, _collector

AXES = ("pitch", "roll", "pedals", "collective")
STICK = ("pitch", "roll", "pedals")
#: Guard limits while a manoeuvre runs: the abnormal attitude (nose +-30
#: deg, bank 60 deg), a sink and a floor. Crossing one releases every hold.
READ_TIMEOUT_S = 0.5
READ_TRIES = 8
GUARD_PITCH_DEG = 30.0
GUARD_BANK_DEG = 60.0
GUARD_SINK_MPS = 15.0
#: Hover guards (testing aid). The sink guard varies with speed (user:
#: "the old law had a gradual change ... use the same approach"): 8 m/s at
#: 80 km/h and up, linear to 4 m/s at 50 km/h, 4 m/s to 25 km/h, linear to
#: 2 m/s at 0, plus `GUARD_SINK_MARGIN_MPS` (2 m/s). These numbers are the
#: tool's own and have been flown. From 80 km/h it ramps to
#: `GUARD_SINK_MPS` at `GUARD_SINK_FULL_KMH`. A yaw rate over
#: `GUARD_YAW_DEG_S` for `GUARD_YAW_S`, or the pedal on its learnt stop
#: (`pedal_binding`) for `GUARD_PEDAL_S`, also ends the manoeuvre. First
#: cuts.
GUARD_SINK_MARGIN_MPS = 2.0
GUARD_SINK_FULL_KMH = 120.0
GUARD_YAW_DEG_S = 30.0
#: The SA342's limits, set by the top-level `--gazelle` (its first profile turns
#: with 30 deg of bank and hands back at 45 deg of bank, 30 deg of nose or 4.5 m/s
#: of sink in slow flight; these trip before that).
GAZELLE_PITCH_DEG = 25.0
GAZELLE_BANK_DEG = 38.0
GAZELLE_SLOW_KMH = 50.0
GAZELLE_SINK_HOVER_MPS = 2.5
GAZELLE_SINK_SLOW_MPS = 4.0
#: A held collective bypasses the law's torque line, and the engine breaks after
#: 8 to 12 s at 100 %. The line rests at 93.5 %, the lamp blinks from about 95 %.
GAZELLE_TORQUE_PCT = 94.5
#: A hard slow-down takes the collective near its bottom, where the rotor can
#: run away upwards and no law line holds it. Highest flown: 100.2 %.
GAZELLE_ROTOR_HIGH_PCT = 103.0
#: In slow flight, short of lift at the torque line, the law gives up speed first
#: and would not follow the recovery speed: trip with room left.
GAZELLE_SLOW_TORQUE_PCT = 90.0
GAZELLE_SLOW_TORQUE_KMH = 80.0
_gazelle = False
#: The speed a tripped goal watch asks for: back into the range flown first.
WATCH_RECOVERY_KMH = 100
#: `goal --brisk`: the least speed a trip asks for, and the height loss that trips.
BRISK_RECOVERY_MIN_KMH = 60
BRISK_HEIGHT_LOSS_M = 5.0
GUARD_YAW_S = 1.0
GUARD_PEDAL_S = 3.0
#: Control left under this ends the row and the card (the break cards'
#: rule). `ol_left` is the one law's own trace field (`flight_law_
#: one.lua`'s `M.trace_fields`); absent -- a number only while the one
#: law flies -- the check is silently skipped.
GUARD_CONTROL_LEFT_MIN = 0.4
#: The floor the guard and the collector's hold/pulse safety use, metres AGL.
#: 300 by default; the top-level `--floor M` sets it, 0 for none (user:
#: *"ok to modify flight tool to allow any altitude"*, for ground cards).
GUARD_FLOOR_M = 300.0
#: A manoeuvre starts only from here: steady, high enough, collective with
#: room both ways (the lost run started at lift 0.98).
START_MIN_AGL_M = 400.0
START_LIFT = (-0.6, 0.75)
SETTLE_S = 5.0
POINTER = "body-layer/logs/flight-test-current.txt"


class Aborted(Exception):
    pass


def repo_root() -> Path:
    try:
        common = subprocess.run(
            ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True,
            text=True,
            check=True,
            cwd=Path(__file__).resolve().parent,
        ).stdout.strip()
        return Path(common).parent
    except (subprocess.CalledProcessError, FileNotFoundError):
        return Path(__file__).resolve().parents[2]


def session_dir(create_name: str | None = None) -> Path:
    root = repo_root()
    pointer = root / POINTER
    if create_name is not None:
        d = (
            root
            / "docs"
            / "acceptance"
            / f"logs-{datetime.now().astimezone().date().isoformat()}"
            / create_name
        )
        d.mkdir(parents=True, exist_ok=True)
        pointer.parent.mkdir(parents=True, exist_ok=True)
        pointer.write_text(str(d))
        return d
    if not pointer.is_file():
        sys.exit("no session: start `record SESSION` first")
    return Path(pointer.read_text().strip())


def append(path: Path, rows: list[dict[str, Any]]) -> None:
    if rows:
        with path.open("a") as f:
            for row in rows:
                f.write(json.dumps(row) + "\n")


def _newest_rows() -> list[dict[str, Any]]:
    """A connection now and then hangs while the collector answers the next one
    at once. Short tries: waiting one out would leave the guard blind."""
    for _ in range(READ_TRIES - 1):
        try:
            return _read_newest()
        except SystemExit:
            continue
    return _read_newest()


def _read_newest() -> list[dict[str, Any]]:
    url = f"{_collector()}/debug/trace?limit=1"
    rows: list[dict[str, Any]] = _call(url, timeout=READ_TIMEOUT_S)["rows"]
    return rows


def latest() -> dict[str, Any]:
    rows = _newest_rows()
    if not rows:
        raise Aborted(
            "no trace rows: is the collector running with --debug-api, and is the debug API's"
            " flag file (Scripts\\aircraft_layer_debug_api.flag) in place?"
        )
    row: dict[str, Any] = rows[-1]
    return with_ias(row)


def with_ias(row: dict[str, Any]) -> dict[str, Any]:
    """`ias` (km/h) for the guard, the settle check and the status line, from the
    measured `m_ias` (m/s) alone: the same reading whether a law flies or not.
    A non-finite or non-numeric `m_ias` leaves `ias` empty (no speed), never a
    number."""
    m_ias = row.get("m_ias")
    if (
        isinstance(m_ias, (int, float))
        and not isinstance(m_ias, bool)
        and math.isfinite(m_ias)
    ):
        row["ias"] = float(m_ias) * 3.6
    else:
        row["ias"] = None
    return row


def lift(row: dict[str, Any]) -> float:
    """Collective in lift terms (+ = up) from what was written, else the
    cockpit position; NaN when neither is in the trace (the player flying,
    or a build without those fields)."""
    for key in ("out_collective", "ck_c"):
        value = row.get(key)
        if isinstance(value, (int, float)):
            return -float(value)
    return float("nan")


def to_command(axis: str, physical: float) -> float:
    return -physical if axis == "collective" else physical


def physical_written(row: dict[str, Any], axis: str) -> float:
    return to_command(axis, float(row[f"out_{axis}"]))


def event(
    label: str,
    op: str,
    params: dict[str, Any],
    t0: float,
    t1: float,
    start: dict[str, Any],
    result: str,
) -> dict[str, Any]:
    ev = {
        "kind": "event",
        "label": label,
        "op": op,
        "params": params,
        "t0": t0,
        "t1": t1,
        "start": brief(start),
        "result": result,
        "wall": time.time(),
    }
    append(session_dir() / "events.jsonl", [ev])
    return ev


def brief(row: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "t",
        "ias",
        "m_agl",
        "v_u",
        "pitch",
        "bank",
        "thetadot",
        "rpm",
        "eng",
        "mode",
        "law",
    )
    out = {k: row.get(k) for k in keys}
    out["lift"] = round(lift(row), 3) if row.get("out_collective") is not None else None
    return out


# -- recording ------------------------------------------------------------------


def cmd_record(args: argparse.Namespace) -> None:
    d = session_dir(args.session)
    print(f"recording to {d}", flush=True)
    since: float | None = None
    ack_n = said_n = restarts = 0
    next_state = 0.0
    while True:
        try:
            q = f"{_collector()}/debug/trace" + (
                f"?since={since}" if since is not None else ""
            )
            body = _call(q)
            append(d / "trace.jsonl", body["rows"])
            if body["rows"]:
                since = body["rows"][-1]["t"]
            elif body["held"] == 0 or body["mission_restarts_seen"] != restarts:
                since = None
            restarts = body["mission_restarts_seen"]
            acks = _call(f"{_collector()}/debug/acks?since={ack_n}")["acks"]
            append(d / "acks.jsonl", acks)
            ack_n = acks[-1]["n"] if acks else ack_n
            try:
                said = _call(f"{BODY_URL}/debug/said?since={said_n}")["said"]
                append(d / "said.jsonl", said)
                said_n = said[-1]["n"] if said else said_n
                if time.time() >= next_state:
                    append(
                        d / "state.jsonl",
                        [{"wall": time.time(), **_call(f"{BODY_URL}/debug/state")}],
                    )
                    next_state = time.time() + 2.0
            except SystemExit:
                pass  # body-layer not up: the trace is still worth keeping
        except SystemExit as exc:
            print(f"recorder: {exc}", file=sys.stderr, flush=True)
        time.sleep(3.0)


def cmd_status(_: argparse.Namespace) -> None:
    r = latest()
    rec = "no session"
    pointer = repo_root() / POINTER
    if pointer.is_file():
        trace = Path(pointer.read_text().strip()) / "trace.jsonl"
        age = time.time() - trace.stat().st_mtime if trace.is_file() else None
        rec = f"recorder {'alive' if age is not None and age < 10 else 'STALE'}"
        rec += f" ({age:.0f} s)" if age is not None else ""
    print(
        f"t={r['t']:.1f} mode={r['mode']} law={r.get('law')} agl={r.get('m_agl') or 0:.0f} m "
        f"ias={r.get('ias') or 0:.0f} km/h hdg={r.get('psi') or 0:.0f} pitch={r['pitch']:+.1f} "
        f"bank={r['bank']:+.1f} v_u={r['v_u']:+.1f} lift={lift(r):+.2f} rpm={r.get('rpm')} "
        f"eng={r.get('eng')} hold={r.get('dbg_hold')} | {rec}"
    )


# -- normal command path ----------------------------------------------------------


_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
_TEENS = [
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
]
_TENS = [
    "",
    "",
    "twenty",
    "thirty",
    "forty",
    "fifty",
    "sixty",
    "seventy",
    "eighty",
    "ninety",
]


def digits(n: int) -> str:
    return " ".join(_ONES[int(c)] for c in str(n))


def words(n: int) -> str:
    """Plain English for 1..9999, the form "altitude seven hundred" matched."""
    parts: list[str] = []
    if n >= 1000:
        parts += [_ONES[n // 1000], "thousand"]
        n %= 1000
    if n >= 100:
        parts += [_ONES[n // 100], "hundred"]
        n %= 100
    if n >= 20:
        parts.append(_TENS[n // 10])
        n %= 10
        if n:
            parts.append(_ONES[n])
    elif n >= 10:
        parts.append(_TEENS[n - 10])
    elif n:
        parts.append(_ONES[n])
    return " ".join(parts)


def said_count() -> int:
    said = _call(f"{BODY_URL}/debug/said?since=0")["said"]
    return int(said[-1]["n"]) if said else 0


_say_lock = threading.Lock()


def send(
    text: str, token: str | None = None, check: Callable[[], None] | None = None
) -> dict[str, Any]:
    """Through the voice matcher, nothing read before it. `check` runs under the
    send lock, so once a watch has tripped nothing is sent after its recovery
    speed."""
    with _say_lock:
        if check is not None:
            check()
        res: dict[str, Any] = _call(f"{_adapter()}/debug/say", {"text": text})
    if token is not None and res.get("token") != token:
        raise Aborted(f"{text!r} matched {res.get('token')!r}, not {token!r}")
    return res


def say(
    text: str,
    token: str | None = None,
    slot: tuple[str, float] | None = None,
    check: Callable[[], None] | None = None,
) -> list[str]:
    """`send`, checks the token and slot, then returns his readback (new said
    lines within 4 s)."""
    n0 = said_count()
    res = send(text, token, check)
    if slot is not None:
        got = (res.get("slots") or {}).get(slot[0])
        if not isinstance(got, (int, float)) or abs(float(got) - slot[1]) > 0.5:
            raise Aborted(f"{text!r} gave {slot[0]}={got!r}, not {slot[1]}")
    replies: list[str] = []
    end = time.time() + 4.0
    while time.time() < end and not replies:
        time.sleep(0.5)
        replies = [
            s["text"] for s in _call(f"{BODY_URL}/debug/said?since={n0}")["said"]
        ]
    print(f"> {text}  ->  {' | '.join(replies) or '(no reply)'}", flush=True)
    return replies


def cmd_take(_: argparse.Namespace) -> None:
    say("you have controls", "you_have_controls")


def cmd_handback(_: argparse.Namespace) -> None:
    say("I have controls", "i_have_controls")


def cmd_goal(args: argparse.Namespace) -> None:
    if args.hold > 0:
        goal_held(args)
    else:
        send_goal(args)
        if args.wait:
            settle(args.timeout, speed=args.speed, agl=args.agl)


def goal_held(args: argparse.Namespace) -> None:
    start = latest()
    t0 = float(start["t"])
    result = "ok"
    try:
        with GoalWatch(GUARD_FLOOR_M, start if args.brisk else None) as watch:
            send_goal(args, watch.check)
            start = settle(
                args.timeout, speed=args.speed, agl=args.agl, check=watch.check
            )
            t0 = float(start["t"])
            sleep_guarded(watch, args.hold)
    except Aborted as exc:
        result = f"aborted: {exc}"
    t1 = float(latest()["t"])
    params = {k: getattr(args, k) for k in ("hdg", "agl", "speed", "hold", "brisk")}
    label = args.label or f"hold {args.speed or 0:.0f} km/h"
    event(label, "goal", params, t0, t1, start, result)
    print(f"[{label}] t {t0:.1f}-{t1:.1f}: {result}", flush=True)
    if result != "ok":
        sys.exit(3)


def send_goal(
    args: argparse.Namespace, check: Callable[[], None] | None = None
) -> None:
    if args.hdg is not None:
        hdg = int(args.hdg) % 360
        say(
            f"fly heading {' '.join(_ONES[int(c)] for c in f'{hdg:03d}')}",
            "turn_heading",
            ("heading_deg", float(hdg)),
            check,
        )
    if args.agl is not None:
        if not 1 <= args.agl <= 999:
            raise Aborted(
                "altitude must be 1..999 m: the matcher does not parse 'one thousand ...'"
            )
        say(
            f"altitude {words(int(args.agl))}",
            "set_altitude",
            ("altitude_m", float(int(args.agl))),
            check,
        )
    if args.speed is not None:
        say(f"speed {digits(int(args.speed))}", "set_speed", check=check)


# -- settle, guard ------------------------------------------------------------------


def settle(
    timeout: float,
    speed: float | None = None,
    agl: float | None = None,
    need_headroom: bool = True,
    check: Callable[[], None] | None = None,
) -> dict[str, Any]:
    end, good_since = time.time() + timeout, None
    why = "no data"
    while time.time() < end:
        if check is not None:
            check()
        r = latest()
        checks = {
            "flying": r.get("mode") == "active",
            "level": abs(r["v_u"]) < 1.0,
            "nose steady": abs(r["thetadot"]) < 1.0,
            "high enough": (r.get("m_agl") or 0) >= START_MIN_AGL_M,
            "speed": speed is None or abs((r.get("ias") or 0) - speed) < 5.0,
            "height": agl is None
            or abs((r.get("m_agl") or 0) - agl) < max(15.0, 0.03 * agl),
            "collective room": not need_headroom
            or START_LIFT[0] <= lift(r) <= START_LIFT[1],
        }
        bad = [k for k, ok in checks.items() if not ok]
        why = ", ".join(bad)
        good_since = (good_since or time.time()) if not bad else None
        if good_since and time.time() - good_since >= SETTLE_S:
            print(f"settled: {brief(r)}", flush=True)
            return r
        time.sleep(0.5)
    raise Aborted(f"not settled in {timeout:.0f} s: {why}")


def guard_sink_mps(speed_kmh: float) -> float:
    """The sink the guard allows at `speed_kmh` (IAS, or ground speed when
    IAS is missing): the old law's sink limit by speed plus the margin,
    ramping to `GUARD_SINK_MPS` at speed. Continuous, no step."""
    v = max(0.0, speed_kmh)
    if _gazelle and v < GAZELLE_SLOW_KMH:
        return GAZELLE_SINK_HOVER_MPS + v / GAZELLE_SLOW_KMH * (
            GAZELLE_SINK_SLOW_MPS - GAZELLE_SINK_HOVER_MPS
        )
    if v >= 80.0:
        f = min(1.0, (v - 80.0) / (GUARD_SINK_FULL_KMH - 80.0))
        lim = 8.0 + GUARD_SINK_MARGIN_MPS
        return lim + f * (GUARD_SINK_MPS - lim)
    if v >= 50.0:
        law = 4.0 + (v - 50.0) / 30.0 * 4.0
    elif v >= 25.0:
        law = 4.0
    else:
        law = 2.0 + v / 25.0 * 2.0
    return law + GUARD_SINK_MARGIN_MPS


def gazelle_power_trip(row: dict[str, Any], brisk: bool = False) -> str | None:
    tq = row.get("tq")
    vg = row.get("vg")
    slow = (
        not brisk
        and isinstance(vg, (int, float))
        and vg * 3.6 < GAZELLE_SLOW_TORQUE_KMH
    )
    limit = GAZELLE_SLOW_TORQUE_PCT if slow else GAZELLE_TORQUE_PCT
    if isinstance(tq, (int, float)) and tq >= limit:
        return f"torque {tq:.1f} %"
    if row.get("tq_lit") in (True, "true"):
        return "torque lamp"
    rpm = row.get("rpm")
    if isinstance(rpm, (int, float)) and rpm >= GAZELLE_ROTOR_HIGH_PCT:
        return f"rotor {rpm:.1f} %"
    return None


class Guard:
    """Polls the trace while a manoeuvre runs; on a limit, hands every hold
    back to the law and records why."""

    def __init__(self, floor: float, start_ias: float) -> None:
        self.floor = floor
        self.min_ias = 60.0 if start_ias > 100.0 else 0.0
        self.tripped: str | None = None
        self.brisk = False
        self.min_alt: float | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._stop.set()
        self._thread.join(timeout=2)

    def check(self) -> None:
        if self.tripped:
            raise Aborted(self.tripped)

    def _on_trip(self, _row: dict[str, Any]) -> None:
        _call(f"{_collector()}/debug/release", {})
        print(f"!!! {self.tripped} -- holds handed back, sequence stopped", flush=True)

    def _run(self) -> None:
        yaw_since: float | None = None
        pedal_since: float | None = None
        while not self._stop.is_set():
            try:
                r = latest()
                why = None
                now = time.time()
                ias = r.get("ias")
                vg = r.get("vg")
                if _gazelle and isinstance(vg, (int, float)):
                    # Airspeed counts the sink itself in slow flight.
                    speed = float(vg) * 3.6
                else:
                    speed = ias if isinstance(ias, (int, float)) else (vg or 1e9) * 3.6
                sink = guard_sink_mps(speed)
                torque = gazelle_power_trip(r, self.brisk) if _gazelle else None
                yaw = abs(r.get("psidot") or 0.0) > GUARD_YAW_DEG_S
                yaw_since = (yaw_since or now) if yaw else None
                pedal_since = (pedal_since or now) if r.get("pedal_binding") else None
                if abs(r["pitch"]) > GUARD_PITCH_DEG:
                    why = f"nose {r['pitch']:+.0f} deg"
                elif abs(r["bank"]) > GUARD_BANK_DEG:
                    why = f"bank {r['bank']:+.0f} deg"
                elif torque is not None:
                    why = torque
                elif r["v_u"] < -sink:
                    why = f"sinking {r['v_u']:.1f} m/s"
                elif yaw_since is not None and now - yaw_since >= GUARD_YAW_S:
                    why = f"yaw rate {r['psidot']:+.0f} deg/s"
                elif pedal_since is not None and now - pedal_since >= GUARD_PEDAL_S:
                    why = "pedal on its stop for 3 s"
                elif (
                    isinstance(r.get("ol_left"), (int, float))
                    and float(r["ol_left"]) < GUARD_CONTROL_LEFT_MIN
                ):
                    why = f"control left {r['ol_left']:.2f}"
                elif (r.get("m_agl") or 1e9) < self.floor:
                    why = f"{r['m_agl']:.0f} m AGL"
                elif self.min_alt is not None and (
                    (r.get("m_alt") or 1e9) < self.min_alt
                ):
                    why = f"{BRISK_HEIGHT_LOSS_M:.0f} m of height lost"
                elif (r.get("ias") or 1e9) < self.min_ias:
                    why = f"{r['ias']:.0f} km/h"
                if why:
                    self.tripped = f"guard at t={r['t']:.1f}: {why}"
                    self._on_trip(r)
                    return
            except (SystemExit, Aborted):
                pass
            time.sleep(0.25)


class GoalWatch(Guard):
    """The guard for a goal the law itself flies, where there is no hold to hand
    back: on a limit it asks him for `WATCH_RECOVERY_KMH`, and he keeps flying.
    `brisk` takes the row the speed-up starts from: see `goal --brisk`."""

    def __init__(self, floor: float, brisk: dict[str, Any] | None = None) -> None:
        super().__init__(floor, 0.0)
        self.brisk = brisk is not None
        if brisk is not None and isinstance(brisk.get("m_alt"), (int, float)):
            self.min_alt = float(brisk["m_alt"]) - BRISK_HEIGHT_LOSS_M

    def __exit__(self, *_: object) -> None:
        self._stop.set()
        self._thread.join(timeout=20)  # the recovery speed must be out first

    def _on_trip(self, row: dict[str, Any]) -> None:
        kmh = WATCH_RECOVERY_KMH
        if self.brisk:
            vg = row.get("vg")
            flown = vg * 3.6 if isinstance(vg, (int, float)) else 0.0
            kmh = max(BRISK_RECOVERY_MIN_KMH, round(flown / 10.0) * 10)
        print(f"!!! {self.tripped} -- asking for {kmh} km/h", flush=True)
        try:
            send(f"speed {digits(kmh)}", "set_speed")
        except (Aborted, SystemExit) as exc:
            print(f"!!! NOT SENT ({exc}): take the controls", flush=True)


def sleep_guarded(guard: Guard, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        guard.check()
        time.sleep(min(0.1, max(0.0, end - time.time())))
    guard.check()


def hold(
    axis: str,
    physical: float,
    hold_s: float,
    ramp_s: float = 0.0,
    release_s: float = 1.0,
    floor: float | None = None,
) -> None:
    if floor is None:
        floor = GUARD_FLOOR_M
    value = max(-1.0, min(1.0, to_command(axis, physical)))
    _call(
        f"{_collector()}/debug/hold",
        {
            "axis": axis,
            "value": value,
            "hold_s": hold_s,
            "ramp_s": ramp_s,
            "release_s": release_s,
            "min_agl_m": floor,
        },
    )


def run_marked(
    label: str,
    op: str,
    params: dict[str, Any],
    body: Any,
    settle_s: float,
    speed: float | None,
) -> None:
    start = settle(settle_s, speed=speed) if settle_s > 0 else latest()
    t0 = float(start["t"])
    result = "ok"
    try:
        with Guard(GUARD_FLOOR_M, float(start.get("ias") or 0)) as guard:
            body(guard, start)
            sleep_guarded(guard, 2.0)
    except Aborted as exc:
        result = f"aborted: {exc}"
    t1 = float(latest()["t"])
    event(label, op, params, t0, t1, start, result)
    print(f"[{label}] t {t0:.1f}-{t1:.1f}: {result}", flush=True)
    if result != "ok":
        sys.exit(3)


# -- manoeuvres ------------------------------------------------------------------------


def cmd_steps(args: argparse.Namespace) -> None:
    def body(guard: Guard, _start: dict[str, Any]) -> None:
        for axis in AXES:
            for sign in (1, -1):
                off = to_command(axis, sign * args.size)
                _call(
                    f"{_collector()}/debug/pulse",
                    {
                        "axis": axis,
                        "offset": off,
                        "hold_s": 1.0,
                        "min_agl_m": GUARD_FLOOR_M,
                    },
                )
                sleep_guarded(guard, 5.0)

    run_marked(
        args.label or f"steps {args.size}",
        "steps",
        {"size": args.size},
        body,
        args.settle_timeout,
        None,
    )


def cmd_move(args: argparse.Namespace) -> None:
    def body(guard: Guard, start: dict[str, Any]) -> None:
        base = physical_written(start, args.axis)
        target = args.to if args.to is not None else base + args.delta
        total = args.ramp + args.hold + args.back + 0.5
        if args.stick_held:
            for axis in STICK:
                if axis != args.axis:
                    hold(axis, physical_written(start, axis), total + 1.0)
        hold(args.axis, target, args.ramp + args.hold + 0.3, args.ramp)
        print(
            f"{args.axis} {base:+.3f} -> {target:+.3f} over {args.ramp} s, held {args.hold} s, "
            f"stick {'held' if args.stick_held else 'law'}",
            flush=True,
        )
        sleep_guarded(guard, args.ramp + args.hold)
        if args.back > 0:
            hold(args.axis, base, args.back + 0.4, args.back)
            sleep_guarded(guard, args.back + 0.5)

    params = {
        k: getattr(args, k)
        for k in ("axis", "delta", "to", "ramp", "hold", "back", "stick_held")
    }
    run_marked(
        args.label or f"move {args.axis} {args.delta}",
        "move",
        params,
        body,
        args.settle_timeout,
        None,
    )


def cmd_spooldown(args: argparse.Namespace) -> None:
    def body(guard: Guard, start: dict[str, Any]) -> None:
        base = lift(start)
        hold("collective", args.low, 40.0, 1.0)
        t_start = time.time()
        while True:
            sleep_guarded(guard, 0.3)
            r = latest()
            if (
                time.time() - t_start >= 10.0 and (r.get("eng") or 100) < args.eng
            ) or time.time() - t_start > 30:
                break
        print(
            f"spooled down: eng {r.get('eng')} rpm {r.get('rpm')} agl {r.get('m_agl'):.0f}",
            flush=True,
        )
        hold("collective", args.low + args.raise_, args.ramp + 2.3, args.ramp)
        sleep_guarded(guard, args.ramp + 2.0)
        hold("collective", base, 2.5, 2.0)
        sleep_guarded(guard, 2.6)

    params = {"eng": args.eng, "low": args.low, "raise": args.raise_, "ramp": args.ramp}
    run_marked(
        args.label or f"spooldown raise {args.raise_} over {args.ramp}",
        "spooldown",
        params,
        body,
        args.settle_timeout,
        None,
    )


#: Testing aid: `break left|right|away` through the voice matcher
#: (`config/rules/flight.lua`'s `cbtm_break`/`cbtm_break_away`), tracked
#: for up to this long after the call (the longest base-table band time is
#: under 18 s; this leaves headroom for a low or power-short break).
BREAK_TRACK_MAX_S = 60.0
#: How long after the roll-out (below) to keep sampling for the "height 20 s
#: after the end" reading.
BREAK_POST_END_S = 20.0


def _break_poll(guard: Guard, h0: float | None) -> dict[str, float | None]:
    """Polls `latest()` once a step and tracks the break card's list:
    seconds to the band, the bank's top and its overshoot, the lowest
    height and at 20 s after the end, the speed's lowest/highest, the
    collective's top, control left's lowest, the largest pitch rate and
    nose swing, pedal left's lowest, the rotor RPM's lowest, and
    `ol_spare`'s lowest.

    "The band" has no field of its own on this trace row (`fc_in_band_
    heading` lives on a different status channel this tool does not poll);
    approximated here as the roll-out itself -- the bank returning under 5
    deg after having passed 25 deg, which is what a break's own end looks
    like on this row. Reported as an approximation, not as the real thing,
    in the printed line below."""
    t0 = time.time()
    seen_bank, rolled_out, roll_out_t = False, False, None
    bank_max = 0.0
    speed_lo, speed_hi = math.inf, -math.inf
    c_hi = -math.inf
    left_lo = math.inf
    pitch_rate_max = 0.0
    nose_lo, nose_hi = math.inf, -math.inf
    ped_lo = math.inf
    rpm_lo = math.inf
    spare_lo = math.inf
    h_lo = math.inf
    band_t: float | None = None
    h_post_end: float | None = None
    while time.time() - t0 < BREAK_TRACK_MAX_S:
        guard.check()
        r = latest()
        bank = r.get("bank")
        if isinstance(bank, (int, float)):
            bank_max = max(bank_max, abs(bank))
            if abs(bank) > 25.0:
                seen_bank = True
            if seen_bank and not rolled_out and abs(bank) < 5.0:
                rolled_out = True
                roll_out_t = time.time() - t0
                band_t = roll_out_t
        speed = r.get("ias")
        if isinstance(speed, (int, float)):
            speed_lo, speed_hi = min(speed_lo, speed), max(speed_hi, speed)
        c = lift(r)
        if math.isfinite(c):
            c_hi = max(c_hi, c)
        left = r.get("ol_left")
        if isinstance(left, (int, float)):
            left_lo = min(left_lo, float(left))
        rate = r.get("thetadot")
        if isinstance(rate, (int, float)):
            pitch_rate_max = max(pitch_rate_max, abs(rate))
        nose = r.get("pitch")
        if isinstance(nose, (int, float)):
            nose_lo, nose_hi = min(nose_lo, nose), max(nose_hi, nose)
        ped = r.get("ol_ped_left")
        if isinstance(ped, (int, float)):
            ped_lo = min(ped_lo, float(ped))
        rpm = r.get("rpm")
        if isinstance(rpm, (int, float)):
            rpm_lo = min(rpm_lo, rpm)
        spare = r.get("ol_spare")
        if isinstance(spare, (int, float)):
            spare_lo = min(spare_lo, float(spare))
        h = r.get("m_agl")
        if isinstance(h, (int, float)):
            h_lo = min(h_lo, h)
        if (
            roll_out_t is not None
            and h_post_end is None
            and time.time() - t0 - roll_out_t >= BREAK_POST_END_S
        ):
            h_post_end = h if isinstance(h, (int, float)) else None
        if rolled_out and h_post_end is not None:
            break
        time.sleep(0.2)

    def fin(x: float) -> float | None:
        return x if math.isfinite(x) else None

    return {
        "band_t": band_t,
        "bank_max": fin(bank_max),
        "h0": h0,
        "h_lo": fin(h_lo),
        "h_post_end": h_post_end,
        "speed_lo": fin(speed_lo),
        "speed_hi": fin(speed_hi),
        "c_hi": fin(c_hi),
        "left_lo": fin(left_lo),
        "pitch_rate_max": fin(pitch_rate_max),
        "nose_lo": fin(nose_lo),
        "nose_hi": fin(nose_hi),
        "ped_lo": fin(ped_lo),
        "rpm_lo": fin(rpm_lo),
        "spare_lo": fin(spare_lo),
    }


def cmd_break(args: argparse.Namespace) -> None:
    def body(guard: Guard, start: dict[str, Any]) -> None:
        h0 = start.get("m_agl")
        if args.direction == "away":
            say("break away", "cbtm_break_away")
        else:
            say(f"break turn {args.direction}", "cbtm_break")
        metrics = _break_poll(guard, h0)
        print(
            "break {}: band~{} s (bank-return approximation) bank_max={} h0={} "
            "h_lo={} h+20s={} speed {}..{} c_hi={} left_lo={} pitch_rate_max={} "
            "nose {}..{} ped_lo={} rpm_lo={} spare_lo={}".format(
                args.direction,
                _fmt(metrics["band_t"]),
                _fmt(metrics["bank_max"]),
                _fmt(metrics["h0"]),
                _fmt(metrics["h_lo"]),
                _fmt(metrics["h_post_end"]),
                _fmt(metrics["speed_lo"]),
                _fmt(metrics["speed_hi"]),
                _fmt(metrics["c_hi"]),
                _fmt(metrics["left_lo"]),
                _fmt(metrics["pitch_rate_max"]),
                _fmt(metrics["nose_lo"]),
                _fmt(metrics["nose_hi"]),
                _fmt(metrics["ped_lo"]),
                _fmt(metrics["rpm_lo"]),
                _fmt(metrics["spare_lo"]),
            ),
            flush=True,
        )

    run_marked(
        args.label or f"break {args.direction}",
        "break",
        {"direction": args.direction},
        body,
        args.settle_timeout,
        None,
    )


def _fmt(v: float | None) -> str:
    return f"{v:.2f}" if isinstance(v, (int, float)) else "n/a"


def cmd_law(args: argparse.Namespace) -> None:
    """Set one of the one law's in-flight values (Export.lua's
    `debug_api.lua` lists which, and bounds each), or `reset` them all, and
    mark it in events.jsonl. The ack says what was set or why not."""
    if args.key == "reset":
        body: dict[str, Any] = {"reset": True}
    else:
        if args.value is None or not math.isfinite(args.value):
            raise SystemExit("law KEY VALUE (a finite number), or: law reset")
        body = {"key": f"one_law__{args.key}", "value": args.value}
    print(_call(f"{_collector()}/debug/profile", body))
    row = latest()
    t = float(row.get("t", 0.0))
    label = f"law {args.key} {'' if args.value is None else args.value}".strip()
    event(label, "law", body, t, t, row, "set")


def cmd_release(_: argparse.Namespace) -> None:
    print(_call(f"{_collector()}/debug/release", {}))


def cmd_settle(args: argparse.Namespace) -> None:
    settle(
        args.timeout,
        speed=args.speed,
        agl=args.agl,
        need_headroom=not args.any_collective,
    )


# -- reading back ------------------------------------------------------------------------


def metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    def rng(k: str) -> str:
        v = [r[k] for r in rows if isinstance(r.get(k), (int, float))]
        return f"{min(v):+.1f}..{max(v):+.1f}" if v else "-"

    return {
        k: rng(k)
        for k in ("pitch", "thetadot", "bank", "v_u", "ias", "m_agl", "rpm", "eng")
    }


def cmd_events(_: argparse.Namespace) -> None:
    d = session_dir()
    events = (
        [json.loads(line) for line in (d / "events.jsonl").read_text().splitlines()]
        if (d / "events.jsonl").is_file()
        else []
    )
    trace = (
        [
            with_ias(json.loads(line))
            for line in (d / "trace.jsonl").read_text().splitlines()
        ]
        if (d / "trace.jsonl").is_file()
        else []
    )
    for ev in events:
        w = [r for r in trace if ev["t0"] - 0.5 <= r["t"] <= ev["t1"] + 1.0]
        print(f"{ev['t0']:8.1f} {ev['label']:<34} {ev['result']:<10} {metrics(w)}")


def _set_floor(floor_m: float) -> None:
    """`--floor`: the guard's floor and the manoeuvre start height (floor +
    100 m; none with no floor)."""
    global GUARD_FLOOR_M, START_MIN_AGL_M
    GUARD_FLOOR_M = max(0.0, floor_m)
    START_MIN_AGL_M = GUARD_FLOOR_M + 100.0 if GUARD_FLOOR_M > 0.0 else 0.0


def _set_gazelle() -> None:
    global _gazelle, GUARD_PITCH_DEG, GUARD_BANK_DEG
    _gazelle = True
    GUARD_PITCH_DEG, GUARD_BANK_DEG = GAZELLE_PITCH_DEG, GAZELLE_BANK_DEG


def main() -> None:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--floor",
        type=float,
        default=300.0,
        help="guard floor, m AGL (0 = none); manoeuvres start from floor + 100",
    )
    p.add_argument(
        "--gazelle", action="store_true", help="the SA342's tighter guard limits"
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("record")
    s.add_argument("session")
    sub.add_parser("status")
    sub.add_parser("events")
    sub.add_parser("take")
    sub.add_parser("handback")
    s = sub.add_parser("goal")
    s.add_argument("--hdg", type=float)
    s.add_argument("--agl", type=float)
    s.add_argument("--speed", type=float)
    s.add_argument("--wait", action="store_true")
    s.add_argument("--hold", type=float, default=0.0, help="s, under the goal watch")
    s.add_argument("--brisk", action="store_true", help="with --hold: a hard speed-up")
    s.add_argument("--label")
    s.add_argument("--timeout", type=float, default=120.0)
    s = sub.add_parser("settle")
    s.add_argument("--speed", type=float)
    s.add_argument("--agl", type=float)
    s.add_argument("--timeout", type=float, default=90.0)
    s.add_argument("--any-collective", action="store_true")
    for name in ("steps", "move", "spooldown"):
        s = sub.add_parser(name)
        s.add_argument("--label")
        s.add_argument(
            "--settle-timeout",
            type=float,
            default=90.0,
            help="0 = start now without the settled check",
        )
        if name == "steps":
            s.add_argument("--size", type=float, default=0.05)
        elif name == "move":
            s.add_argument("axis", choices=AXES)
            s.add_argument("delta", type=float, nargs="?", default=0.0)
            s.add_argument(
                "--to", type=float, help="absolute physical value instead of delta"
            )
            s.add_argument("--ramp", type=float, default=0.25)
            s.add_argument("--hold", type=float, default=3.0)
            s.add_argument("--back", type=float, default=0.25)
            s.add_argument("--stick-held", action="store_true")
        else:
            s.add_argument("--eng", type=float, default=82.0)
            s.add_argument(
                "--low", type=float, default=-0.65, help="collective, lift terms"
            )
            s.add_argument("--raise", dest="raise_", type=float, default=0.4)
            s.add_argument("--ramp", type=float, default=4.0)
    s = sub.add_parser("break")
    s.add_argument("direction", choices=("left", "right", "away"))
    s.add_argument("--label")
    s.add_argument(
        "--settle-timeout",
        type=float,
        default=90.0,
        help="0 = start now without the settled check",
    )
    sub.add_parser("release")
    s = sub.add_parser("law")
    s.add_argument(
        "key", help="one-law value (k_rate_pitch, lead_wait_from, ...) or 'reset'"
    )
    s.add_argument("value", type=float, nargs="?")
    args = p.parse_args()
    _set_floor(float(args.floor))
    if args.gazelle:
        _set_gazelle()
    handlers = {
        "record": cmd_record,
        "status": cmd_status,
        "events": cmd_events,
        "take": cmd_take,
        "handback": cmd_handback,
        "goal": cmd_goal,
        "settle": cmd_settle,
        "steps": cmd_steps,
        "move": cmd_move,
        "spooldown": cmd_spooldown,
        "break": cmd_break,
        "release": cmd_release,
        "law": cmd_law,
    }
    try:
        handlers[args.cmd](args)
    except Aborted as exc:
        print(f"ABORTED: {exc}", flush=True)
        sys.exit(3)


if __name__ == "__main__":
    main()
