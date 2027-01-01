"""The allowlisted action registry -- what a rule handler may actually
*do*, as opposed to what it may *say* (`engine.py`'s `say`/`unable`/
`digits`). One namespace table per action family (`flight`, `effector`,
`mark`, `waypoint`, ...), each action an explicit name with a bounded,
typed parameter list -- the same shape `belief.tool_api.BrainTool`/
`ParamSpec` use for the brain's own tool surface (name, typed `ParamSpec`,
an invoke over a body-bound context, and validation in Python of every
value Lua passes in), not reused directly (`TOOL_SET`/`BRAIN_TOOLS` are
read-only brain-facing queries returning `{facts, summary,
phrasing_hints}`; actions have small, effecting results and no brain
caller at all).

**Every value Lua passes in is validated here, in Python, before the
underlying method ever sees it** -- type and bounds, mirroring
`brain_reply.validate_tool_call`'s posture for the same reason: a rule
file is trusted enough to run (`[[BL-17]]`'s own sandbox is what bounds
what it can reach), but never trusted enough to hand a value straight to
a method that assumes its caller already checked it.

An action's own body is the `CrewConsole` method a handler would call
(`CrewConsole.increment_ai_heading`, say) rather than a duplicate -- so a
future brain- or confirm-band-driven path, if one is ever added here,
calls the exact same code a rule does."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import local
from typing import TYPE_CHECKING, Final, Literal, cast

from belief.ai_pilot_wheel import AI_PILOT_ALTITUDE_RADAR_CAP_AGL_M
from belief.aircraft_config import EQUIPMENT_9K113
from belief.boresight import hud_scan_box
from belief.flight_control import HOVER_DIRECTIONS, HoverDirection
from belief.speech import WINGMAN_NO_CONTACT_READBACK
from belief.tools import BETWEEN_CORRIDOR_HALF_WIDTH_M
from dcs_coords import dcs_to_wgs84, wgs84_to_dcs
from dcs_coords.mgrs import mgrs_to_wgs84, wgs84_to_mgrs
from dcs_coords.snail import MAX_DEPTH as SNAIL_MAX_DEPTH
from dcs_coords.snail import dcs_to_snail, snail_to_dcs
from mission_memory.mark_geometry import translate_grid
from perception.gaze import ScanAzimuth, ScanBox
from perception.geometry import GeoPosition
from perception.light_level import light_period
from perception.unit_sight import UnitSight
from rules.sandbox import RuleRuntimeError
from wingbrain.commands import (
    MAX_FLIGHT_NUMBER,
    MAX_FORMATION_OFFSET_M,
    MAX_UNIT_ID,
    SPOKEN_WEAPONS,
)
from wingbrain.radio_mark import MARK_INDEX_MAX, mark_grid_words

if TYPE_CHECKING:
    from belief.contacts import ContactStore
    from belief.crew_console import CrewConsole
    from perception.source import OwnshipState
    from wingbrain.contact_view import WingmanContactView

#: Cap on any free-text spoken line a rule produces via this module's own
#: action wrappers -- today, `effector.write`'s `says`. The same bound
#: `engine.py`'s `say()` enforces on every line spoken through *that*
#: path (`_SinkHolder.say`); declared here, and imported by `engine.py`,
#: rather than duplicated there, because `engine.py` already imports from
#: this module and the reverse import would cycle.
MAX_SAY_LEN: Final[int] = 500

#: One row of a Lua-built effector table as it crosses into `body.py`:
#: `(effector, value, says)` for a
#: switch row, a bare number of seconds for a wait row. Plain values, so
#: `rules/` never imports `belief.effector_sequences`' row types.
TableRowSpec = tuple[str, str, str] | float

#: Input limits for a Lua-built table -- a rule-file error past them, not
#: behaviour tuning. The `.md` format bounds both only below (>= 0); the
#: upper bounds are a first cut so one table cannot hold the serial queue
#: for minutes: the longest shipped wait is 0.5 s and the largest
#: shipped step delay is the 1.0 s default.
TABLE_WAIT_MAX_S: Final[float] = 60.0
TABLE_STEP_DELAY_MAX_S: Final[float] = 10.0

#: DCS `x`/`z` bound, metres -- generous for every theatre map (the same
#: +-2,000,000 `point.*` already accepts). The real off-map check is the
#: loaded region's own extent, inside the `mark.add` closure.
_COORD_LIMIT_M: Final[int] = 2_000_000


@dataclass(frozen=True)
class MarkActionOps:
    """The closures `MARK_ACTIONS` call, built once in `body.py` over the live `MissionMemory`/
    `ConsolePerceptionRunner` (same "closure built in `body.py`, held on
    `ActionContext`" shape `request_effector_write` already uses, for the
    same import-direction reason -- see `ActionContext.mark_ops`'s own
    field docstring).

    Each closure's own `dict[str, object]` return already has the
    `{"ok": ..., ...}` shape `rules.engine`'s action wrapper expects --
    built that way by the `body.py` closure itself, not reshaped here."""

    here: Callable[[], dict[str, object]]
    target: Callable[[], dict[str, object]]
    #: "Mark it"/"mark that" (the referent form, injected onto this same token by
    #: `audio-adapter`'s `command_matcher._parse_mark_slots` independently
    #: of whether the Lua pattern's own literal words matched -- see
    #: `config/rules/marks.lua`'s own `mark_target` handler, which
    #: branches on `s.referent`). `descriptor`/`clock` mirror `_resolve_
    #: referent_target`'s own optional qualifiers.
    target_referent: Callable[[str | None, int | None], dict[str, object]]
    exists: Callable[[int], dict[str, object]]
    snail: Callable[[str, str, str], dict[str, object]]
    #: "Set mark bearing B, D" from ownship (`[[BL-B167]]`). Optional like
    #: `add`/`get`/`count`; a missing closure answers `"NOT_READY"`.
    from_here: Callable[[int, int], dict[str, object]] | None = None
    #: Lua mark access: `mark.add(coord, label)` / `mark.get(index)` /
    #: `mark.count()`. Optional so a bare construction site works; a
    #: missing closure answers
    #: `"NOT_READY"`. `add` takes whole-metre DCS `(x, z)` and an optional
    #: label; `get` answers `{"ok": True, "found": False}` for no such mark.
    add: Callable[[int, int, str | None], dict[str, object]] | None = None
    get: Callable[[int], dict[str, object]] | None = None
    count: Callable[[], dict[str, object]] | None = None
    #: Offset provenance keeps the translated coordinate at full precision.
    add_offset: Callable[[float, float, str | None], dict[str, object]] | None = None


@dataclass(frozen=True)
class WaypointActionOps:
    """The closures `WAYPOINT_ACTIONS` call, built in `body.py` over the live mission waypoints (same
    "closure built in `body.py`, held on `ActionContext`" shape as
    `MarkActionOps`).

    Raw `get` dict contract: `{"ok": True, "found": False}` for no such
    waypoint, else `{"ok": True, "found": True, "index", "x", "z",
    "altitude" (DCS ground height or None), "label",
    "planned_altitude_m", "planned_altitude_ref", "speed_mps", "tot",
    "notes", "action"}`."""

    get: Callable[[int], dict[str, object]]
    count: Callable[[], dict[str, object]]


@dataclass
class WingmanScope(local):
    """Who a running rule speaks for and addresses (`[[WB-4]]`). Set by the
    caller around one rule or trigger dispatch on the poll thread, read by
    `wingman.*` and `param.wingman()`."""

    #: The wingman a `wingman`-role trigger runs for; `None` elsewhere.
    number: int | None = None
    #: Lost-wingman handlers speak as Petrovich and have no direct wingman authority.
    lost: bool = False
    #: Flight numbers the dispatch's `wingman.*` calls reached, in order --
    #: who answers a radio command.
    addressed: list[int] = field(default_factory=list)

    recipients: frozenset[int] | None = None
    #: None for calls that do not carry the explicit address to the element lead.
    four_heard_element_order: bool | None = None
    contact_matcher: Callable[[ContactStore, str, float], bool] | None = None

    def begin(
        self,
        number: int | None = None,
        *,
        lost: bool = False,
        recipients: frozenset[int] | None = None,
        four_heard_element_order: bool | None = None,
    ) -> None:
        self.number = number
        self.lost = lost
        self.recipients = recipients
        self.four_heard_element_order = four_heard_element_order
        self.addressed = []
        self.contact_matcher = None

    def end(self) -> list[int]:
        addressed = self.addressed
        self.begin()
        return addressed


@dataclass(frozen=True)
class RadioRuleActions:
    request_formation: Callable[[str, str | None], str | None] | None = None
    addressee: int | Literal["flight"] | None = None
    recipients: frozenset[int] = frozenset()
    formation_readback: Callable[[int], None] | None = None
    after_readback: Callable[[Callable[[int, str | None], None]], bool] | None = None
    channel_frequency: Callable[[str, int], int | None] | None = None
    set_frequency: Callable[[int], bool] | None = None


_radio_actions: ContextVar[RadioRuleActions | None] = ContextVar(
    "radio_rule_actions", default=None
)


@contextmanager
def radio_action_scope(actions: RadioRuleActions | None) -> Iterator[None]:
    """Bind the radio capabilities of this handler, including an empty scope."""
    token = _radio_actions.set(actions)
    try:
        yield
    finally:
        _radio_actions.reset(token)


@dataclass
class ActionContext:
    """Binds the action registry to one live `CrewConsole` -- the main
    collaborator every action needs. Built once in `body.py` and
    held for the process lifetime: a mission restart resets `CrewConsole`'s
    own fields in place (`reset_for_new_mission`) without replacing the
    object, so an action wrapper closed over this context at rule-load
    time stays valid across a restart without the rules needing to
    reload.

    `request_effector_write` is a closure built in `body.py` the same way `speech_log_sink`/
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
    read_effector: Callable[[str], str | None] | None = None
    read_indicator: Callable[[str], bool | float | None] | None = None
    #: The real mission-memory write (and the belief-package reads
    #: `mark.target` needs) must stay on the
    #: `belief`/`mission_memory` side of the import-direction wall, not
    #: inside `rules/` -- same reasoning as
    #: `request_effector_write` above. Built once in `body.py`, the same
    #: place that closure is built. `None` for a bare `ActionContext`
    #: built with no live `MissionMemory`/runner to close over (e.g.
    #: `--print-rules`'s own standalone load) -- every `mark.*` action
    #: degrades to `"NOT_READY"` rather than crashing in that case.
    mark_ops: MarkActionOps | None = None
    radio_mark_address: Callable[[str], dict[str, object]] | None = None
    radio_transmit_mark: Callable[[str, int, str, str], str | None] | None = None
    radio_only_commands: bool = False
    radio_send_command: (
        Callable[[str, str, dict[str, int | str], int | str, int | None], bool] | None
    ) = None
    #: The mission-waypoint closures behind `waypoint.*`, built in `body.py` the same way
    #: `mark_ops` is. `None` for a bare `ActionContext` -- every
    #: `waypoint.*` action then answers `"NOT_READY"`.
    waypoint_ops: WaypointActionOps | None = None
    #: Fly toward a resolved DCS point using the current ownship sample.
    fly_to_location: Callable[[float, float, str], dict[str, object]] | None = None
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
    #: `t.row(effector, value)`'s check against the live aircraft registry, built in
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
    #: `param.mission_phase()` / `param.waypoint_reached()`, read live from
    #: `body.py`'s runner. `None` (a bare context) reads `nil`.
    mission_phase: Callable[[], str | None] | None = None
    waypoint_reached: Callable[[], int | None] | None = None
    #: `param.light()`: this poll's sun elevation in degrees, `None` without a mission-clock
    #: reading. `None` here (a bare context) reads `nil`.
    sun_elevation_deg: Callable[[], float | None] | None = None
    look: Callable[[], dict[str, str | float] | None] | None = None
    player_unit_sight: Callable[[], UnitSight] = UnitSight
    wingman_unit_sight: Callable[[int], UnitSight] = lambda _: UnitSight()

    #: `param.ownship_attitude()` / `param.ownship_velocity()`: `(previous, latest)`
    #: ownship poll snapshots, read together. `None` (a bare context) reads `nil`.
    ownship_pair: (
        Callable[[], tuple[OwnshipState | None, OwnshipState | None]] | None
    ) = None
    #: `wingman.*`'s hand-off (WB-3): `WingbrainManager.submit`, which
    #: checks the command and queues it for the poll thread. `None` (a bare
    #: context) answers `"NOT_READY"`.
    wingman_command: Callable[[dict[str, object]], dict[str, object]] | None = None
    wingman_radio_command: (
        Callable[[dict[str, object], frozenset[int], bool | None], dict[str, object]]
        | None
    ) = None
    #: `[[WB-4]]`: the wingman a dispatch runs for and the wingmen it reached.
    #: Rule view includes earlier queued selections in the current crew poll.
    wingman_view: Callable[[], tuple[dict[str, object], ...]] = tuple
    wingman_belief: Callable[[int], ContactStore | None] = lambda _: None
    wingman_has_target: Callable[[int, str, float | None], bool] = (
        lambda _n, _cid, _now: False
    )
    wingman_scope: WingmanScope = field(default_factory=WingmanScope)
    wingman_formation: (
        Callable[[str, dict[str, object], frozenset[int] | None], dict[str, object]]
        | None
    ) = None
    wingman_recovery_state: Callable[[int | None], dict[str, object]] | None = None
    wingman_recovery_action: (
        Callable[[int | None, str, int | None], dict[str, object]] | None
    ) = None
    wingman_recall_follower: Callable[[int, int], bool] | None = None
    wingman_flight: Callable[[int], dict[str, int | float] | None] = lambda _: None
    wingman_contacts: Callable[[int], WingmanContactView | None] = lambda _: None
    flight_unit_ids: Callable[[], tuple[int | None, tuple[tuple[int, int], ...]]] = (
        lambda: (None, ())
    )

    def unit_sight(self, *, wingman_role: bool) -> UnitSight:
        scope = self.wingman_scope
        if scope.lost:
            return UnitSight()
        if scope.number is not None:
            return self.wingman_unit_sight(scope.number)
        return UnitSight() if wingman_role else self.player_unit_sight()


@dataclass(frozen=True)
class ActionParam:
    """One action parameter. `kind="int"` (default) is a bounded integer,
    checked against `lo`/`hi`. `kind="str"` is a plain string -- type-checked
    here, generically; whether a given string value is itself *legal*
    (e.g. a known effector name) is the owning action's own job inside
    `invoke`, which already returns a `reason` string of its own
    choosing -- this keeps the generic wrapper below from needing to
    know what any one action's strings mean, rather than growing a
    second, dynamic vocabulary-lookup mechanism here.

    `optional=True` marks a trailing parameter Lua may omit from
    the call entirely, or pass as an explicit `nil` -- `invoke` then
    receives `None` for it rather than the call being rejected for wrong
    arity. Only ever the *last* parameter(s) in an `Action.params` tuple;
    `Action.__post_init__` enforces that ordering."""

    name: str
    #: `"real"` (`coord.latlon`) -- a finite number checked
    #: against `lo`/`hi` and passed on as a `float`, not rounded.
    kind: Literal["int", "str", "real", "bool", "function"] = "int"
    lo: float = 0
    hi: float = 0
    optional: bool = False


_FINITE_POSITION_XZ = (
    ActionParam(name="x", kind="real", lo=-math.inf, hi=math.inf),
    ActionParam(name="z", kind="real", lo=-math.inf, hi=math.inf),
)


@dataclass(frozen=True)
class Action:
    """One callable action, named for its Lua call site (`flight.
    increment_heading`, the namespace plus this `name`). `invoke` receives
    already-validated arguments (every `params` entry checked against its
    own type/bounds first; an omitted optional trailing parameter arrives
    as `None`) and returns an `{"ok": bool, "reason": str | None,
    ...}`-shaped dict. On `ok = false`, `engine.py` raises
    `RuleUnable(reason)` and the handler never sees the dict (user's
    rule); on success it is converted to a genuine Lua table before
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
    """One combinator replacing an if-branch that would otherwise be
    repeated in every flight action it wraps below.
    `CrewConsole.flight_mode()` is the one place that decides which mode
    is live (that method's own docstring); `overlay` is the mode-2 body,
    `axes` the mode-1 one. `flight_mode() is None` (nobody flying) routes
    to `overlay` too -- defensive, not reachable in practice: the category
    gate (`rules.gates`) already refused before any `_by_mode`-wrapped
    action's `invoke` is ever called.

    **Why not separate mode-1 rules, or a branch inside each `CrewConsole`
    method**: a second rule per command would duplicate the wording (the
    rule engine's collision check would then disable both copies), and a
    branch inside each method would scatter the mode decision across many
    places instead of this one."""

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
    """The shared axes body for every `hvrt_*` action -- ED's HVRT is a
    mode-2 mechanism, always `NOT_READY` here; the rule calls the
    `hover_*` actions in mode 1 instead (BL-B144). Shared by all five
    (`hvrt_translate_*` x4, `hvrt_hold`, `hvrt_step_*` x2 -- the same
    "one zero-argument action per bare word, sharing one body" shape the
    overlay versions already use) since the response never varies."""
    return {"ok": False, "reason": "NOT_READY"}


def _str_choice(args: dict[str, object], name: str, choices: tuple[str, ...]) -> str:
    """A `kind="str"` parameter from a closed set. Any other value is a bug
    in the rule, an error like a wrong argument type ("Action file
    error."), never an `unable`."""
    value = args[name]
    if value not in choices:
        raise ValueError(f"{name} must be one of {choices}, got {value!r}")
    assert isinstance(value, str)
    return value


def _axes_hover_move(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    direction = _str_choice(args, "direction", HOVER_DIRECTIONS)
    return ctx.console.axes_hover_move(
        cast(HoverDirection, direction), _int_arg(args, "kmh")
    )


def _axes_hover_vertical(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    direction = _str_choice(args, "direction", ("up", "down"))
    stop_m = args["stop_m"]
    assert stop_m is None or isinstance(stop_m, int)
    return ctx.console.axes_hover_vertical(
        cast(Literal["up", "down"], direction), _int_arg(args, "mps"), stop_m
    )


def _axes_hover_hold(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    return ctx.console.axes_hover_hold()


def _overlay_ai_overlay(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    """Mode 2 body of a mode-1-only action: ED's AI wheel has its own hover
    words (`hvrt_*`), which the rule calls there instead."""
    return {"ok": False, "reason": "AI_OVERLAY"}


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
    """The "align"/"align for launch" commands are mode-2-only,
    **permanently** (the 9K113 is gated behind the CPG view, which is gated behind mode 2;
    mode 1 could only ever reach this if ED itself allowed the CPG view
    without AI flight control). `AI_OVERLAY`
    is the existing closed reason `turn_continuous` already uses for
    "this concept does not exist outside the AI overlay" -- same
    wording, same meaning, here extended to the two align commands."""
    return {"ok": False, "reason": "AI_OVERLAY"}


def _axes_break_turn(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """The mode-1 axes body for `flight.cbtm_break`. `rate_deg_s` is the
    rule's own `BREAK_TURN_RATE_DEG_S` (`config/rules/flight.lua`), passed
    through as a plain float -- the rate belongs to the command that set
    it, never a Python constant."""
    sign = cast(Literal[-1, 1], _int_arg(args, "sign"))
    rate = _int_arg(args, "rate_deg_s")
    return ctx.console.axes_break_turn(sign, float(rate))


def _axes_break_away(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """The mode-1 axes body for `flight.cbtm_break_away`, same reasoning
    as `_axes_break_turn` above."""
    rate = _int_arg(args, "rate_deg_s")
    return ctx.console.axes_break_away(float(rate))


def _turn_continuous(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`flight.turn_continuous` -- "turn left/right" with no degrees
    heard. **Not** `_by_mode`-wrapped: mode
    2 has no overlay body to dispatch to at all (there is no "continuous
    turn" concept on the AI-pilot wheel), so this checks `flight_mode()`
    itself rather than taking an `overlay=` callable that would have
    nothing to call. In overlay mode it answers "Unable, AI overlay."
    rather than falling through as an unmatched command."""
    sign = _int_arg(args, "sign")
    if ctx.console.flight_mode() == "axes":
        return ctx.console.axes_turn_continuous(cast(Literal[-1, 0, 1], sign))
    return {"ok": False, "reason": "AI_OVERLAY"}


def _take_controls(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`flight.take_controls(says)`."""
    says = args["says"]
    assert isinstance(says, str)
    return ctx.console.take_controls(says)


def _release_controls(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`flight.release_controls()`."""
    return ctx.console.release_controls()


def _flight_fly_to(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    if ctx.fly_to_location is None:
        return {"ok": False, "reason": "NOT_READY"}
    x, z = args["x"], args["z"]
    assert isinstance(x, float) and isinstance(z, float)
    label = args["label"]
    assert label is None or isinstance(label, str)
    return ctx.fly_to_location(x, z, (label or "point")[: MAX_SAY_LEN - len("Over .")])


#: One action per flight command. Every numeric bound is generous for the
#: grammar that feeds it (never domain-tight): the action's own job is to
#: validate type and bounds, not to re-enforce a range the pattern grammar
#: already restricts -- generous here is what keeps this action usable if
#: a later rule ever composes a wider pattern onto the same action.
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
#: **Mode dispatch**: heading-only `fly_to` uses the standing goal's driver.
#: The paired mode-specific actions below are `_by_mode`-wrapped --
#: `overlay=` is the mode-2 body, `axes=` the mode-1 one (`_by_mode`'s own
#: docstring on why one combinator replaces a repeated branch).
#: `turn_continuous`/`take_controls`/`release_controls` have no mode-2
#: counterpart to wrap -- see each one's own docstring for why.
#:
#: The four `cbtm_*` actions are also `_by_mode`-wrapped. `cbtm_align`/
#: `cbtm_align_for_launch`'s `axes=` bodies are a permanent refusal
#: (`AI_OVERLAY`) -- see `_axes_cbtm_align_unready`'s own docstring.
#: `cbtm_break`/`cbtm_break_away`'s `axes=` bodies are `_axes_break_turn`/
#: `_axes_break_away`, the mode-1 break mechanism.
FLIGHT_ACTIONS: tuple[Action, ...] = (
    Action(
        name="fly_to",
        params=(
            *_FINITE_POSITION_XZ,
            ActionParam(name="label", kind="str", optional=True),
        ),
        invoke=_flight_fly_to,
    ),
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
            # The rule's own `BREAK_TURN_RATE_DEG_S` (`config/rules/flight.lua`),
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
    # BL-B144: mode-1 hover commands. The rule branches on
    # `param.flight_mode()` and calls the `hvrt_*` actions in mode 2.
    Action(
        name="hover_move",
        params=(
            ActionParam(name="direction", kind="str"),
            ActionParam(name="kmh", lo=1, hi=25),
        ),
        invoke=_by_mode(overlay=_overlay_ai_overlay, axes=_axes_hover_move),
    ),
    Action(
        name="hover_vertical",
        params=(
            ActionParam(name="direction", kind="str"),
            ActionParam(name="mps", lo=1, hi=5),
            ActionParam(name="stop_m", lo=0, hi=1000, optional=True),
        ),
        invoke=_by_mode(overlay=_overlay_ai_overlay, axes=_axes_hover_vertical),
    ),
    Action(
        name="hover_hold",
        params=(),
        invoke=_by_mode(overlay=_overlay_ai_overlay, axes=_axes_hover_hold),
    ),
    Action(
        name="take_controls",
        params=(ActionParam(name="says", kind="str"),),
        invoke=_take_controls,
    ),
    Action(name="release_controls", params=(), invoke=_release_controls),
)


def _write_effector(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`effector.write(name, value, says)` -- never touches
    `belief.effector_engine`/`belief.effector_registry` directly (that
    would be a `belief` <-> `rules` import cycle, avoided the same way
    `increment_ai_heading` avoids it): the
    real validation against the loaded aircraft's curated registry, and
    the actual `effector_engine.request_write` call, both live inside
    `ctx.request_effector_write`'s own closure, built in `body.py` where
    the live registry and the runner-owned `EffectorRunState` already
    are. An unknown effector name, an illegal value name for that
    effector, or (defensively) a context built with no registry/runner
    to close over all answer the same closed reason, `"UNKNOWN_EFFECTOR"`
    -- the request never reaches the engine in any of those cases.

    `says` is capped at `MAX_SAY_LEN` here, the same silent-truncation
    behaviour `say()` applies --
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


#: `effector.write(name, value, says)` -- a single rule-originated
#: effector write. `says` is optional/free-text, not a vocabulary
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
    that", kept a distinct resolution from `mark.target()`'s
    attack-run-target rule rather than collapsed into it; see `MarkActionOps.target_referent`'s own docstring for how the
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
    """`mark.exists(index) -> {"ok": true, "found": bool}` -- a plain
    query, always `ok=true` regardless of whether `index` names a real
    mark, so the Lua handler can speak the dynamic "unable, no mark N"
    itself (`unable(reason)` only ever renders fixed, reason-keyed
    wording -- it cannot carry a number)."""
    if ctx.mark_ops is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.mark_ops.exists(_int_arg(args, "index"))


def _mark_from_here(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`mark.from_here(bearing_deg, distance_m)` -- an offset from ownship."""
    if ctx.mark_ops is None or ctx.mark_ops.from_here is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.mark_ops.from_here(
        _int_arg(args, "bearing_deg"), _int_arg(args, "distance_m")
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


def _mark_add_offset(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    if ctx.mark_ops is None or ctx.mark_ops.add_offset is None:
        return {"ok": False, "reason": "NOT_READY"}
    x, z = args["x"], args["z"]
    assert isinstance(x, float) and isinstance(z, float)
    label = args["label"]
    assert label is None or isinstance(label, str)
    return ctx.mark_ops.add_offset(x, z, label[:MAX_SAY_LEN] if label else label)


#: `mark.*` -- the pilot-pinned,
#: numbered crew reference point ("mark N" / "unable, <why>"). Every
#: action delegates to `ActionContext.mark_ops`'s closures (built in
#: `body.py` over the live `MissionMemory`); `origin_index`/`bearing_deg`'s
#: own bounds here are generous for the grammar that feeds them (the
#: "never domain-tight" posture, this module's own `FLIGHT_ACTIONS`
#: comment). `distance_m`'s bound of 1,000,000 m below is a second
#: literal, not an import of the audio-adapter grammar's own
#: `MARK_MAX_DISTANCE_M` (`rule_patterns.py`) -- audio-adapter and
#: body-layer are separate subprojects with no sanctioned in-process
#: import between them (root `CLAUDE.md` "Subprojects" names only the
#: body-layer<->world-model and `dcs_coords` exceptions), so this is a
#: deliberately kept-in-sync duplicate of that number.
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
        name="add_offset",
        params=(
            *_FINITE_POSITION_XZ,
            ActionParam(name="label", kind="str", optional=True),
        ),
        invoke=_mark_add_offset,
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
        name="from_here",
        params=(
            ActionParam(name="bearing_deg", lo=0, hi=359),
            ActionParam(name="distance_m", lo=0, hi=1_000_000),
        ),
        invoke=_mark_from_here,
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


#: `waypoint.*` -- read-only access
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
)


def _point_args(args: dict[str, object]) -> tuple[GeoPosition, float]:
    point = GeoPosition(
        x=float(_int_arg(args, "x")),
        z=float(_int_arg(args, "z")),
        alt_m=float(_int_arg(args, "alt_m")),
    )
    return point, float(_int_arg(args, "radius_m"))


def _stop_talking(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    ctx.console._handle_stop_talking()
    return {"ok": True}


def _silence(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    now = ctx.now_sim() if ctx.now_sim is not None else None
    if now is None:
        return {"ok": False, "reason": "NOT_READY"}
    ctx.console._handle_silence(now)
    return {"ok": True}


def _submit_scan(
    ctx: ActionContext, goal: ScanAzimuth | ScanBox, callout: object
) -> dict[str, object]:
    speech = ctx.console.rule_speech_context
    now = speech[0] if speech else ctx.now_sim() if ctx.now_sim else None
    if now is None:
        return {"ok": False, "reason": "NOT_READY"}
    if isinstance(callout, str) and len(callout) > 60:
        return {"ok": False, "reason": None}
    return ctx.console.scan_angles(goal, cast(str | None, callout) or "", now)


def _scan_azimuth(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    left, right = cast(float, args["left_deg"]), cast(float, args["right_deg"])
    frame = args["frame"]
    if frame == "world" and 0 <= left < 360 and 0 <= right < 360:
        width = (right - left) % 360
    elif frame == "aircraft" and -180 <= left < right <= 180:
        width = right - left
    else:
        return {"ok": False, "reason": None}
    if not 0 < width <= 180:
        return {"ok": False, "reason": None}

    windows: list[tuple[float, float]] = []
    for prefix in ("sight", "alternate"):
        lo = cast(float | None, args[f"{prefix}_left_deg"])
        hi = cast(float | None, args[f"{prefix}_right_deg"])
        if lo is None and hi is None:
            continue
        if (
            frame != "aircraft"
            or lo is None
            or hi is None
            or not 0 < hi - lo <= 180
            or prefix == "alternate"
            and not windows
        ):
            return {"ok": False, "reason": None}
        windows.append(((lo + hi) / 2, (hi - lo) / 2))

    center = (left + width / 2) % 360 if frame == "world" else (left + right) / 2
    return _submit_scan(
        ctx,
        ScanAzimuth(
            center,
            width / 2,
            frame == "world",
            args["glass_search"] is not False,
            tuple(windows),
        ),
        args["callout"],
    )


def _scan_box(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    box = ScanBox(
        *(
            cast(float, args[name])
            for name in ("left_deg", "right_deg", "down_deg", "up_deg")
        )
    )
    if not (box.left_deg < box.right_deg and box.down_deg < box.up_deg):
        return {"ok": False, "reason": None}
    return _submit_scan(ctx, box, args["callout"])


def _scan_hud_bounds(
    _ctx: ActionContext, _args: dict[str, object]
) -> dict[str, object]:
    box = hud_scan_box()
    return {
        "ok": True,
        "left_deg": box.left_deg,
        "right_deg": box.right_deg,
        "down_deg": box.down_deg,
        "up_deg": box.up_deg,
    }


def _report_contacts(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    speech = ctx.console.rule_speech_context
    now = speech[0] if speech else ctx.now_sim() if ctx.now_sim else None
    if now is None:
        return {"ok": False, "reason": "NOT_READY"}
    return ctx.console.report_contacts(
        now,
        {key: value for key, value in args.items() if isinstance(value, (int, str))},
    )


def _command_action(
    name: str,
    command: Callable[
        [CrewConsole, float, dict[str, int | str], str | None], list[str]
    ],
    *params: ActionParam,
    token: str | None = None,
) -> Action:
    """Expose an existing command mechanism after its console dispatch gates.

    Runs only inside the speech rule whose id is `token` (default `name`):
    `handle_command` applies that token's gates before Lua runs."""
    token = name if token is None else token

    def invoke(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
        speech = ctx.console.rule_speech_context
        if speech is None or speech[2] != token:
            return {"ok": False, "reason": "NOT_READY"}
        now, correlation_id, _ = speech
        slots = {
            key: value for key, value in args.items() if isinstance(value, (int, str))
        }
        lines = command(ctx.console, now, slots, correlation_id)
        # Rule action results accept flat scalars only.
        return {
            "ok": True,
            "count": len(lines),
            **{str(i): line for i, line in enumerate(lines, start=1)},
        }

    return Action(name=name, params=params, invoke=invoke)


def _optional_text(name: str) -> ActionParam:
    return ActionParam(name=name, kind="str", optional=True)


def _optional_integer(name: str) -> ActionParam:
    # Preserve the input domain of the handlers. The individual handlers
    # already decide whether a clock, mark, distance or count is usable.
    return ActionParam(name=name, lo=-(2**63), hi=2**63 - 1, optional=True)


_TARGET_FILTER_PARAMS = (
    _optional_text("descriptor"),
    _optional_integer("clock"),
    _optional_text("sector"),
    _optional_text("relative"),
    _optional_text("band"),
    ActionParam(name="referent", lo=0, hi=1, optional=True),
    ActionParam(name="boresight", lo=0, hi=1, optional=True),
)


_TARGET_ACTIONS = (
    _command_action(
        "share_wingman_contact",
        lambda console, now, slots, correlation: console.share_wingman_contact(
            now, slots, correlation
        ),
        *_TARGET_FILTER_PARAMS[:-1],
        _optional_integer("range_km"),
        _optional_integer("mark"),
        _optional_text("mark_sector"),
        _optional_text("unheard"),
    ),
    _command_action(
        "watch_nearest",
        lambda console, now, slots, correlation: console._handle_watch_nearest(
            now, correlation_id=correlation
        ),
    ),
    _command_action(
        "watch_nearest_air_defence",
        lambda console, now, slots, correlation: console._handle_watch_nearest(
            now, air_defence_only=True, correlation_id=correlation
        ),
    ),
    _command_action(
        "follow",
        lambda console, now, slots, correlation: console._handle_follow(
            now, slots, correlation
        ),
        _optional_text("descriptor"),
        _optional_integer("clock"),
        _optional_integer("range_km"),
        ActionParam(name="referent", lo=0, hi=1, optional=True),
    ),
    _command_action(
        "select_target",
        lambda console, now, slots, correlation: console._handle_select_target(
            now, slots, correlation
        ),
        *_TARGET_FILTER_PARAMS,
        _optional_integer("range_km"),
        _optional_integer("mark"),
        _optional_text("mark_sector"),
        _optional_text("unheard"),
    ),
    _command_action(
        "choose_group",
        lambda console, now, slots, correlation: console._handle_choose_group(
            now, slots, correlation
        ),
        ActionParam(name="option", lo=1, hi=3),
    ),
    _command_action(
        "set_identification",
        lambda console, now, slots, correlation: console._handle_set_identification(
            now, slots
        ),
        _optional_text("identification"),
        _optional_text("descriptor"),
        _optional_integer("clock"),
        ActionParam(name="referent", lo=0, hi=1, optional=True),
    ),
    _command_action(
        "drop_target",
        lambda console, now, slots, correlation: console._handle_drop_target(),
    ),
    _command_action(
        "step",
        lambda console, now, slots, correlation: console._handle_step(
            now, slots, correlation
        ),
        _optional_text("direction"),
        _optional_integer("count"),
    ),
    _command_action(
        "engage",
        lambda console, now, slots, correlation: console._handle_engage(now, slots),
        *_TARGET_FILTER_PARAMS,
        _optional_text("weapon"),
    ),
    _command_action(
        "disengage",
        lambda console, now, slots, correlation: console._handle_disengage(),
    ),
    # Always empty: the answer is spoken later by `drain_where_is_it`.
    _command_action(
        "where_is_it",
        lambda console, now, slots, correlation: console._handle_where_is_it(slots),
        _optional_text("descriptor"),
        _optional_integer("clock"),
        ActionParam(name="referent", lo=0, hi=1, optional=True),
    ),
)

#: `task.*` -- end standing scan/watch/attack modes (`_handle_cancel_task`).
_TASK_ACTIONS = (
    _command_action(
        "cancel_task",
        lambda console, now, slots, correlation: console._handle_cancel_task(),
    ),
    _command_action(
        "cancel_scan",
        # A point scan is a scan too.
        lambda console, now, slots, correlation: console._handle_cancel_task(
            kinds=("scan_area", "scan_point")
        ),
    ),
    _command_action(
        "cancel_watch",
        lambda console, now, slots, correlation: console._handle_cancel_task(
            kinds=("watch_contact",)
        ),
    ),
)

#: `point.look` -- the explicit 9K113 request (`_handle_point`). A
#: dispatch naming no place (typed or brain) still answers "say again".
_POINT_LOOK = _command_action(
    "look",
    lambda console, now, slots, correlation: console._handle_point(
        now, slots or None, correlation_id=correlation
    ),
    _optional_text("relative"),
    _optional_integer("clock"),
    _optional_text("sector"),
    _optional_integer("distance_km"),
    token="point",
)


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


def _point_scan_line(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    """`point.scan_line(x1, z1, alt1_m, x2, z2, alt2_m, half_width_m)` -- a
    standing line scan between two ground points (`CrewConsole.scan_line`).
    `half_width_m` omitted: `BETWEEN_CORRIDOR_HALF_WIDTH_M`."""
    now = ctx.now_sim() if ctx.now_sim is not None else None
    if now is None:
        return {"ok": False, "reason": "NOT_READY"}
    start = GeoPosition(
        x=float(_int_arg(args, "x1")),
        z=float(_int_arg(args, "z1")),
        alt_m=float(_int_arg(args, "alt1_m")),
    )
    end = GeoPosition(
        x=float(_int_arg(args, "x2")),
        z=float(_int_arg(args, "z2")),
        alt_m=float(_int_arg(args, "alt2_m")),
    )
    return ctx.console.scan_line(start, end, _half_width_arg(args), now)


def _point_scan_from_here(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    """`point.scan_from_here(x, z, alt_m, half_width_m)` -- a standing line
    scan from ownship (re-read every poll) to a ground point."""
    now = ctx.now_sim() if ctx.now_sim is not None else None
    if now is None:
        return {"ok": False, "reason": "NOT_READY"}
    end = GeoPosition(
        x=float(_int_arg(args, "x")),
        z=float(_int_arg(args, "z")),
        alt_m=float(_int_arg(args, "alt_m")),
    )
    return ctx.console.scan_line(None, end, _half_width_arg(args), now)


def _half_width_arg(args: dict[str, object]) -> float:
    value = args["half_width_m"]
    if value is None:
        return BETWEEN_CORRIDOR_HALF_WIDTH_M
    assert isinstance(value, int)
    return float(value)


def _line_end_params(suffix: str) -> tuple[ActionParam, ...]:
    return (
        ActionParam(name=f"x{suffix}", lo=-_COORD_LIMIT_M, hi=_COORD_LIMIT_M),
        ActionParam(name=f"z{suffix}", lo=-_COORD_LIMIT_M, hi=_COORD_LIMIT_M),
        ActionParam(name=f"alt{suffix}_m", lo=-500, hi=9_000),
    )


_HALF_WIDTH_PARAM = ActionParam(name="half_width_m", lo=1, hi=50_000, optional=True)


_POINT_PARAMS: tuple[ActionParam, ...] = (
    # DCS x/z in metres -- generous for every theatre map (the "never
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
    Action(
        name="scan_line",
        params=(*_line_end_params("1"), *_line_end_params("2"), _HALF_WIDTH_PARAM),
        invoke=_point_scan_line,
    ),
    Action(
        name="scan_from_here",
        params=(*_POINT_PARAMS[:3], _HALF_WIDTH_PARAM),
        invoke=_point_scan_from_here,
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
    if theatre is not None:
        try:
            ref = dcs_to_snail(
                theatre,
                cast(float, args["x"]),
                cast(float, args["z"]),
                _int_arg(args, "depth"),
            )
        except ValueError:
            pass
        else:
            return {"ok": True, "snail": ref}
    if args["allow_missing"]:
        return {"ok": True}
    return {"ok": False, "reason": "NOT_READY" if theatre is None else "NOT_ON_MAP"}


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


def _coord_translate(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    theatre = _coord_theatre(ctx)
    if theatre is None:
        return {"ok": False, "reason": "OFF_MAP"}
    x, z = args["x"], args["z"]
    assert isinstance(x, float) and isinstance(z, float)
    result = translate_grid(
        x, z, _int_arg(args, "bearing_deg"), _int_arg(args, "distance_m"), theatre
    )
    if result is None:
        return {"ok": False, "reason": "OFF_MAP"}
    return {"ok": True, "x": result[0], "z": result[1]}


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
#: Constructors and grid translation all return DCS `x`/`z`, the only
#: form a coordinate holds. The other actions read a coordinate in a
#: different format. Rule files reach these through `coord.*` or a
#: coordinate's methods.
COORD_CONVERSIONS: tuple[Action, ...] = (
    Action(
        name="translate",
        params=(
            *_FINITE_POSITION_XZ,
            ActionParam(name="bearing_deg", lo=0, hi=359),
            ActionParam(name="distance_m", lo=0, hi=1_000_000),
        ),
        invoke=_coord_translate,
    ),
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
        params=(
            ActionParam(name="x", kind="real", lo=-_COORD_LIMIT_M, hi=_COORD_LIMIT_M),
            ActionParam(name="z", kind="real", lo=-_COORD_LIMIT_M, hi=_COORD_LIMIT_M),
            ActionParam(name="depth", lo=1, hi=SNAIL_MAX_DEPTH),
            ActionParam(name="allow_missing", kind="bool", optional=True),
        ),
        invoke=_coord_snail,
    ),
)


def _param_flying(ctx: ActionContext) -> str:
    """`param.flying()`: `"petrovich"` while he flies, mode 1 or
    mode 2, else `"player"`. A take still in progress (`"taking"`) reads
    `"player"`: the take's own `controls-to-petrovich` fires when it lands
    in mode 1."""
    fd_mode = ctx.console.flight_authority_state.fd_mode
    return "petrovich" if fd_mode in ("m1", "m2") else "player"


def _param_flight_mode(ctx: ActionContext) -> int | None:
    """`param.flight_mode()`: `1`, `2`, or `nil` when Petrovich is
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
    in the pilot seat."""
    if ctx.console.parked_flight_state.player_seat == "operator":
        return "operator"
    return "pilot"


def _observ_available(ctx: ActionContext) -> bool:
    config = ctx.console.aircraft_config
    return (
        config is not None
        and config.type_name == "Mi-24P"
        and config.has(EQUIPMENT_9K113)
    )


def _require_observ(ctx: ActionContext) -> None:
    if not _observ_available(ctx):
        raise RuleRuntimeError("OBSERV requires the Mi-24P's 9K113")


def _request_observ(ctx: ActionContext, *, on: bool) -> dict[str, object]:
    _require_observ(ctx)
    if on:
        return ctx.console._handle_observ_on()
    return ctx.console._handle_observ_off()


def _param_observ(ctx: ActionContext) -> str:
    """`param.observ()`: `"off"`, `"aligning"` (OBSERV
    commanded or on, gyros not yet aligned) or `"ready"` (on and aligned
    -- the 9K113 can serve a scan). From the switch under Petrovich's own
    hand and its lamps, never DCS truth he could not perceive."""
    _require_observ(ctx)
    console = ctx.console
    if console.sight_phase_is_sighting or console.observ_transition == "on":
        if console.sight_phase_is_sighting and console.sight_aligned:
            return "ready"
        return "aligning"
    return "off"


def _param_ground_speed_kmh(ctx: ActionContext) -> int | None:
    """`param.ground_speed_kmh()`: the horizontal ground speed in whole
    km/h, or `nil` before the first reading -- what Petrovich feels and
    sees over the ground (the estimator's own `fc_est_v_g`)."""
    speed = ctx.console.flight_control_state.measured_ground_speed
    return None if speed is None else round(speed)


def _param_hover(ctx: ActionContext) -> str | None:
    """`param.hover()`: `"moving"` while a mode-1 slide or move up/down
    runs, `"holding"` while he keeps a spot after "hold", else `nil`."""
    state = ctx.console.flight_authority_state
    if state.hover_v is not None or state.hover_h in HOVER_DIRECTIONS:
        return "moving"
    if state.hover_h == "hold":
        return "holding"
    return None


def _param_hover_end(ctx: ActionContext) -> str | None:
    """`param.hover_end()`: why the last hover goal ended -- `"floor"`
    (a move down reached its stop), `"hold"` (the stop word itself),
    `"speed"` (a resulting speed goal above the hover boundary),
    `"pedal"` (the speed-up for control), `"mode"` (park, unpark or a
    handover) -- or `nil` if none has. Read in the `hover-stop` trigger
    (`"hold"`/`"speed"` are commanded ends already said by their own
    command; the trigger only speaks `"floor"`/`"mode"`). Cannot climb
    on the right pedal left does not end the move; see `hover-ped-
    notice` and `pedal_margin_blocked()`."""
    return ctx.console.flight_authority_state.hover_end


def _param_pedal_margin_blocked(ctx: ActionContext) -> bool:
    """`param.pedal_margin_blocked()`: whether the right pedal has been
    pinned at or under its margin for a moment while he is not climbing
    -- Lua's own `fc_ped_margin_blocked`. Read before sending "move up"
    at all; a slow pedal-limited climb never reads blocked.
    `False` before the first reading: no refusal without evidence."""
    return ctx.console.flight_control_state.ped_margin_blocked is True


def _param_mission_phase(ctx: ActionContext) -> str | None:
    """`param.mission_phase()`: `"departure"` or `"return"`, from his own
    position against the mission file's route -- `nil` before the first
    phase, or with no phases (air start, adopted mission)."""
    return None if ctx.mission_phase is None else ctx.mission_phase()


def _param_wingman(ctx: ActionContext) -> int | None:
    """`param.wingman()`: the flight number a `wingman`-role trigger runs
    for (`[[WB-4]]`), or `nil`."""
    return ctx.wingman_scope.number


def _param_wingman_flight(ctx: ActionContext) -> dict[str, int | float] | None:
    scope = ctx.wingman_scope
    if (
        scope.number is None
        or scope.lost
        or (scope.recipients is not None and scope.number not in scope.recipients)
    ):
        return None
    return ctx.wingman_flight(scope.number)


def _param_player_unit_id(ctx: ActionContext) -> int | None:
    return ctx.flight_unit_ids()[0]


def _param_wingbrain_unit_ids(ctx: ActionContext) -> dict[int, int]:
    return dict(ctx.flight_unit_ids()[1])


def _param_waypoint_reached(ctx: ActionContext) -> int | None:
    """`param.waypoint_reached()`: the last index reached on the waypoint
    list he holds (`waypoint.get`'s numbering), or `nil`."""
    return None if ctx.waypoint_reached is None else ctx.waypoint_reached()


def _param_light(ctx: ActionContext) -> str | None:
    """`param.light()`: `"day"`, `"dusk"` (dawn too) or `"night"`, from the
    sun elevation his own eyes are dimmed by (`perception.light_level.
    light_period`); `nil` until the mission clock has been read and while
    it is lost (perception then assumes full dark; a rule is told it does
    not know)."""
    elevation = None if ctx.sun_elevation_deg is None else ctx.sun_elevation_deg()
    return None if elevation is None else light_period(elevation)


def _param_look(ctx: ActionContext) -> dict[str, str | float] | None:
    return None if ctx.look is None else ctx.look()


def _param_ownship_attitude(ctx: ActionContext) -> dict[str, float] | None:
    """`param.ownship_attitude()`: `{heading_deg, pitch_deg, bank_deg}` of the
    latest ownship snapshot (true heading, nose-up and right-bank positive),
    or `nil` before the first one."""
    state = None if ctx.ownship_pair is None else ctx.ownship_pair()[1]
    if state is None:
        return None
    return {
        "heading_deg": state.heading_true_deg,
        "pitch_deg": state.pitch_deg,
        "bank_deg": state.bank_deg,
    }


def _param_ownship_velocity(ctx: ActionContext) -> dict[str, float] | None:
    """`param.ownship_velocity()`: ground velocity `{x, y, z}` in m/s (DCS
    frame: x north, z east, y up) from the two latest ownship snapshots,
    position delta over `t_sim` delta, unsmoothed. `nil` before two snapshots
    or when `t_sim` has not advanced."""
    before, now = (None, None) if ctx.ownship_pair is None else ctx.ownship_pair()
    if now is None or before is None:
        return None
    dt = now.t_sim - before.t_sim
    if not dt > 0.0:
        return None
    return {
        "x": (now.x - before.x) / dt,
        "y": (now.alt_m - before.alt_m) / dt,
        "z": (now.z - before.z) / dt,
    }


#: `param.<name>()` -- read-only state a rule branches on (the start of
#: `[[BL-B94]]`'s catalogue). Own-flight roster identities are separate from
#: crew belief and contact data.
PARAMS: dict[
    str,
    Callable[
        [ActionContext],
        str
        | int
        | bool
        | dict[int, int]
        | dict[str, int | float]
        | dict[str, str | float]
        | None,
    ],
] = {
    "flying": _param_flying,
    "flight_mode": _param_flight_mode,
    "player_seat": _param_player_seat,
    "observ": _param_observ,
    "observ_available": _observ_available,
    "ground_speed_kmh": _param_ground_speed_kmh,
    "hover": _param_hover,
    "hover_end": _param_hover_end,
    "pedal_margin_blocked": _param_pedal_margin_blocked,
    "mission_phase": _param_mission_phase,
    "waypoint_reached": _param_waypoint_reached,
    "wingman": _param_wingman,
    "wingman_flight": _param_wingman_flight,
    "player_unit_id": _param_player_unit_id,
    "wingbrain_unit_ids": _param_wingbrain_unit_ids,
    "light": _param_light,
    "look": _param_look,
    "ownship_attitude": _param_ownship_attitude,
    "ownship_velocity": _param_ownship_velocity,
}


#: namespace name -> the actions it exposes. `engine.py` builds one Lua
#: table per entry and makes it a global visible to every rule file.
def _wingman_ref(altitude_m: object) -> str:
    """The reference for an altitude given without one (`[[WB-4]]` U4, as
    Petrovich's `resolve_altitude_reference`): radar (`agl`) below the
    700 m cap, barometric (`msl`) at or above it."""
    assert isinstance(altitude_m, int)
    return "msl" if altitude_m >= AI_PILOT_ALTITUDE_RADAR_CAP_AGL_M else "agl"


def _wingman_action(kind: str, *params: ActionParam) -> Action:
    """One `wingman.*` action (WB-3, `plans/wb-3-flight-control/plan.md`):
    the named arguments Lua gave (left-out ones dropped) become one
    command, checked and queued by `WingbrainManager.submit`. A field
    combination that does not fit is a bug in the rule ("Action file
    error."), like a wrong type.

    `[[WB-4]]`: without a `wingman` argument, a `wingman`-role trigger
    addresses its own wingman (`WingmanScope`); an altitude without `ref`
    takes Petrovich's default (`_wingman_ref`) and the result's
    `barometric` says which. The wingmen reached are added to the scope."""

    def invoke(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
        if ctx.wingman_command is None:
            return {"ok": False, "reason": "NOT_READY"}
        scope = ctx.wingman_scope
        data: dict[str, object] = {"kind": kind}
        for name, value in args.items():
            if value is not None:
                data["number" if name == "wingman" else name] = value
        if "number" not in data and scope.number is not None and not scope.lost:
            data["number"] = scope.number
        if (
            ctx.radio_only_commands
            and scope.recipients is None
            and (
                scope.number is None or scope.lost or data.get("number") != scope.number
            )
        ):
            return {"ok": False, "reason": "NO_RADIO_CALL"}
        if "altitude_m" in data and "ref" not in data:
            data["ref"] = _wingman_ref(data["altitude_m"])
        text = None
        if kind in ("set_target", "engage"):
            targets = {
                int(str(row["number"])): row.get("target")
                for row in ctx.wingman_view()
                if data.get("number") in (None, row["number"])
                and (
                    scope.recipients is None
                    or int(str(row["number"])) in scope.recipients
                )
            }

            def refuse(reason: str, line: str = "") -> dict[str, object]:
                scope.addressed.extend(n for n in targets if n not in scope.addressed)
                # Refusal is a completed action so Lua can speak the readback.
                return {"ok": True, "queued": False, "reason": reason, "text": line}

            if not targets:
                return refuse("NO_WINGMAN")
            if len(targets) != 1:
                return {"ok": True, "queued": False, "reason": "RECIPIENT_REQUIRED"}
            number, selected = next(iter(targets.items()))
            data["number"] = number
            now = ctx.now_sim() if ctx.now_sim else None
            if kind == "set_target":
                slots = {
                    k: v
                    for k, v in args.items()
                    if isinstance(v, (str, int)) and k != "wingman"
                }
                if slots.get("unheard") or not any(slots.values()):
                    return refuse("SAY_AGAIN")
                store = ctx.wingman_belief(number)
                if store is None:
                    return refuse("NO_CONTACT", WINGMAN_NO_CONTACT_READBACK)
                contact, lines = ctx.console.resolve_wingman_target(
                    now or 0.0,
                    slots,
                    store,
                    selected if isinstance(selected, str) else None,
                )
                if contact is None:
                    scope.contact_matcher = ctx.console.wingman_target_matcher(
                        slots, selected if isinstance(selected, str) else None
                    )
                    return refuse("NO_CONTACT", " ".join(lines))
                if not isinstance(contact, str):
                    return refuse("SAY_AGAIN")
                if not ctx.wingman_has_target(number, contact, now):
                    scope.contact_matcher = ctx.console.wingman_target_matcher(
                        slots, selected if isinstance(selected, str) else None
                    )
                    return refuse("NO_CONTACT", WINGMAN_NO_CONTACT_READBACK)
                data = {"kind": kind, "number": number, "contact": contact}
                text = " ".join(lines)
            else:
                if not isinstance(selected, str):
                    return refuse("NO_TARGET")
                if not ctx.wingman_has_target(number, selected, now):
                    scope.contact_matcher = ctx.console.wingman_target_matcher(
                        {}, selected
                    )
                    return refuse("TARGET_LOST")
                data["contact"] = selected
                if "weapon" in data:
                    data["weapon"] = SPOKEN_WEAPONS[str(data["weapon"])]
        if scope.recipients is not None and ctx.wingman_radio_command is not None:
            result = dict(
                ctx.wingman_radio_command(
                    data, scope.recipients, scope.four_heard_element_order
                )
            )
        elif scope.recipients is None:
            result = dict(ctx.wingman_command(data))
        else:
            result = {"ok": False, "reason": "NO_WINGMAN"}
            reached = []
            for number in sorted(scope.recipients):
                if data.get("number") not in (None, number):
                    continue
                reply = ctx.wingman_command({**data, "number": number})
                if reply.get("ok"):
                    reached.append(number)
            if reached:
                result = {"ok": True, "numbers": reached}
        numbers = result.pop("numbers", ())
        if result.get("ok") and isinstance(numbers, (list, tuple)):
            if kind in ("set_target", "engage"):
                result["queued"] = True
            if text is not None:
                result["text"] = text
            scope.addressed.extend(n for n in numbers if n not in scope.addressed)
        if "altitude_m" in data:
            result["barometric"] = data["ref"] == "msl"
        return result

    return Action(name=kind, params=params, invoke=invoke)


def _optional_int(name: str, lo: int, hi: int) -> ActionParam:
    return ActionParam(name=name, lo=lo, hi=hi, optional=True)


def _wingman_formation_action(name: str, *params: ActionParam) -> Action:
    def invoke(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
        if name == "set_formation":
            if args["delivery"] is not None:
                delivery = _str_choice(args, "delivery", ("queued", "immediate"))
                if delivery == "immediate":
                    return _request_radio_formation(args)
            args.pop("delivery")
        if ctx.wingman_formation is None:
            if name == "formation_layout":
                return {"ok": True, "controller": 0}
            return {"ok": False, "reason": "NOT_READY"}
        scope = ctx.wingman_scope
        if name == "detach" and args["wingman"] is None and not scope.lost:
            args["wingman"] = scope.number
        if name == "set_formation_offset":
            radio = _radio_actions.get()
            number = args["wingman"]
            assert isinstance(number, int)
            if (
                radio is None
                or radio.addressee != "flight"
                or number not in radio.recipients
                or radio.formation_readback is None
            ):
                return {"ok": True, "applied": False}
            result = ctx.wingman_formation(name, args, scope.recipients)
            if result.get("ok"):
                radio.formation_readback(number)
                return {"ok": True, "applied": True}
            return {"ok": True, "applied": False}
        if (
            ctx.radio_only_commands
            and scope.recipients is None
            and name
            not in ("formation_layout", "get_formation", "get_position", "get_lead")
        ) and (
            name not in ("detach", "set_position", "set_lead")
            or scope.lost
            or scope.number is None
            or args["wingman"] != scope.number
        ):
            return {"ok": False, "reason": "NO_RADIO_CALL"}
        result = ctx.wingman_formation(name, args, scope.recipients)
        numbers = result.pop("numbers", ())
        if result.get("ok") and isinstance(numbers, (list, tuple)):
            scope.addressed.extend(n for n in numbers if n not in scope.addressed)
        return result

    return Action(name=name, params=params, invoke=invoke)


def _request_radio_formation(args: dict[str, object]) -> dict[str, object]:
    shape, spacing = args["shape"], args["spacing"]
    assert isinstance(shape, str) and (spacing is None or isinstance(spacing, str))
    actions = _radio_actions.get()
    reason = (
        "NO_RADIO_CALL"
        if actions is None or actions.request_formation is None
        else actions.request_formation(shape, spacing)
    )
    if reason is None:
        return {"ok": True, "requested": True}
    return {"ok": True, "requested": False, "reason": reason}


def _radio_reception(
    _ctx: ActionContext, _args: dict[str, object]
) -> dict[str, object]:
    actions = _radio_actions.get()
    return {
        "ok": True,
        "addressee": actions.addressee if actions is not None else None,
        "recipients": {
            index: number
            for index, number in enumerate(
                sorted(actions.recipients) if actions is not None else (), start=1
            )
        },
    }


def _after_readback(_ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    actions = _radio_actions.get()
    handler = args["handler"]
    assert callable(handler)
    return {
        "ok": True,
        "queued": (
            actions is not None
            and actions.after_readback is not None
            and actions.after_readback(handler)
        ),
    }


def _channel_frequency(
    _ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    actions = _radio_actions.get()
    radio, channel = args["radio"], args["channel"]
    assert isinstance(radio, str) and isinstance(channel, int)
    frequency = (
        actions.channel_frequency(radio, channel)
        if actions is not None and actions.channel_frequency is not None
        else None
    )
    return {"ok": True, "frequency_hz": frequency}


def _set_frequency(_ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    actions = _radio_actions.get()
    frequency = args["frequency_hz"]
    assert isinstance(frequency, int)
    return {
        "ok": True,
        "queued": (
            actions is not None
            and actions.set_frequency is not None
            and actions.set_frequency(frequency)
        ),
    }


def _radio_mark_address(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    recipient = args["recipient"]
    assert isinstance(recipient, str)
    if ctx.radio_mark_address is None:
        return {"ok": True, "text": "Unable, radio unavailable."}
    return ctx.radio_mark_address(recipient)


def _radio_mark_grid(_ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    snail = args["snail"]
    assert isinstance(snail, str)
    return {"ok": True, "speech": mark_grid_words(snail)}


def _radio_transmit_mark(
    ctx: ActionContext, args: dict[str, object]
) -> dict[str, object]:
    speech, snail, recipient = args["speech"], args["snail"], args["recipient"]
    assert isinstance(speech, str)
    assert isinstance(snail, str)
    assert isinstance(recipient, str)
    if not speech.strip() or len(speech) > MAX_SAY_LEN:
        raise RuleRuntimeError("radio.transmit: invalid speech length")
    error = (
        ctx.radio_transmit_mark(speech, _int_arg(args, "index"), snail, recipient)
        if ctx.radio_transmit_mark is not None
        else "Unable, radio unavailable."
    )
    return {"ok": True, "text": error}


_RADIO_NAME = ActionParam(name="radio", kind="str")
_CHANNEL = ActionParam(name="channel", lo=0, hi=2**53 - 1)
_MARK_RECIPIENT = ActionParam(name="recipient", kind="str")
_MARK_SNAIL = ActionParam(name="snail", kind="str")
RADIO_ACTIONS = (
    Action(name="mark_address", params=(_MARK_RECIPIENT,), invoke=_radio_mark_address),
    Action(name="mark_grid", params=(_MARK_SNAIL,), invoke=_radio_mark_grid),
    Action(
        name="transmit_mark",
        params=(
            ActionParam(name="speech", kind="str"),
            ActionParam(name="index", lo=1, hi=MARK_INDEX_MAX),
            _MARK_SNAIL,
            _MARK_RECIPIENT,
        ),
        invoke=_radio_transmit_mark,
    ),
    Action(name="reception", params=(), invoke=_radio_reception),
    Action(
        name="after_readback",
        params=(ActionParam(name="handler", kind="function"),),
        invoke=_after_readback,
    ),
    Action(
        name="channel_frequency",
        params=(_RADIO_NAME, _CHANNEL),
        invoke=_channel_frequency,
    ),
    Action(
        name="set_frequency",
        params=(ActionParam(name="frequency_hz", lo=1, hi=2**53 - 1),),
        invoke=_set_frequency,
    ),
)


_WINGMAN = _optional_int("wingman", 1, MAX_FLIGHT_NUMBER)
_REQUIRED_WINGMAN = ActionParam(name="wingman", lo=1, hi=MAX_FLIGHT_NUMBER)
_SPEED = _optional_int("speed_kmh", 0, 2000)
_ALTITUDE = _optional_int("altitude_m", 0, 20_000)
_REF = ActionParam(name="ref", kind="str", optional=True)


#: WB-3 wingman flight control. Every parameter is optional so a rule
#: passes only what it wants changed (`nil` for a gap); `wingman` is the
#: flight number, left out for every wingman.
def _recovery_state(ctx: ActionContext, _args: dict[str, object]) -> dict[str, object]:
    scope = ctx.wingman_scope
    if scope.lost or scope.recipients is not None or ctx.wingman_recovery_state is None:
        return {"ok": True}
    return {**ctx.wingman_recovery_state(scope.number), "ok": True}


def _recovery_action(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    scope = ctx.wingman_scope
    if (
        scope.lost
        or scope.recipients is not None
        or ctx.wingman_recovery_action is None
    ):
        return {"ok": True, "accepted": False}
    action, episode = args["action"], args["episode"]
    assert isinstance(action, str)
    assert episode is None or type(episode) is int
    result = ctx.wingman_recovery_action(scope.number, action, episode)
    # A refused operation is an ordinary rule decision, not a Lua abort.
    return {**result, "ok": True, "accepted": result.get("ok") is True}


def _recall_follower(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    scope = ctx.wingman_scope
    return {
        "ok": True,
        "queued": (
            scope.number is not None
            and not scope.lost
            and scope.recipients is None
            and ctx.wingman_recall_follower is not None
            and ctx.wingman_recall_follower(scope.number, _int_arg(args, "follower"))
        ),
    }


def _wingman_contacts(ctx: ActionContext, args: dict[str, object]) -> dict[str, object]:
    scope = ctx.wingman_scope
    number = cast(int | None, args["wingman"])
    if number is None:
        number = scope.number
    if (
        scope.lost
        or number is None
        or (scope.number is not None and scope.number != number)
        or (
            scope.recipients is not None
            and (scope.number is None or number not in scope.recipients)
        )
    ):
        return {"ok": True}
    view = ctx.wingman_contacts(number)
    return {**view, "ok": True} if view is not None else {"ok": True}


WINGMAN_ACTIONS: tuple[Action, ...] = (
    Action(name="get_contacts", params=(_WINGMAN,), invoke=_wingman_contacts),
    Action(name="recovery_state", params=(), invoke=_recovery_state),
    Action(
        name="recall_follower",
        params=(ActionParam(name="follower", lo=1, hi=MAX_FLIGHT_NUMBER),),
        invoke=_recall_follower,
    ),
    Action(
        name="recovery",
        params=(
            ActionParam(name="action", kind="str"),
            _optional_int("episode", 1, 2**53 - 1),
        ),
        invoke=_recovery_action,
    ),
    _wingman_action(
        "set_target",
        *_TARGET_FILTER_PARAMS[:-1],
        _optional_integer("range_km"),
        _optional_integer("mark"),
        _optional_text("mark_sector"),
        _optional_text("unheard"),
        _WINGMAN,
    ),
    _wingman_action("engage", _optional_text("weapon"), _WINGMAN),
    _wingman_action("break_turn", ActionParam(name="direction", kind="str"), _WINGMAN),
    _wingman_action(
        "fly", _optional_int("heading_deg", 0, 359), _SPEED, _ALTITUDE, _REF, _WINGMAN
    ),
    _wingman_action(
        "fly_to",
        ActionParam(name="x", lo=-_COORD_LIMIT_M, hi=_COORD_LIMIT_M),
        ActionParam(name="z", lo=-_COORD_LIMIT_M, hi=_COORD_LIMIT_M),
        ActionParam(name="then", kind="str", optional=True),
        _SPEED,
        _ALTITUDE,
        _REF,
        _WINGMAN,
    ),
    _wingman_action(
        "hold",
        _optional_int("x", -_COORD_LIMIT_M, _COORD_LIMIT_M),
        _optional_int("z", -_COORD_LIMIT_M, _COORD_LIMIT_M),
        _WINGMAN,
    ),
    _wingman_action("hold_position", _WINGMAN),
    _wingman_action("rejoin", _WINGMAN),
    _wingman_formation_action("detach", _WINGMAN),
    _wingman_formation_action(
        "set_formation",
        ActionParam(name="shape", kind="str"),
        _optional_text("spacing"),
        _optional_text("delivery"),
    ),
    _wingman_formation_action("get_formation"),
    _wingman_formation_action(
        "formation_layout", ActionParam(name="shape", kind="str")
    ),
    _wingman_formation_action(
        "set_formation_offset",
        _REQUIRED_WINGMAN,
        ActionParam(name="lead", lo=1, hi=3),
        ActionParam(
            name="forward_m",
            kind="real",
            lo=-MAX_FORMATION_OFFSET_M,
            hi=MAX_FORMATION_OFFSET_M,
        ),
        ActionParam(
            name="right_m",
            kind="real",
            lo=-MAX_FORMATION_OFFSET_M,
            hi=MAX_FORMATION_OFFSET_M,
        ),
    ),
    _wingman_formation_action(
        "set_position",
        _REQUIRED_WINGMAN,
        ActionParam(
            name="forward_m", lo=-MAX_FORMATION_OFFSET_M, hi=MAX_FORMATION_OFFSET_M
        ),
        ActionParam(
            name="right_m", lo=-MAX_FORMATION_OFFSET_M, hi=MAX_FORMATION_OFFSET_M
        ),
        _optional_int("up_m", -MAX_FORMATION_OFFSET_M, MAX_FORMATION_OFFSET_M),
    ),
    _wingman_formation_action("get_position", _REQUIRED_WINGMAN),
    _wingman_formation_action(
        "set_lead",
        _REQUIRED_WINGMAN,
        ActionParam(name="kind", kind="str"),
        ActionParam(name="id", lo=1, hi=MAX_UNIT_ID),
    ),
    _wingman_formation_action("get_lead", _REQUIRED_WINGMAN),
)


ACTION_NAMESPACES: dict[str, tuple[Action, ...]] = {
    "flight": FLIGHT_ACTIONS,
    "effector": EFFECTOR_ACTIONS,
    "mark": MARK_ACTIONS,
    "waypoint": WAYPOINT_ACTIONS,
    "crew": (
        Action(name="stop_talking", params=(), invoke=_stop_talking),
        Action(name="silence", params=(), invoke=_silence),
        Action(
            name="observ_on",
            params=(),
            invoke=lambda ctx, args: _request_observ(ctx, on=True),
        ),
        Action(
            name="observ_off",
            params=(),
            invoke=lambda ctx, args: _request_observ(ctx, on=False),
        ),
        Action(
            name="weapons_armed",
            params=(),
            invoke=lambda ctx, args: ctx.console._handle_weapons_armed(),
        ),
        Action(
            name="weapons_safe",
            params=(),
            invoke=lambda ctx, args: ctx.console._handle_weapons_safe(),
        ),
        _command_action(
            "launch", lambda console, now, slots, correlation: console._handle_launch()
        ),
    ),
    "scan": (
        Action(
            name="azimuth",
            params=(
                ActionParam(name="frame", kind="str"),
                ActionParam(name="left_deg", kind="real", lo=-180, hi=360),
                ActionParam(name="right_deg", kind="real", lo=-180, hi=360),
                ActionParam(name="callout", kind="str", optional=True),
                ActionParam(name="glass_search", kind="bool", optional=True),
                *(
                    ActionParam(name=name, kind="real", lo=-180, hi=180, optional=True)
                    for name in (
                        "sight_left_deg",
                        "sight_right_deg",
                        "alternate_left_deg",
                        "alternate_right_deg",
                    )
                ),
            ),
            invoke=_scan_azimuth,
        ),
        Action(
            name="box",
            params=(
                ActionParam(name="left_deg", kind="real", lo=-15, hi=15),
                ActionParam(name="right_deg", kind="real", lo=-15, hi=15),
                ActionParam(name="down_deg", kind="real", lo=-40, hi=15),
                ActionParam(name="up_deg", kind="real", lo=-40, hi=15),
                ActionParam(name="callout", kind="str", optional=True),
            ),
            invoke=_scan_box,
        ),
        Action(name="hud_bounds", params=(), invoke=_scan_hud_bounds),
    ),
    "report": (
        Action(
            name="contacts",
            params=(
                ActionParam(name="descriptor", kind="str", optional=True),
                ActionParam(name="clock", lo=1, hi=12, optional=True),
                ActionParam(name="sector", kind="str", optional=True),
                ActionParam(name="relative", kind="str", optional=True),
                ActionParam(name="band", kind="str", optional=True),
            ),
            invoke=_report_contacts,
        ),
        Action(
            name="bearing",
            params=(ActionParam(name="bearing_degrees", lo=0, hi=359),),
            invoke=_report_contacts,
        ),
    ),
    "point": (*POINT_ACTIONS, _POINT_LOOK),
    "target": _TARGET_ACTIONS,
    "task": _TASK_ACTIONS,
    "wingman": WINGMAN_ACTIONS,
    "radio": RADIO_ACTIONS,
}
