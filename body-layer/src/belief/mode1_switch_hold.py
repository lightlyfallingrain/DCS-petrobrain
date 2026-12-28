"""`[[BL-B183]]`: while Petrovich flies mode 1, every SAU channel, the adjustable stops and both
pedal dampers stay OFF; at handover to the player they go ON once, SAU B (altitude) excepted.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; these are the simulated Mi-24P's cockpit switches, nothing here touches real hardware.

User, 2026-12-28: *"Monitor SAU channels, adjustable stops and pedal damper state when Mode 1 is
active. Keep them all OFF when Mode 1 is active. Do this in python or DCS lua, not lua rules. When
controls are handed to player put them all ON, once, do not monitor."* Same day: both dampers; B
stays OFF at handover (his 2026-11-28 rule); a correction is silent.

Pure decisions only. `body.py` builds the rows into a table (`make_effector_table`) and enqueues it
on the existing effector engine, the path a Lua rule's table takes, at three points:

- the poll `fd_mode` enters `"m1"` (`controls_to_petrovich_edge`): `entry_rows`;
- every poll in `"m1"`, once no hold table has been queued or running for `MODE1_HOLD_RETRY_S`:
  `correction_rows` over the continuous watched-args feed;
- the poll the controls go to the player, any cause (`controls_to_player_edge`): `handover_rows`.

**SAU channel state is read from the channel's green ON lamp**, not its buttons: the ON/OFF
buttons are momentary, so their own args carry only the click pulse (`effectors.toml`'s
`blind_write` notes). Lamp args are from DCS-BIOS `Mi-24P.lua` (third party, not checked against
the local install). A channel whose lamp reads unlit or absent is never pressed by a correction;
the entry table presses every OFF button regardless, as the Lua rule did.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Final

import tuning
from belief.effector_engine import EffectorRunState
from belief.effector_registry import EffectorDef
from belief.effector_sequences import Row, SwitchRow, WaitRow

#: Quiet time after the last hold table before a correction, seconds. The feed shows a switch a
#: poll or two after its write, so a shorter gap could press again on a stale reading.
MODE1_HOLD_RETRY_S: Final[float] = tuning.real(
    "belief.mode1_switch_hold.MODE1_HOLD_RETRY_S",
    2.0,
    lo=0.5,
    hi=10.0,
    status="judgement",
)

#: How long a momentary SAU button is held before release (debug 2026-11-29, defect 4: the
#: `press` helper `switches.lua` used).
_PRESS_HOLD_S: Final[float] = 0.5

#: Green channel-ON lamps, by channel: H heading, K bank, T pitch, B altitude.
SAU_ON_LAMP_ARGS: Final[Mapping[str, int]] = {"h": 279, "k": 281, "t": 294, "b": 296}

_SAU_CHANNELS: Final[tuple[str, ...]] = ("h", "k", "t", "b")
#: B (altitude) stays off at handover (user, 2026-11-28 and 2026-12-28).
_HANDOVER_SAU_CHANNELS: Final[tuple[str, ...]] = ("h", "k", "t")
_STOPS: Final[str] = "p_spuu_power"
#: (damper, its cover): pilot's, then operator's.
_DAMPERS: Final[tuple[tuple[str, str], ...]] = (
    ("p_pedal_damper", "p_pedal_damper_cover"),
    ("p_pedal_damper_op", "p_pedal_damper_op_cover"),
)

#: Every table this module builds is labelled with this prefix, so a queued one can be found.
TABLE_LABEL_PREFIX: Final[str] = "mode1-hold-"
ENTRY_LABEL: Final[str] = TABLE_LABEL_PREFIX + "entry"
CORRECTION_LABEL: Final[str] = TABLE_LABEL_PREFIX + "correction"
HANDOVER_LABEL: Final[str] = TABLE_LABEL_PREFIX + "handover"


def _sau_button(channel: str, state: str) -> str:
    return f"p_sau_{channel}_channel_{state}"


def required_effectors() -> tuple[str, ...]:
    """Every effector name the three tables write."""
    names = [_sau_button(c, s) for c in _SAU_CHANNELS for s in ("off", "on")]
    names.append(_STOPS)
    for damper, cover in _DAMPERS:
        names.extend((damper, cover))
    return tuple(names)


def enabled(registry: Mapping[str, EffectorDef]) -> bool:
    """Whether `registry` (the flown aircraft's) has every effector the hold writes. An aircraft
    without them gets no hold at all, rather than a partial one."""
    return all(name in registry for name in required_effectors())


def polled_args(registry: Mapping[str, EffectorDef]) -> dict[int, str]:
    """The continuous-feed args the corrections read, `{arg: reason}` in the shape of
    `sight_effector.REQUIRED_POLLED_ARGS`; empty when the hold is not `enabled`."""
    if not enabled(registry):
        return {}
    args = {arg: f"mode1_hold sau_{c}_on_lamp" for c, arg in SAU_ON_LAMP_ARGS.items()}
    args[registry[_STOPS].arg] = f"mode1_hold {_STOPS}"
    for damper, _cover in _DAMPERS:
        args[registry[damper].arg] = f"mode1_hold {damper}"
    return args


def _row(effector: str, value: str) -> SwitchRow:
    return SwitchRow(
        condition=None, effector=effector, value=value, petrovich_says="", comment=""
    )


def _press(button: str) -> list[Row]:
    return [_row(button, "on"), WaitRow(wait_s=_PRESS_HOLD_S), _row(button, "off")]


def _damper_off(damper: str, cover: str) -> list[Row]:
    return [_row(cover, "open"), _row(damper, "off")]


def _damper_on(damper: str, cover: str) -> list[Row]:
    return [_row(damper, "on"), _row(cover, "closed")]


def entry_rows() -> list[Row]:
    """Everything OFF: every SAU channel's OFF button, the stops, both dampers."""
    rows: list[Row] = []
    for channel in _SAU_CHANNELS:
        rows.extend(_press(_sau_button(channel, "off")))
    rows.append(_row(_STOPS, "off"))
    for damper, cover in _DAMPERS:
        rows.extend(_damper_off(damper, cover))
    return rows


def handover_rows() -> list[Row]:
    """Everything ON for the player except SAU B: H, K, T, the stops, both dampers."""
    rows: list[Row] = []
    for channel in _HANDOVER_SAU_CHANNELS:
        rows.extend(_press(_sau_button(channel, "on")))
    rows.append(_row(_STOPS, "on"))
    for damper, cover in _DAMPERS:
        rows.extend(_damper_on(damper, cover))
    return rows


def _reads_on(readback: Mapping[str, float], arg: int, on: float, off: float) -> bool:
    """Whether `arg` reads nearer `on` than `off`. Absent or non-finite reads as not on: a
    correction acts only on what it can see."""
    raw = readback.get(str(arg))
    if raw is None or not math.isfinite(raw):
        return False
    return abs(raw - on) < abs(raw - off)


def correction_rows(
    readback: Mapping[str, float] | None, registry: Mapping[str, EffectorDef]
) -> list[Row]:
    """The OFF rows for whatever `readback` (the watched-args feed's `"args"`) shows ON; empty
    when nothing is, when there is no readback, or when the hold is not `enabled`."""
    if readback is None or not enabled(registry):
        return []
    rows: list[Row] = []
    for channel in _SAU_CHANNELS:
        if _reads_on(readback, SAU_ON_LAMP_ARGS[channel], on=1.0, off=0.0):
            rows.extend(_press(_sau_button(channel, "off")))
    stops = registry[_STOPS]
    if _reads_on(readback, stops.arg, stops.values["on"], stops.values["off"]):
        rows.append(_row(_STOPS, "off"))
    for damper, cover in _DAMPERS:
        damper_def = registry[damper]
        if _reads_on(
            readback, damper_def.arg, damper_def.values["on"], damper_def.values["off"]
        ):
            rows.extend(_damper_off(damper, cover))
    return rows


def hold_table_queued(state: EffectorRunState) -> bool:
    """Whether a table this module built is still waiting or running."""
    return any(
        run.table.label.startswith(TABLE_LABEL_PREFIX) for run in state.table_queue
    )


def correction_due(last_busy_sim: float | None, now_sim: float) -> bool:
    """Whether `MODE1_HOLD_RETRY_S` has passed since a hold table was last queued or running
    (always, before the first)."""
    return last_busy_sim is None or now_sim - last_busy_sim >= MODE1_HOLD_RETRY_S
