"""The allowlisted action registry (`plans/speech-rules/plan.md` D5) --
what a rule handler may actually *do*, as opposed to what it may *say*
(`engine.py`'s `say`/`unable`/`digits`). One namespace table per action
family (`flight`, `effector`, later `weapons`/`marks`/...), each action an
explicit name with a bounded, typed parameter list -- the same shape
`belief.tool_api.BrainTool`/`ParamSpec` already use for the brain's own
tool surface (D5: "reuses `BrainTool`'s shape: name, typed `ParamSpec`, an
invoke over a body-bound context, and validation in Python of every value
Lua passes in"), not reused directly (`TOOL_SET`/`BRAIN_TOOLS` are
read-only brain-facing queries returning `{facts, summary,
phrasing_hints}`; actions have small, effecting results and no brain
caller at all).

**Every value Lua passes in is validated here, in Python, before the
underlying method ever sees it** -- type and bounds, mirroring
`brain_reply.validate_tool_call`'s posture for the same reason (security
memory `project_ai_pilot_goal_lua_dispatch_missing_validation`): a rule
file is trusted enough to run (`[[BL-17]]`'s own sandbox is what bounds
what it can reach), but never trusted enough to hand a value straight to
a method that assumes its caller already checked it.

An action's own body is extracted from the pre-rules Python handler it
replaces (`CrewConsole.increment_ai_heading`, from `_handle_turn_heading_
relative`) rather than duplicated -- so a future brain- or confirm-band-
driven path, if one is ever added here, calls the exact same code a rule
does."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, Literal, cast

from dcs_coords import dcs_to_wgs84, wgs84_to_dcs
from dcs_coords.mgrs import mgrs_to_wgs84, wgs84_to_mgrs
from dcs_coords.snail import MAX_DEPTH as SNAIL_MAX_DEPTH
from dcs_coords.snail import dcs_to_snail, snail_to_dcs
from perception.geometry import GeoPosition

if TYPE_CHECKING:
    from belief.crew_console import CrewConsole

#: Cap on any free-text spoken line a rule produces via this module's own
#: action wrappers -- today, `effector.write`'s `says`. The same bound
#: `engine.py`'s `say()` enforces on every line spoken through *that*
#: path (`_SinkHolder.say`); declared here, and imported by `engine.py`,
#: rather than duplicated there, because `engine.py` already imports from
#: this module (D5) and the reverse import would cycle. Stage 3d review
#: Required Fix 3 (`plans/speech-rules/review-stage3d.md`): the plan's
#: own D20 text promised `says` is "a free-text, length-capped string
#: (the same cap `say()` already enforces)," but nothing enforced it
#: until this fix.
MAX_SAY_LEN: Final[int] = 500

#: One row of a Lua-built effector table as it crosses into `body.py`
#: (`plans/lua-trigger-rules/plan.md`): `(effector, value, says)` for a
#: switch row, a bare number of seconds for a wait row. Plain values, so
#: `rules/` never imports `belief.effector_sequences`' row types.
TableRowSpec = tuple[str, str, str] | float

#: Input limits for a Lua-built table -- a rule-file error past them, not
#: behaviour tuning. The `.md` format bounds both only below (>= 0); the
#: upper bounds are a first cut so one table cannot hold the serial queue
#: (U4) for minutes: the longest shipped wait is 0.5 s and the largest
#: shipped step delay is the 1.0 s default.
TABLE_WAIT_MAX_S: Final[float] = 60.0
TABLE_STEP_DELAY_MAX_S: Final[float] = 10.0

#: DCS `x`/`z` bound, metres -- generous for every theatre map (the same
#: +-2,000,000 `point.*` already accepts). The real off-map check is the
#: loaded region's own extent, inside the `mark.add` closure.
_COORD_LIMIT_M: Final[int] = 2_000_000


@dataclass(frozen=True)
class MarkActionOps:
    """`plans/set-mark/plan.md` Stage 2 -- the closures `MARK_ACTIONS`
    call, built once in `body.py` over the live `MissionMemory`/
    `ConsolePerceptionRunner` (same "closure built in `body.py`, held on
    `ActionContext`" shape `request_effector_write` already uses, for the
    same import-direction reason -- see `ActionContext.mark_ops`'s own
    field docstring).

    Each closure's own `dict[str, object]` return already has the
    `{"ok": ..., ...}` shape `rules.engine`'s action wrapper expects --
    built that way by the `body.py` closure itself, not reshaped here."""

    here: Callable[[], dict[str, object]]
    target: Callable[[], dict[str, object]]
    #: `plans/set-mark/plan.md` Stage 5 -- "mark it"/"mark that"
    #: (`[[BL-B102]]`'s referent form, injected onto this same token by
    #: `audio-adapter`'s `command_matcher._parse_mark_slots` independently
    #: of whether the Lua pattern's own literal words matched -- see
    #: `config/rules/marks.lua`'s own `mark_target` handler, which
    #: branches on `s.referent`). `descriptor`/`clock` mirror `_resolve_
    #: referent_target`'s own optional qualifiers.
    target_referent: Callable[[str | None, int | None], dict[str, object]]
    exists: Callable[[int], dict[str, object]]
    from_mark: Callable[[int, int, int], dict[str, object]]
    from_waypoint: Callable[[int, int, int], dict[str, object]]
    snail: Callable[[str, str, str], dict[str, object]]
    #: `[[BL-20]]` Stage 6 -- "fly to mark N".
    fly_to: Callable[[int], dict[str, object]]
    #: Lua mark access (user direction, 2026-12-13): `mark.add(coord,
    #: label)` / `mark.get(index)` / `mark.count()`. Optional so an older
    #: construction site keeps working; a missing closure answers
    #: `"NOT_READY"`. `add` takes whole-metre DCS `(x, z)` and an optional
    #: label; `get` answers `{"ok": True, "found": False}` for no such mark.
    add: Callable[[int, int, str | None], dict[str, object]] | None = None
    get: Callable[[int], dict[str, object]] | None = None
    count: Callable[[], dict[str, object]] | None = None


@dataclass(frozen=True)
class WaypointActionOps:
    """`plans/waypoints/plan.md` Stage 3 -- the closures `WAYPOINT_ACTIONS`
    call, built in `body.py` over the live mission waypoints (same
    "closure built in `body.py`, held on `ActionContext`" shape as
    `MarkActionOps`).

    Raw `get` dict contract: `{"ok": True, "found": False}` for no such
    waypoint, else `{"ok": True, "found": True, "index", "x", "z",
    "altitude" (DCS ground height or None), "label",
    "planned_altitude_m", "planned_altitude_ref", "speed_mps", "tot",
    "notes", "action"}`. `fly_to` answers like `mark.fly_to`
    (`heading_deg`, `already_there`) or the reason `"NO_SUCH_WAYPOINT"`."""

    get: Callable[[int], dict[str, object]]
    count: Callable[[], dict[str, object]]
    fly_to: Callable[[int], dict[str, object]]


@dataclass
class ActionContext:
    """Binds the action registry to one live `CrewConsole` -- the single
    collaborator Stage 2's one action needs. Built once in `body.py` and
    held for the process lifetime: a mission restart resets `CrewConsole`'s
    own fields in place (`reset_for_new_mission`) without replacing the
    object, so an action wrapper closed over this context at rule-load
    time stays valid across a restart without the rules needing to
    reload.

    `request_effector_write` (`[[BL-17]]` D20, `plans/speech-rules/
    plan.md` Stage 3d) is the one other collaborator this context carries
    -- a closure built in `body.py` the same way `speech_log_sink`/
    `rule_runner` already are, validating `effector.write`'s own `name`/
    `value` against the live aircraft registry and, on success, enqueuing
    a rule-originated write against `body.py`'s own runner-owned
    `belief.effector_engine.EffectorRunState` (never called directly from
    this module -- see `_write_effector`'s own docstring for why).
    `None` for a bare `ActionContext` built with no live registry/runner
    to close over (e.g. `--print-rules`'s own standalone load, which
    never dispatches a rule) -- `_write_effector` degrades gracefully
    rather than crashing in that case."""

    console: CrewConsole
    request_effector_write: (
        Callable[[str, str, str | None], dict[str, object]] | None
    ) = None
    #: `plans/set-mark/plan.md` Stage 2 -- the real mission-memory write
    #: (and the belief-package reads `mark.target`/`mark.from_mark` need)
    #: must stay on the `belief`/`mission_memory` side of Decision 1's
    #: import-direction wall, not inside `rules/` -- same reasoning as
    #: `request_effector_write` above. Built once in `body.py`, the same
    #: place that closure is built. `None` for a bare `ActionContext`
    #: built with no live `MissionMemory`/runner to close over (e.g.
    #: `--print-rules`'s own standalone load) -- every `mark.*` action
    #: degrades to `"NOT_READY"` rather than crashing in that case.
    mark_ops: MarkActionOps | None = None
    #: `plans/waypoints/plan.md` Stage 3 -- the mission-waypoint
    #: closures behind `waypoint.*`, built in `body.py` the same way
    #: `mark_ops` is. `None` for a bare `ActionContext` -- every
    #: `waypoint.*` action then answers `"NOT_READY"`.
    waypoint_ops: WaypointActionOps | None = None
    #: The current sim time for an action that registers a task
    #: (`point.scan`) -- `runner.last_t_sim`, read live by a closure built
    #: in `body.py` (same posture as `_mark_now_sim`: actions run on the
    #: dispatch thread with no `now_sim` passed down through Lua). `None`
    #: for a bare `ActionContext` (`--print-rules`) -- `point.scan` then
    #: answers `"NOT_READY"`.
    now_sim: Callable[[], float | None] | None = None
    #: The loaded theatre's name, read live (a mission restart can switch
    #: theatre) -- what `coord` conversions (lat/lon, MGRS, snail) project
    #: on. `None` (or a `None` answer) makes them answer `"NOT_READY"`.
    theatre: Callable[[], str | None] | None = None
    #: `plans/lua-trigger-rules/plan.md` Stage 2 -- `t.row(effector,
    #: value)`'s check against the live aircraft registry, built in
    #: `body.py` like `request_effector_write`. Returns `None` when the
    #: row is good, else the reason (a rule-file error at that line).
    #: `None` here (a bare context) rejects every row.
    validate_effector_row: Callable[[str, str], str | None] | None = None
    #: `effector.execute(t)`'s hand-off: rows, the table's own step delay
    #: (`None` = the engine default), and the rule file's name. Returns
    #: `None` when queued, else the reason. `None` here makes `execute` a
    #: no-op.
    request_effector_table: (
        Callable[[list[TableRowSpec], float | None, str], str | None] | None
    ) = None


@dataclass(frozen=True)
class ActionParam:
    """One action parameter. `kind="int"` (default, every Stage 2
    action's own shape) is a bounded integer, checked against `lo`/`hi`.
    `kind="str"` (`[[BL-17]]` D20) is a plain string -- type-checked
    here, generically; whether a given string value is itself *legal*
    (e.g. a known effector name) is the owning action's own job inside
    `invoke`, which already returns a `reason` string of its own
    choosing (D6) -- this keeps the generic wrapper below from needing to
    know what any one action's strings mean, rather than growing a
    second, dynamic vocabulary-lookup mechanism here.

    `optional=True` (D20) marks a trailing parameter Lua may omit from
    the call entirely, or pass as an explicit `nil` -- `invoke` then
    receives `None` for it rather than the call being rejected for wrong
    arity. Only ever the *last* parameter(s) in an `Action.params` tuple;
    `Action.__post_init__` enforces that ordering."""

    name: str
    #: `"real"` (2026-12-13, `coord.latlon`) -- a finite number checked
    #: against `lo`/`hi` and passed on as a `float`, not rounded.
    kind: Literal["int", "str", "real"] = "int"
    lo: float = 0
    hi: float = 0
    optional: bool = False


@dataclass(frozen=True)
class Action:
    """One callable action, named for its Lua call site (`flight.
    increment_heading`, the namespace plus this `name`). `invoke` receives
    already-validated arguments (every `params` entry checked against its
    own type/bounds first; an omitted optional trailing parameter arrives
    as `None`) and returns a flat `{"ok": bool, "reason": str | None,
    ...}`-shaped dict (D5/D6). On `ok = false`, `engine.py` raises
    `RuleUnable(reason)` and the handler never sees the dict (user,
    2026-11-18); on success it is converted to a genuine Lua table before
    it reaches the handler, never handed over as a raw Python object
    (`sandbox.py`'s module docstring)."""

    name: str
    params: tuple[ActionParam, ...]
    invoke: Callable[[ActionContext, dict[str, object]], dict[str, object]]

    def __post_init__(self) -> None:
        seen_optional = False
        for param in self.params:
            if param.optional:
                seen_optional = True
            elif seen_optional:
                raise ValueError(
                    f"action {self.name!r}: required parameter {param.name!r} "
                    "follows an optional one -- optional parameters must be "
                    "the trailing ones"
                )


def _by_mode(
    *,
    overlay: Callable[[ActionContext, dict[str, object]], dict[str, object]],
    axes: Callable[[ActionContext, dict[str, object]], dict[str, object]],
) -> Callable[[ActionContext, dict[str, object]], dict[str, object]]:
    """BL-16 mode 1 Decision 21 -- one combinator replacing an if-branch
    that would otherwise be repeated in every one of the 16 shipped
    flight actions it wraps below. `CrewConsole.flight_mode()` is the
    one place that decides which mode is live (that method's own
    docstring); `overlay` keeps today's mode-2 body unchanged, `axes` is
    the new mode-1 counterpart. `flight_mode() is None` (nobody flying)
    routes to `overlay` too -- defensive, not reachable in practice: the
    category gate (`rules.gates`) already refused before any `_by_mode`-
    wrapped action's `invoke` is ever called, so `flight_mode()` is
    never `None` here; this is the same safe default mode 2 already had
    before mode 1 existed, not a new behaviour.

    **Why not separate mode-1 rules, or a branch inside each `CrewConsole`
    method** -- the two alternatives considered and why they lose: a
    second rule per command would duplicate the wording (D9's collision
    check would then disable both copies), and a branch inside each
    method would scatter the mode decision across 17 places instead of
    this one."""

    def invoke(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
        if ctx.console.flight_mode() == "axes":
            return axes(ctx, args)
        return overlay(ctx, args)

    return invoke


def _increment_heading(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    delta_deg = args["delta_deg"]
    assert isinstance(delta_deg, int)
    return ctx.console.increment_ai_heading(delta_deg)


def _axes_increment_heading(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    delta_deg = args["delta_deg"]
    assert isinstance(delta_deg, int)
    return ctx.console.axes_increment_heading(delta_deg)


def _int_arg(args: dict[str, object], name: str) -> int:
    # The wrapper has already validated every `kind="int"` param; this only
    # narrows the type, the same way `_increment_heading` does inline.
    value = args[name]
    assert isinstance(value, int)
    return value


def _set_heading(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.set_heading(_int_arg(args, "deg"))


def _axes_set_heading(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.axes_set_heading(_int_arg(args, "deg"))


def _level_flight(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.level_flight()


def _axes_level_flight(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    return ctx.console.axes_level_flight()


def _set_speed(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.set_speed(_int_arg(args, "value"))


def _axes_set_speed(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.axes_set_speed(_int_arg(args, "value"))


def _set_speed_max(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.set_speed_max()


def _axes_set_speed_max(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    return ctx.console.axes_set_speed_max()


def _step_speed(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.step_speed(_int_arg(args, "sign"))


def _axes_step_speed(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.axes_step_speed(_int_arg(args, "sign"))


def _set_altitude(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.set_altitude(
        _int_arg(args, "m"), _int_arg(args, "reference_code")
    )


def _axes_set_altitude(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    return ctx.console.axes_set_altitude(
        _int_arg(args, "m"), _int_arg(args, "reference_code")
    )


def _step_altitude(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.step_altitude(_int_arg(args, "delta_m"))


def _axes_step_altitude(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    return ctx.console.axes_step_altitude(_int_arg(args, "delta_m"))


def _hold_altitude(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.hold_altitude()


def _axes_hold_altitude(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    return ctx.console.axes_hold_altitude()


def _level_off(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.level_off()


def _axes_level_off(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.axes_level_off()


def _hvrt_translate_left(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    return ctx.console.hvrt_translate("left")


def _hvrt_translate_right(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    return ctx.console.hvrt_translate("right")


def _hvrt_translate_forward(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    return ctx.console.hvrt_translate("forward")


def _hvrt_translate_back(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    return ctx.console.hvrt_translate("back")


def _hvrt_hold(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.hvrt_hold()


def _hvrt_step_up(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.hvrt_step("up")


def _hvrt_step_down(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.hvrt_step("down")


def _axes_hvrt_unready(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    """BL-16 mode 1 Decision 21's shared axes body for every `hvrt_*`
    action -- "Mode 1 is forward flight only (Decision 3), so the hover
    words have no meaning here," always `NOT_READY`. Shared by all five
    (`hvrt_translate_*` x4, `hvrt_hold`, `hvrt_step_*` x2 -- the same
    "one zero-argument action per bare word, sharing one body" shape the
    overlay versions already use) since the response never varies."""
    return {"ok": False, "reason": "NOT_READY"}


def _cbtm_align(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.cbtm_align()


def _cbtm_align_for_launch(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    return ctx.console.cbtm_align_for_launch()


def _cbtm_break(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.cbtm_break(cast(Literal[-1, 1], _int_arg(args, "sign")))


def _cbtm_break_away(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.cbtm_break_away()


def _axes_cbtm_align_unready(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    """BL-16 mode 2 Stage P3+P4, main-loop amendment (2026-11-18): "align"/
    "align for launch" are mode-2-only, **permanently** (E-P20, the
    user's own answer -- the 9K113 is gated behind the CPG view, which
    is gated behind mode 2; mode 1 could only ever reach this if ED
    itself allowed the CPG view without AI flight control). `AI_OVERLAY`
    is the existing closed reason `turn_continuous` already uses for
    "this concept does not exist outside the AI overlay" -- same
    wording, same meaning, here extended to the two align commands."""
    return {"ok": False, "reason": "AI_OVERLAY"}


def _axes_break_turn(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """Mode-1 batch (`plans/flight-control/plan.md`, "Revised
    2026-11-19", Decision 27) -- the real mode-1 axes body for `flight.
    cbtm_break`, replacing the withdrawn `_axes_cbtm_break_unready`
    stub. `rate_deg_s` is the rule's own `BREAK_TURN_RATE_DEG_S`
    (`config/rules/flight.lua`), passed through as a plain float -- the
    rate belongs to the command that set it (F-M2), never a Python
    constant."""
    sign = cast(Literal[-1, 1], _int_arg(args, "sign"))
    rate = _int_arg(args, "rate_deg_s")
    return ctx.console.axes_break_turn(sign, float(rate))


def _axes_break_away(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """Mode-1 batch Decision 27's real axes body for `flight.cbtm_
    break_away`, same reasoning as `_axes_break_turn` above."""
    rate = _int_arg(args, "rate_deg_s")
    return ctx.console.axes_break_away(float(rate))


def _turn_continuous(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """BL-16 mode 1 Decision 21's `flight.turn_continuous` -- "turn
    left/right" with no degrees heard. **Not** `_by_mode`-wrapped: mode
    2 has no overlay body to dispatch to at all (there is no "continuous
    turn" concept on the AI-pilot wheel), so this checks `flight_mode()`
    itself rather than taking an `overlay=` callable that would have
    nothing to call. In overlay mode this is the one closed-reason
    change to mode 2 the plan names: "'turn left' with no degrees used
    to fall through as an unmatched command" -- now answers "Unable, AI
    overlay." instead."""
    sign = _int_arg(args, "sign")
    if ctx.console.flight_mode() == "axes":
        return ctx.console.axes_turn_continuous(cast(Literal[-1, 0, 1], sign))
    return {"ok": False, "reason": "AI_OVERLAY"}


def _take_controls(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """BL-16 mode 1 Decision 22's `flight.take_controls(says)`."""
    says = args["says"]
    assert isinstance(says, str)
    return ctx.console.take_controls(says)


def _release_controls(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """BL-16 mode 1 Decision 22's `flight.release_controls()`."""
    return ctx.console.release_controls()


#: `[[BL-17]]` Stage 4 (`plans/speech-rules/plan.md` D18) -- one action per
#: extracted flight handler. Every numeric bound is generous for the
#: grammar that feeds it (never domain-tight): the action's own job is to
#: validate type and bounds, not to re-enforce a range the pattern grammar
#: already restricts (D5's "never trusted enough to hand a value straight
#: to a method that assumes its caller already checked it" cuts both
#: ways -- generous here is what keeps this action usable if a later rule
#: ever composes a wider pattern onto the same action).
#:
#: `reference_code`/`sign`/`delta_m` are how a closed, three-or-fewer-way
#: Lua-side directive (`[<reference:radar|barometric>]`, `<direction:
#: down|up>`, `<direction:climb|descend>`) reaches an action that can only
#: ever take a bounded int (`ActionParam`'s own shape) -- the rule's own
#: handler resolves the word-set into a small integer before calling,
#: exactly the same "Lua resolves a directive into a number" idiom
#: `increment_heading`'s own sign flip (`s.direction == "left" and
#: -s.degrees or s.degrees`) already uses, just generalised from a
#: continuous range to a closed set of two or three. `hvrt_translate_*`/
#: `hvrt_step_*` take the opposite approach -- one zero-argument action
#: per bare direction word, since each is already its own rule id with no
#: slot to carry a value at all (the same "one enumerated token per word"
#: shape `crew_console.py`'s own `hvrt_translate`/`hvrt_step` methods'
#: docstrings describe) -- sharing one Python method, not duplicating it.
#:
#: **BL-16 mode 1 Decision 21** (`plans/flight-control/plan.md`, "Revised
#: 2026-11-18"): every one of the sixteen pre-existing actions below is
#: now `_by_mode`-wrapped -- `overlay=` is the unchanged mode-2 body,
#: `axes=` is the new mode-1 one (`_by_mode`'s own docstring on why one
#: combinator replaces a 17-way-repeated branch). `turn_continuous`/
#: `take_controls`/`release_controls` are new actions with no mode-2
#: counterpart to wrap -- see each one's own docstring for why.
#:
#: **BL-16 mode 2 Stage P3+P4** (`plans/flight-control/plan.md`, "Revised
#: 2026-11-18 -- Stages P3+P4 ready to build", main-loop amendment): the
#: four `cbtm_*` actions are also `_by_mode`-wrapped. `cbtm_align`/`cbtm_
#: align_for_launch`'s `axes=` bodies are a permanent refusal (`AI_
#: OVERLAY`, E-P20) -- see `_axes_cbtm_align_unready`'s own docstring.
#: `cbtm_break`/`cbtm_break_away`'s `axes=` bodies were the same kind of
#: refusal (`NOT_READY`) until the mode-1 batch (`plans/flight-control/
#: plan.md`, "Revised 2026-11-19") replaced them with `_axes_break_turn`/
#: `_axes_break_away` -- the real mode-1 break mechanism.
FLIGHT_ACTIONS: tuple[Action, ...] = (
    Action(
        name="increment_heading",
        params=(ActionParam(name="delta_deg", lo=-359, hi=359),),
        invoke=_by_mode(overlay=_increment_heading, axes=_axes_increment_heading),
    ),
    Action(
        name="set_heading",
        params=(ActionParam(name="deg", lo=0, hi=359),),
        invoke=_by_mode(overlay=_set_heading, axes=_axes_set_heading),
    ),
    Action(
        name="level_flight",
        params=(),
        invoke=_by_mode(overlay=_level_flight, axes=_axes_level_flight),
    ),
    Action(
        name="set_speed",
        params=(ActionParam(name="value", lo=0, hi=9999),),
        invoke=_by_mode(overlay=_set_speed, axes=_axes_set_speed),
    ),
    Action(
        name="set_speed_max",
        params=(),
        invoke=_by_mode(overlay=_set_speed_max, axes=_axes_set_speed_max),
    ),
    Action(
        name="step_speed",
        params=(ActionParam(name="sign", lo=-1, hi=1),),
        invoke=_by_mode(overlay=_step_speed, axes=_axes_step_speed),
    ),
    Action(
        name="set_altitude",
        params=(
            ActionParam(name="m", lo=0, hi=9999),
            ActionParam(name="reference_code", lo=0, hi=2),
        ),
        invoke=_by_mode(overlay=_set_altitude, axes=_axes_set_altitude),
    ),
    Action(
        name="step_altitude",
        params=(ActionParam(name="delta_m", lo=-9999, hi=9999),),
        invoke=_by_mode(overlay=_step_altitude, axes=_axes_step_altitude),
    ),
    Action(
        name="hold_altitude",
        params=(),
        invoke=_by_mode(overlay=_hold_altitude, axes=_axes_hold_altitude),
    ),
    Action(
        name="level_off",
        params=(),
        invoke=_by_mode(overlay=_level_off, axes=_axes_level_off),
    ),
    Action(
        name="turn_continuous",
        params=(ActionParam(name="sign", lo=-1, hi=1),),
        invoke=_turn_continuous,
    ),
    Action(
        name="cbtm_align",
        params=(),
        invoke=_by_mode(overlay=_cbtm_align, axes=_axes_cbtm_align_unready),
    ),
    Action(
        name="cbtm_align_for_launch",
        params=(),
        invoke=_by_mode(overlay=_cbtm_align_for_launch, axes=_axes_cbtm_align_unready),
    ),
    Action(
        name="cbtm_break",
        params=(
            ActionParam(name="sign", lo=-1, hi=1),
            # Mode-1 batch, Decision 27 -- the rule's own
            # `BREAK_TURN_RATE_DEG_S` (`config/rules/flight.lua`),
            # always supplied (never `optional=True`: the rule always
            # passes the constant, there is no "omitted" case). Mode
            # 2's own `_cbtm_break` simply does not read it.
            ActionParam(name="rate_deg_s", lo=1, hi=90),
        ),
        invoke=_by_mode(overlay=_cbtm_break, axes=_axes_break_turn),
    ),
    Action(
        name="cbtm_break_away",
        params=(ActionParam(name="rate_deg_s", lo=1, hi=90),),
        invoke=_by_mode(overlay=_cbtm_break_away, axes=_axes_break_away),
    ),
    Action(
        name="hvrt_translate_left",
        params=(),
        invoke=_by_mode(overlay=_hvrt_translate_left, axes=_axes_hvrt_unready),
    ),
    Action(
        name="hvrt_translate_right",
        params=(),
        invoke=_by_mode(overlay=_hvrt_translate_right, axes=_axes_hvrt_unready),
    ),
    Action(
        name="hvrt_translate_forward",
        params=(),
        invoke=_by_mode(overlay=_hvrt_translate_forward, axes=_axes_hvrt_unready),
    ),
    Action(
        name="hvrt_translate_back",
        params=(),
        invoke=_by_mode(overlay=_hvrt_translate_back, axes=_axes_hvrt_unready),
    ),
    Action(
        name="hvrt_hold",
        params=(),
        invoke=_by_mode(overlay=_hvrt_hold, axes=_axes_hvrt_unready),
    ),
    Action(
        name="hvrt_step_up",
        params=(),
        invoke=_by_mode(overlay=_hvrt_step_up, axes=_axes_hvrt_unready),
    ),
    Action(
        name="hvrt_step_down",
        params=(),
        invoke=_by_mode(overlay=_hvrt_step_down, axes=_axes_hvrt_unready),
    ),
    Action(
        name="take_controls",
        params=(ActionParam(name="says", kind="str"),),
        invoke=_take_controls,
    ),
    Action(name="release_controls", params=(), invoke=_release_controls),
)


def _write_effector(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`effector.write(name, value, says)` (`[[BL-17]]` D20) -- never
    touches `belief.effector_engine`/`belief.effector_registry` directly
    (D5's own "avoids a `belief` <-> `rules` import cycle" reasoning,
    applied here the same way `increment_ai_heading` avoids it): the
    real validation against the loaded aircraft's curated registry, and
    the actual `effector_engine.request_write` call, both live inside
    `ctx.request_effector_write`'s own closure, built in `body.py` where
    the live registry and the runner-owned `EffectorRunState` already
    are. An unknown effector name, an illegal value name for that
    effector, or (defensively) a context built with no registry/runner
    to close over all answer the same closed reason, `"UNKNOWN_EFFECTOR"`
    -- the request never reaches the engine in any of those cases.

    `says` is capped at `MAX_SAY_LEN` here, the same silent-truncation
    behaviour `say()` applies (Stage 3d review Required Fix 3) --
    checked before the closure is ever called, so neither the closure
    nor anything downstream of it (the engine, the eventual spoken line)
    ever sees an uncapped value."""
    name = args["name"]
    value = args["value"]
    says = args["says"]
    assert isinstance(name, str)
    assert isinstance(value, str)
    assert says is None or isinstance(says, str)
    if says is not None and len(says) > MAX_SAY_LEN:
        says = says[:MAX_SAY_LEN]
    if ctx.request_effector_write is None:
        return {"ok": False, "reason": "UNKNOWN_EFFECTOR"}
    return ctx.request_effector_write(name, value, says)


#: `effector.write(name, value, says)` (`[[BL-17]]` D20, Stage 3d) --
#: built now, as foundation, before any command group is ported onto it:
#: no sequence file is migrated and no shipped rule calls this yet (that
#: is Stage 5's own job). `says` is optional/free-text, not a vocabulary
#: check -- it is the eventual spoken confirmation text, the same role a
#: sequence row's `petrovich-says` cell already plays.
EFFECTOR_ACTIONS: tuple[Action, ...] = (
    Action(
        name="write",
        params=(
            ActionParam(name="name", kind="str"),
            ActionParam(name="value", kind="str"),
            ActionParam(name="says", kind="str", optional=True),
        ),
        invoke=_write_effector,
    ),
)


def _mark_here(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    if ctx.mark_ops is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.mark_ops.here()


def _mark_target(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    if ctx.mark_ops is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.mark_ops.target()


def _mark_target_referent(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    """`mark.target_referent(descriptor, clock)` -- "mark it"/"mark
    that" (`[[BL-B102]]`), kept a distinct resolution from `mark.
    target()`'s attack-run-target rule (U26) rather than collapsed into
    it; see `MarkActionOps.target_referent`'s own docstring for how the
    Lua handler reaches this at all despite its pattern's literal words
    never matching "mark it"."""
    descriptor = args["descriptor"]
    clock = args["clock"]
    assert descriptor is None or isinstance(descriptor, str)
    assert clock is None or isinstance(clock, int)
    if ctx.mark_ops is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.mark_ops.target_referent(descriptor, clock)


def _mark_exists(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`mark.exists(index) -> {"ok": true, "found": bool}` -- D9's plain
    query, always `ok=true` regardless of whether `index` names a real
    mark, so the Lua handler can speak the dynamic "unable, no mark N"
    itself (`unable(reason)` only ever renders fixed, reason-keyed
    wording -- it cannot carry a number)."""
    if ctx.mark_ops is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.mark_ops.exists(_int_arg(args, "index"))


def _mark_from_mark(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    if ctx.mark_ops is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.mark_ops.from_mark(
        _int_arg(args, "origin_index"),
        _int_arg(args, "bearing_deg"),
        _int_arg(args, "distance_m"),
    )


def _mark_from_waypoint(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    """`mark.from_waypoint(origin_index, bearing_deg, distance_m)` --
    an offset from a waypoint (`[[BL-B143]]`), like `_mark_from_mark`
    but originating at a mission waypoint."""
    if ctx.mark_ops is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.mark_ops.from_waypoint(
        _int_arg(args, "origin_index"),
        _int_arg(args, "bearing_deg"),
        _int_arg(args, "distance_m"),
    )


def _mark_snail(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    letter1 = args["letter1"]
    letter2 = args["letter2"]
    digits = args["digits"]
    assert isinstance(letter1, str)
    assert isinstance(letter2, str)
    assert isinstance(digits, str)
    if ctx.mark_ops is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.mark_ops.snail(letter1, letter2, digits)


def _mark_fly_to(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`mark.fly_to(index) -> {"ok": ...}` (`[[BL-20]]` Stage 6)."""
    if ctx.mark_ops is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.mark_ops.fly_to(_int_arg(args, "index"))


def _mark_add(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`mark.add(coord, label)` -- the Lua side (`engine._COORD_PRELUDE`)
    unwraps the coordinate into whole-metre `x`/`z` before this runs."""
    label = args["label"]
    assert label is None or isinstance(label, str)
    if label is not None and len(label) > MAX_SAY_LEN:
        label = label[:MAX_SAY_LEN]
    if ctx.mark_ops is None or ctx.mark_ops.add is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.mark_ops.add(_int_arg(args, "x"), _int_arg(args, "z"), label)


def _mark_get(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`mark.get(index)` -- `{"found": False}` for no such mark (the Lua
    side turns that into `nil`), else the mark's `x`/`z`, `altitude`
    (DCS ground height, absent until DCS has answered), `label`,
    `anchor`."""
    if ctx.mark_ops is None or ctx.mark_ops.get is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.mark_ops.get(_int_arg(args, "index"))


def _mark_count(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`mark.count()` -- how many marks exist this mission."""
    if ctx.mark_ops is None or ctx.mark_ops.count is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.mark_ops.count()


#: `mark.*` (`plans/set-mark/plan.md` Stage 2) -- the pilot-pinned,
#: numbered crew reference point ("mark N" / "unable, <why>"). Every
#: action delegates to `ActionContext.mark_ops`'s closures (built in
#: `body.py` over the live `MissionMemory`); `origin_index`/`bearing_deg`'s
#: own bounds here are generous for the grammar that feeds them (D5's
#: "never domain-tight" posture, this module's own `FLIGHT_ACTIONS`
#: comment). `distance_m`'s bound of 1,000,000 m below is a second
#: literal, not an import of the audio-adapter grammar's own
#: `MARK_MAX_DISTANCE_M` (U27, `rule_patterns.py`) -- audio-adapter and
#: body-layer are separate subprojects with no sanctioned in-process
#: import between them (root `CLAUDE.md` "Subprojects" names only the
#: body-layer<->world-model and `dcs_coords` exceptions), so this is a
#: deliberately kept-in-sync duplicate of U27's own number, filed
#: `[[BL-B156]]`. The off-map bounds check inside `mark.from_mark`'s own
#: closure, and `mark_geometry.offset_from_mark`'s own `math.isfinite`
#: guards, are the actual backstop (R5) regardless of this ceiling.
MARK_ACTIONS: tuple[Action, ...] = (
    Action(name="here", params=(), invoke=_mark_here),
    Action(
        name="add",
        params=(
            ActionParam(name="x", lo=-_COORD_LIMIT_M, hi=_COORD_LIMIT_M),
            ActionParam(name="z", lo=-_COORD_LIMIT_M, hi=_COORD_LIMIT_M),
            ActionParam(name="label", kind="str", optional=True),
        ),
        invoke=_mark_add,
    ),
    Action(
        name="get",
        params=(ActionParam(name="index", lo=1, hi=9999),),
        invoke=_mark_get,
    ),
    Action(name="count", params=(), invoke=_mark_count),
    Action(name="target", params=(), invoke=_mark_target),
    Action(
        name="target_referent",
        params=(
            ActionParam(name="descriptor", kind="str", optional=True),
            ActionParam(name="clock", lo=1, hi=12, optional=True),
        ),
        invoke=_mark_target_referent,
    ),
    Action(
        name="exists",
        params=(ActionParam(name="index", lo=1, hi=9999),),
        invoke=_mark_exists,
    ),
    Action(
        name="from_mark",
        params=(
            ActionParam(name="origin_index", lo=1, hi=9999),
            ActionParam(name="bearing_deg", lo=0, hi=359),
            ActionParam(name="distance_m", lo=0, hi=1_000_000),
        ),
        invoke=_mark_from_mark,
    ),
    Action(
        name="from_waypoint",
        params=(
            ActionParam(name="origin_index", lo=0, hi=9999),
            ActionParam(name="bearing_deg", lo=0, hi=359),
            ActionParam(name="distance_m", lo=0, hi=1_000_000),
        ),
        invoke=_mark_from_waypoint,
    ),
    Action(
        name="snail",
        params=(
            ActionParam(name="letter1", kind="str"),
            ActionParam(name="letter2", kind="str"),
            ActionParam(name="digits", kind="str"),
        ),
        invoke=_mark_snail,
    ),
    Action(
        name="fly_to",
        params=(ActionParam(name="index", lo=1, hi=9999),),
        invoke=_mark_fly_to,
    ),
)


def _waypoint_get(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`waypoint.get(index)` -- see `WaypointActionOps` for the raw
    dict contract (the Lua side, `engine._COORD_PRELUDE`, rewraps it)."""
    if ctx.waypoint_ops is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.waypoint_ops.get(_int_arg(args, "index"))


def _waypoint_count(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`waypoint.count()` -- how many waypoints the mission has."""
    if ctx.waypoint_ops is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.waypoint_ops.count()


def _waypoint_fly_to(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`waypoint.fly_to(index)` -- like `mark.fly_to`."""
    if ctx.waypoint_ops is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.waypoint_ops.fly_to(_int_arg(args, "index"))


#: `waypoint.*` (`plans/waypoints/plan.md` Stage 3) -- read-only access
#: to the mission's waypoints (waypoint 0 is the mission start, hence
#: `lo=0` where mark bounds are `lo=1`). No write action exists: only
#: the mission interpreter sets waypoints.
WAYPOINT_ACTIONS: tuple[Action, ...] = (
    Action(
        name="get",
        params=(ActionParam(name="index", lo=0, hi=9999),),
        invoke=_waypoint_get,
    ),
    Action(name="count", params=(), invoke=_waypoint_count),
    Action(
        name="fly_to",
        params=(ActionParam(name="index", lo=0, hi=9999),),
        invoke=_waypoint_fly_to,
    ),
)


def _point_args(args: dict[str, object]) -> tuple[GeoPosition, float]:
    point = GeoPosition(
        x=float(_int_arg(args, "x")),
        z=float(_int_arg(args, "z")),
        alt_m=float(_int_arg(args, "alt_m")),
    )
    return point, float(_int_arg(args, "radius_m"))


def _point_scan(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`point.scan(x, z, alt_m, radius_m)` -- naked eye and binoculars on
    a ground point (`CrewConsole.scan_point`): eyes stare at the point,
    binoculars sweep the box `point` +- `radius_m` across and along the
    line of sight. A standing scan, ended by cancel or a newer scan."""
    now = ctx.now_sim() if ctx.now_sim is not None else None
    if now is None:
        return {"ok": False, "reason": "NOT_READY"}
    point, radius_m = _point_args(args)
    return ctx.console.scan_point(point, radius_m, now)


def _point_sight(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`point.sight(x, z, alt_m, radius_m, label)` -- the 9K113 on the same
    ground box (`CrewConsole.look_at_point`): a bounded sight look, two
    sweeps then "<label>, clear.". OBSERV must already be on."""
    point, radius_m = _point_args(args)
    label = args["label"]
    assert label is None or isinstance(label, str)
    if label is not None and len(label) > MAX_SAY_LEN:
        label = label[:MAX_SAY_LEN]
    return ctx.console.look_at_point(point, radius_m, label=label or "point")


_POINT_PARAMS: tuple[ActionParam, ...] = (
    # DCS x/z in metres -- generous for every theatre map (D5's "never
    # domain-tight" posture); alt_m is the point's altitude above sea
    # level, used as-is for every look angle.
    ActionParam(name="x", lo=-_COORD_LIMIT_M, hi=_COORD_LIMIT_M),
    ActionParam(name="z", lo=-_COORD_LIMIT_M, hi=_COORD_LIMIT_M),
    ActionParam(name="alt_m", lo=-500, hi=9_000),
    ActionParam(name="radius_m", lo=1, hi=50_000),
)

#: `point.*` -- scan a ground point (DCS x/z, altitude above sea level)
#: with a box of `radius_m` around it. `scan`: naked eye + binoculars
#: (standing task). `sight`: the 9K113 (bounded look). Coordinates must
#: come from the pilot or Petrovich's belief (a mark, a slot), never DCS
#: ground truth.
POINT_ACTIONS: tuple[Action, ...] = (
    Action(name="scan", params=_POINT_PARAMS, invoke=_point_scan),
    Action(
        name="sight",
        params=(*_POINT_PARAMS, ActionParam(name="label", kind="str", optional=True)),
        invoke=_point_sight,
    ),
)


def _coord_theatre(ctx: ActionContext) -> str | None:
    return ctx.theatre() if ctx.theatre is not None else None


def _coord_latlon(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    theatre = _coord_theatre(ctx)
    if theatre is None:
        return {"ok": False, "reason": "NOT_READY"}
    try:
        lat, lon = dcs_to_wgs84(theatre, _int_arg(args, "x"), _int_arg(args, "z"))
    except ValueError:
        return {"ok": False, "reason": "NOT_ON_MAP"}
    return {"ok": True, "lat": lat, "lon": lon}


def _coord_mgrs(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    theatre = _coord_theatre(ctx)
    if theatre is None:
        return {"ok": False, "reason": "NOT_READY"}
    try:
        lat, lon = dcs_to_wgs84(theatre, _int_arg(args, "x"), _int_arg(args, "z"))
        mgrs = wgs84_to_mgrs(lat, lon)
    except ValueError:
        return {"ok": False, "reason": "NOT_ON_MAP"}
    return {"ok": True, "mgrs": mgrs}


def _coord_snail(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    theatre = _coord_theatre(ctx)
    if theatre is None:
        return {"ok": False, "reason": "NOT_READY"}
    try:
        ref = dcs_to_snail(
            theatre, _int_arg(args, "x"), _int_arg(args, "z"), _int_arg(args, "depth")
        )
    except ValueError:
        return {"ok": False, "reason": "NOT_ON_MAP"}
    return {"ok": True, "snail": ref}


#: Longest MGRS/snail reference a rule may pass -- a 1 m MGRS is 18
#: characters, a depth-10 snail 26; anything far longer is not one.
_COORD_REF_MAX_LEN = 64


def _dcs_result(theatre: str, lat: float, lon: float) -> dict[str, object]:
    try:
        x, z = wgs84_to_dcs(theatre, lat, lon)
    except ValueError:
        return {"ok": False, "reason": "NOT_ON_MAP"}
    if not (math.isfinite(x) and math.isfinite(z)):
        return {"ok": False, "reason": "NOT_ON_MAP"}
    return {"ok": True, "x": x, "z": z}


def _coord_from_latlon(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    theatre = _coord_theatre(ctx)
    if theatre is None:
        return {"ok": False, "reason": "NOT_READY"}
    lat, lon = args["lat"], args["lon"]
    assert isinstance(lat, float) and isinstance(lon, float)
    return _dcs_result(theatre, lat, lon)


def _coord_ref_arg(args: dict[str, object]) -> str | None:
    ref = args["ref"]
    assert isinstance(ref, str)
    return ref if len(ref) <= _COORD_REF_MAX_LEN else None


def _coord_from_mgrs(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    theatre = _coord_theatre(ctx)
    if theatre is None:
        return {"ok": False, "reason": "NOT_READY"}
    ref = _coord_ref_arg(args)
    if ref is None:
        return {"ok": False, "reason": "NOT_ON_MAP"}
    try:
        lat, lon = mgrs_to_wgs84(ref)
    except ValueError:
        return {"ok": False, "reason": "NOT_ON_MAP"}
    return _dcs_result(theatre, lat, lon)


def _coord_from_snail(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    theatre = _coord_theatre(ctx)
    if theatre is None:
        return {"ok": False, "reason": "NOT_READY"}
    ref = _coord_ref_arg(args)
    if ref is None:
        return {"ok": False, "reason": "NOT_ON_MAP"}
    try:
        x, z = snail_to_dcs(theatre, ref)
    except ValueError:
        return {"ok": False, "reason": "NOT_ON_MAP"}
    if not (math.isfinite(x) and math.isfinite(z)):
        return {"ok": False, "reason": "NOT_ON_MAP"}
    return {"ok": True, "x": x, "z": z}


_COORD_XZ: tuple[ActionParam, ...] = (
    ActionParam(name="x", lo=-_COORD_LIMIT_M, hi=_COORD_LIMIT_M),
    ActionParam(name="z", lo=-_COORD_LIMIT_M, hi=_COORD_LIMIT_M),
)

#: The conversions behind a Lua coordinate (`engine._COORD_PRELUDE`):
#: `from_*` build one from lat/lon, MGRS or a full snail reference (into
#: DCS `x`/`z`, the only form a coordinate holds); the rest are its
#: getters. All through `dcs_coords`. **Not** in `ACTION_NAMESPACES`: a
#: rule never calls these directly, only `coord.*` and a coordinate's
#: own getters.
COORD_CONVERSIONS: tuple[Action, ...] = (
    Action(
        name="from_latlon",
        params=(
            ActionParam(name="lat", kind="real", lo=-90.0, hi=90.0),
            ActionParam(name="lon", kind="real", lo=-180.0, hi=180.0),
        ),
        invoke=_coord_from_latlon,
    ),
    Action(
        name="from_mgrs",
        params=(ActionParam(name="ref", kind="str"),),
        invoke=_coord_from_mgrs,
    ),
    Action(
        name="from_snail",
        params=(ActionParam(name="ref", kind="str"),),
        invoke=_coord_from_snail,
    ),
    Action(name="latlon", params=_COORD_XZ, invoke=_coord_latlon),
    Action(name="mgrs", params=_COORD_XZ, invoke=_coord_mgrs),
    Action(
        name="snail",
        params=(*_COORD_XZ, ActionParam(name="depth", lo=1, hi=SNAIL_MAX_DEPTH)),
        invoke=_coord_snail,
    ),
)


def _param_flying(ctx: ActionContext) -> str:
    """`param.flying()` (U8): `"petrovich"` while he flies, mode 1 or
    mode 2, else `"player"`. A take still in progress (`"taking"`) reads
    `"player"`: the take's own `controls-to-petrovich` fires when it lands
    in mode 1."""
    fd_mode = ctx.console.flight_authority_state.fd_mode
    return "petrovich" if fd_mode in ("m1", "m2") else "player"


def _param_flight_mode(ctx: ActionContext) -> int | None:
    """`param.flight_mode()` (U8): `1`, `2`, or `nil` when Petrovich is
    not flying."""
    fd_mode = ctx.console.flight_authority_state.fd_mode
    if fd_mode == "m1":
        return 1
    if fd_mode == "m2":
        return 2
    return None


def _param_player_seat(ctx: ActionContext) -> str:
    """`param.player_seat()`: `"pilot"` or `"operator"`. Before the first
    seat reading it is `"pilot"` -- every mission starts with the player
    in the pilot seat (U9)."""
    if ctx.console.parked_flight_state.player_seat == "operator":
        return "operator"
    return "pilot"


def _param_observ(ctx: ActionContext) -> str:
    """`param.observ()` (`[[BL-B169]]` D6): `"off"`, `"aligning"` (OBSERV
    commanded or on, gyros not yet aligned) or `"ready"` (on and aligned
    -- the 9K113 can serve a scan). From the switch under Petrovich's own
    hand and its lamps, never DCS truth he could not perceive."""
    console = ctx.console
    if console.sight_phase_is_sighting or console.observ_transition == "on":
        if console.sight_phase_is_sighting and console.sight_aligned:
            return "ready"
        return "aligning"
    return "off"


#: `param.<name>()` -- read-only state a rule branches on
#: (`plans/lua-trigger-rules/plan.md`; the start of `[[BL-B94]]`'s
#: catalogue). Petrovich's belief only, never DCS truth he could not
#: have perceived.
PARAMS: dict[str, Callable[[ActionContext], str | int | None]] = {
    "flying": _param_flying,
    "flight_mode": _param_flight_mode,
    "player_seat": _param_player_seat,
    "observ": _param_observ,
}

#: namespace name -> the actions it exposes. `engine.py` builds one Lua
#: table per entry and makes it a global visible to every rule file.
ACTION_NAMESPACES: dict[str, tuple[Action, ...]] = {
    "flight": FLIGHT_ACTIONS,
    "effector": EFFECTOR_ACTIONS,
    "mark": MARK_ACTIONS,
    "waypoint": WAYPOINT_ACTIONS,
    "point": POINT_ACTIONS,
}
