"""`RuleSet` (id -> pattern/handler/file) and `run_rule`, plus the Lua-side
API every rule file sees on top of `RuleSandbox.base_env()`: `when.speech`
(registration), `say`/`unable`/`digits` (what a handler may *say*), and
one Lua table per `rules.actions.ACTION_NAMESPACES` entry (what a handler
may *do`). `plans/speech-rules/plan.md` Stage 1b item 2.

**Every value this module hands to Lua is a primitive or a genuine Lua
table** (`sandbox.RuleSandbox.table_from`), never a raw Python object --
`sandbox.py`'s module docstring on why that discipline, not
`attribute_filter`, is the real guarantee. `unable`/`digits` reuse
`belief.speech.render_unable`/`belief.crew_console.CrewConsole.
_digit_readback` verbatim (D7's own Stage 1b item 2 wording) rather than a
second copy -- this module may import `belief.*`; `belief.crew_console`
must never import this package back (D4: "this avoids a `belief` <->
`rules` import cycle"), so the one `CrewConsole` method a rule calls
(`increment_ai_heading`, via `rules.actions`) is reached through the
action registry, never a direct reference stored on this module's own
state."""

from __future__ import annotations

import hashlib
import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, NoReturn

from belief.crew_console import CrewConsole
from belief.effector_sequences import EffectorTrigger
from belief.speech import render_unable
from rules.actions import (
    COORD_CONVERSIONS,
    MAX_SAY_LEN,
    PARAMS,
    TABLE_STEP_DELAY_MAX_S,
    TABLE_WAIT_MAX_S,
    Action,
    ActionContext,
    TableRowSpec,
)
from rules.gates import GATE_REGISTRY
from rules.loader import RawRegistration, RawTriggerBinding, RuleLoadError, load_rules
from rules.sandbox import RuleBudgetExceeded, RuleRuntimeError, RuleSandbox

logger = logging.getLogger(__name__)

#: Safety limits, not behaviour-affecting -- ordinary literals, not
#: `tuning.*` declarations (plan's "Existing constants checked" section:
#: these bound how long a load/dispatch may run before it is aborted,
#: never what Petrovich does within that bound). Generous for any
#: plausible rule file -- the budget exists to catch a genuine infinite
#: loop, not to ration ordinary rule logic.
RULE_LOAD_INSTRUCTION_BUDGET: Final[int] = 2_000_000
RULE_DISPATCH_INSTRUCTION_BUDGET: Final[int] = 200_000


class RuleUnable(Exception):
    """An action answered `ok = false`: the action's own wrapper raises
    this instead of handing the rule a failure table, and `run_rule`
    catches it and speaks `unable(reason)` (user, 2026-11-18). Rules do not
    check `r.ok` and cannot catch this (no `pcall` in the sandbox), so
    every failure is handled in one place. Not an error: lines the handler
    already said stay spoken, and nothing is rolled back.

    lupa propagates a Python exception raised inside a callback unwrapped
    through the Lua frames (`research/2026-11-17-lupa-sandbox.md`), so
    this arrives at `run_rule` as itself, never as a `LuaError`."""

    def __init__(self, reason: str | None) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class RuleOutcome:
    """What `run_rule` hands back to `CrewConsole` (via `body.py`'s
    injected closure, never this module's types directly -- see module
    docstring). `error=True` means a Lua error happened during dispatch
    (D6): `lines` is then always `[]`, and the caller speaks `ACTION_FILE_
    ERROR_LINE` in its place and rolls back whatever one-shot state this
    dispatch set."""

    lines: list[str]
    error: bool = False


@dataclass(frozen=True)
class CompiledLuaRule:
    """One rule that loaded cleanly. `handler` is the Lua function value
    `when.speech`'s fourth argument captured -- opaque beyond "callable
    with one table argument", called only from `run_rule`. `category`
    (D16/U19) is validated against `rules.gates.GATE_REGISTRY` before
    this is ever constructed (`_build_when_table`'s `speech` closure
    below) -- `_handle_rule`'s own gate lookup can trust it. `patterns`
    (D21, `[[BL-17]]` multi-pattern stage) is at least one spoken
    wording -- a plain `when.speech(id, "a pattern", ...)` call still
    produces a one-element tuple, never a bare string on this type."""

    id: str
    patterns: tuple[str, ...]
    handler: Any
    file: str
    category: str


@dataclass(frozen=True)
class CompiledTriggerHandler:
    """One `when.trigger(trigger, role, handler)` binding that loaded
    cleanly (`plans/lua-trigger-rules/plan.md`). No id: nothing refers
    to a trigger binding by id. `handler` takes no arguments (U7)."""

    trigger: str
    role: str
    handler: Any
    file: str


@dataclass(frozen=True)
class TriggerOutcome:
    """What `run_trigger_handlers` hands back: the lines every bound
    handler said, and `error=True` when any of them raised (the caller
    announces "Action file error." once). A failing handler's own lines
    are dropped, as `run_rule` drops them; tables it already executed
    stay queued (BL-17: no rollback of side effects)."""

    lines: list[str]
    error: bool = False


#: `when.trigger`'s role argument -- Petrovich's seat when the trigger
#: fires, as a `.md` file's `petrovich-role` (U6), plus `any`.
TRIGGER_ROLES: Final[frozenset[str]] = frozenset({"pilot", "copilot", "any"})
#: Every trigger name a rule may bind -- the code's own trigger set
#: today; custom triggers (U11) would add names here.
TRIGGER_NAMES: Final[frozenset[str]] = frozenset(t.value for t in EffectorTrigger)


class _SinkHolder:
    """The one mutable piece of per-dispatch state `say` needs, scoped to
    one `RuleSet` (so a reload's fresh `RuleSet` gets its own, and the
    handlers captured by a discarded `RuleSet` are never called again --
    nothing shared at module level). `lines is None` between dispatches
    (and while no `RuleSet` has been built yet) is the "nothing is
    currently running" state; `say` is then a safe no-op rather than an
    error, since a stray call from unrelated test code should not crash."""

    def __init__(self) -> None:
        self.lines: list[str] | None = None

    def say(self, text: object) -> None:
        if self.lines is None:
            return
        rendered = str(text)
        if len(rendered) > MAX_SAY_LEN:
            rendered = rendered[:MAX_SAY_LEN]
        self.lines.append(rendered)


@dataclass(frozen=True)
class RuleSet:
    """`version` is a hash of the sorted `(id, pattern)` set (D2) --
    pushing the same set twice to the adapter is then harmless. `rules`
    holds only what loaded cleanly; `failures` is every `RuleLoadError`
    from this load, file-level and duplicate-id alike, for the startup/
    reload banner (D6)."""

    version: str
    rules: dict[str, CompiledLuaRule]
    failures: tuple[RuleLoadError, ...]
    #: Not part of this dataclass's public meaning -- see `_SinkHolder`'s
    #: own docstring. `repr=False`/`compare=False` so two `RuleSet`s with
    #: identical rules/failures still compare equal in a test regardless
    #: of which `_SinkHolder` instance backs them.
    _sink_holder: _SinkHolder = field(repr=False, compare=False)
    #: `when.trigger` bindings in load order -- file name, then the
    #: order the file declares them (`plans/lua-trigger-rules/plan.md`).
    trigger_handlers: tuple[CompiledTriggerHandler, ...] = ()

    def ids_and_pattern_lists(self) -> list[tuple[str, tuple[str, ...], str]]:
        """What `PUT /rules` sends -- `(id, patterns, category)` per
        accepted rule, in no particular order (the adapter/`body.py`
        sort as needed). `category` rides along for D17's benefit
        (Stage 3c) -- the gate check itself is entirely local to
        body-layer and never reads this wire value back. Renamed from
        `ids_and_patterns` (D21/D25, `[[BL-17]]` multi-pattern stage) --
        the wire now carries every rule's full pattern list, not one
        string each."""
        return [(rule.id, rule.patterns, rule.category) for rule in self.rules.values()]

    @classmethod
    def load(
        cls,
        rules_dir: Path,
        sandbox: RuleSandbox,
        action_namespaces: dict[str, tuple[Action, ...]],
        ctx: ActionContext,
    ) -> RuleSet:
        sink_holder = _SinkHolder()
        env_builder = _make_env_builder(sandbox, action_namespaces, ctx, sink_holder)
        registrations, load_failures = load_rules(
            rules_dir, sandbox, env_builder, RULE_LOAD_INSTRUCTION_BUDGET
        )
        rules, dup_failures = _dedupe(
            [reg for reg in registrations if isinstance(reg, RawRegistration)]
        )
        failures = tuple(load_failures) + tuple(dup_failures)
        trigger_handlers = tuple(
            CompiledTriggerHandler(
                trigger=reg.trigger, role=reg.role, handler=reg.handler, file=reg.file
            )
            for reg in registrations
            if isinstance(reg, RawTriggerBinding)
        )
        return cls(
            version=_version_of(rules),
            rules=rules,
            failures=failures,
            _sink_holder=sink_holder,
            trigger_handlers=trigger_handlers,
        )


def _dedupe(
    registrations: list[RawRegistration],
) -> tuple[dict[str, CompiledLuaRule], list[RuleLoadError]]:
    """A duplicate rule id -- within one file or across two -- disables
    every registration carrying it (D6), not just the second one: there
    is no principled way to prefer either, and silently picking one would
    hide the clash from the very author who needs to see it."""
    by_id: dict[str, list[RawRegistration]] = {}
    for reg in registrations:
        by_id.setdefault(reg.id, []).append(reg)
    rules: dict[str, CompiledLuaRule] = {}
    failures: list[RuleLoadError] = []
    for rule_id, regs in by_id.items():
        if len(regs) > 1:
            for reg in regs:
                failures.append(RuleLoadError(reg.file, rule_id, "duplicate rule id"))
            continue
        reg = regs[0]
        rules[rule_id] = CompiledLuaRule(
            id=reg.id,
            patterns=reg.patterns,
            handler=reg.handler,
            file=reg.file,
            category=reg.category,
        )
    return rules, failures


def _version_of(rules: dict[str, CompiledLuaRule]) -> str:
    """A rule's own patterns join with a fixed separator inside its own
    line (D21) -- declaration order is preserved, not re-sorted (already
    deterministic), so the version hash stays stable run to run with no
    edit."""
    material = "\n".join(
        f"{rule_id}\t{chr(0x1F).join(rule.patterns)}"
        for rule_id, rule in sorted(rules.items())
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]


def _make_action_wrapper(
    sandbox: RuleSandbox, action: Action, ctx: ActionContext
) -> Any:
    """One Lua-callable per `Action` -- validates every positional
    argument Lua passed (type and bounds for `kind="int"`, type only for
    `kind="str"` -- see `ActionParam`'s own docstring on why a string's
    further legality is `action.invoke`'s job, not this wrapper's) before
    `action.invoke` ever sees it (module docstring; security memory
    `project_ai_pilot_goal_lua_dispatch_missing_validation`), and converts
    the dict result to a genuine Lua table. An `ok = false` result raises
    `RuleUnable` instead (the rule never sees it). A bad call (wrong
    arity, wrong type, out of bounds) is a bug in the rule file, so it
    raises `RuleRuntimeError` -- "Action file error." and a log line, the
    same as `nil` arithmetic -- rather than passing for a closed reason
    (user, 2026-11-18: rules are fixed, not recovered from).

    **Arity (D20)**: a trailing `optional` parameter (`ActionParam.
    optional`) may be omitted from the Lua call entirely -- `required`
    below is the count of non-optional parameters, and any call with
    `required <= len(lua_args) <= len(action.params)` is in range. Every
    parameter Lua did not supply (an outright omission, not an explicit
    `nil`) is filled with `None` after the loop."""
    required = sum(0 if param.optional else 1 for param in action.params)

    def reject(why: str) -> NoReturn:
        raise RuleRuntimeError(f"bad call to {action.name}(): {why}")

    def wrapper(*lua_args: object) -> Any:
        if not required <= len(lua_args) <= len(action.params):
            reject(
                f"takes {required}..{len(action.params)} argument(s), "
                f"got {len(lua_args)}"
            )
        args: dict[str, object] = {}
        for param, value in zip(action.params, lua_args):
            if value is None and param.optional:
                args[param.name] = None
                continue
            if param.kind == "str":
                if not isinstance(value, str):
                    reject(f"{param.name} must be a string, got {value!r}")
                args[param.name] = value
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                reject(f"{param.name} must be a number, got {value!r}")
            if param.kind == "real":
                if not math.isfinite(value) or not (param.lo <= value <= param.hi):
                    reject(
                        f"{param.name} must be a finite number in "
                        f"{param.lo}..{param.hi}, got {value!r}"
                    )
                args[param.name] = float(value)
                continue
            if isinstance(value, float) and not math.isfinite(value):
                # A rule's own arithmetic can produce `nan`/`inf` (e.g. a
                # division by a slot-derived zero) with no stdlib needed --
                # `int()` on either raises a bare `ValueError`/
                # `OverflowError`, never a `LuaError`, which would escape
                # this wrapper uncaught (security Required Fix 1,
                # `plans/speech-rules/security-stage0-2.md`). Reject the
                # same way as any other out-of-contract value.
                reject(f"{param.name} must be finite, got {value!r}")
            int_value = int(value)
            if int_value != value or not (param.lo <= int_value <= param.hi):
                reject(
                    f"{param.name} must be a whole number in "
                    f"{param.lo}..{param.hi}, got {value!r}"
                )
            args[param.name] = int_value
        for omitted in action.params[len(lua_args) :]:
            args[omitted.name] = None
        result = action.invoke(ctx, args)
        if not result.get("ok"):
            reason = result.get("reason")
            raise RuleUnable(reason if isinstance(reason, str) else None)
        return sandbox.table_from(result)

    return wrapper


def _build_action_table(
    sandbox: RuleSandbox, actions: tuple[Action, ...], ctx: ActionContext
) -> Any:
    table = sandbox.table()
    for action in actions:
        table[action.name] = _make_action_wrapper(sandbox, action, ctx)
    return table


def _coerce_patterns(value: object) -> tuple[str, ...] | None:
    """`when.speech`'s second positional argument (D21): either a Lua
    string (today's shape, unchanged -- becomes a one-element tuple) or
    a non-empty Lua array table of non-empty strings. `None` on any
    other shape -- an empty table, a table containing a non-string
    (including `nil`/a hole), or anything that is not a string and not a
    table at all -- which the caller turns into an ordinary
    `RuleLoadError`, never a crash.

    **R1 (`plans/speech-rules/plan-multi-pattern.md`)**: a lupa table
    supports Python `len()` and 1-based `tbl[i]` indexing exactly like a
    Lua array -- confirmed directly against the pinned `lupa==2.8`
    before this was written (`len(nil-free table) == entry count`,
    `tbl[1]` is the first entry); no addendum to `research/
    2026-11-17-lupa-sandbox.md` was needed since the shape matched what
    this function assumes. A string is never also "array-like" by this
    check -- `isinstance(value, str)` is tested first and returns early,
    so a Lua string never falls through to the `len()`/indexing branch
    below."""
    if isinstance(value, str):
        return (value,) if value else None
    if isinstance(value, (bool, int, float)) or value is None:
        return None
    try:
        count = len(value)  # type: ignore[arg-type]
    except TypeError:
        return None
    if count == 0:
        return None
    patterns: list[str] = []
    for i in range(1, count + 1):
        item = value[i]  # type: ignore[index]
        if not isinstance(item, str) or not item:
            return None
        patterns.append(item)
    return tuple(patterns)


def _build_when_table(
    sandbox: RuleSandbox,
    file_label: str,
    registrations: list[RawRegistration | RawTriggerBinding],
    failures: list[RuleLoadError],
) -> Any:
    def speech(*args: object) -> None:
        """`when.speech(id, pattern | patterns, category, handler)`
        (D16/U19, category required, no default -- a missing category is
        exactly the kind of mistake a closed, visible load error should
        catch, D6's own finest-grain-honest posture; `pattern | patterns`
        widened D21, `[[BL-17]]` multi-pattern stage -- the arity itself
        stays 4, no fifth argument). Takes `*args` rather than four named
        parameters so an old-arity call (three positionals, the pre-D16
        shape) degrades to an ordinary `RuleLoadError` disabling this one
        rule -- never a bare Python `TypeError`, which lupa propagates
        through the Lua call boundary unwrapped (`research/
        2026-11-17-lupa-sandbox.md`'s own finding on exceptions raised
        inside a Python callback) and would otherwise escape `load_
        rules`'s `except (RuleCompileError, RuleRuntimeError,
        RuleBudgetExceeded)` entirely, discarding the whole file instead
        of just the one bad call."""
        if len(args) != 4:
            bad_id = args[0] if args and isinstance(args[0], str) else None
            failures.append(
                RuleLoadError(
                    file_label,
                    bad_id,
                    "when.speech: expected 4 arguments (id, pattern, "
                    f"category, handler), got {len(args)}",
                )
            )
            return
        rule_id, pattern_arg, category, handler = args
        if not isinstance(rule_id, str) or not rule_id:
            failures.append(
                RuleLoadError(file_label, None, "when.speech: id must be a string")
            )
            return
        patterns = _coerce_patterns(pattern_arg)
        if patterns is None:
            failures.append(
                RuleLoadError(
                    file_label,
                    rule_id,
                    "when.speech: pattern must be a string or a non-empty "
                    "list of strings",
                )
            )
            return
        if not isinstance(category, str) or category not in GATE_REGISTRY:
            failures.append(
                RuleLoadError(
                    file_label,
                    rule_id,
                    f"when.speech: unknown category {category!r}",
                )
            )
            return
        if not callable(handler):
            failures.append(
                RuleLoadError(
                    file_label, rule_id, "when.speech: handler must be a function"
                )
            )
            return
        registrations.append(
            RawRegistration(
                id=rule_id,
                patterns=patterns,
                handler=handler,
                file=file_label,
                category=category,
            )
        )

    def trigger(*args: object) -> None:
        """`when.trigger(trigger, role, handler)` (`plans/lua-trigger-
        rules/plan.md`). A bad call is a load error for this one binding
        only, never the whole file -- `*args` for the same reason as
        `speech` above."""
        if len(args) != 3:
            failures.append(
                RuleLoadError(
                    file_label,
                    None,
                    "when.trigger: expected 3 arguments (trigger, role, "
                    f"handler), got {len(args)}",
                )
            )
            return
        trigger_name, role, handler = args
        if not isinstance(trigger_name, str) or trigger_name not in TRIGGER_NAMES:
            failures.append(
                RuleLoadError(
                    file_label,
                    None,
                    f"when.trigger: unknown trigger {trigger_name!r}",
                )
            )
            return
        if not isinstance(role, str) or role not in TRIGGER_ROLES:
            failures.append(
                RuleLoadError(
                    file_label,
                    None,
                    f"when.trigger({trigger_name!r}): role must be pilot, "
                    f"copilot or any, got {role!r}",
                )
            )
            return
        if not callable(handler):
            failures.append(
                RuleLoadError(
                    file_label,
                    None,
                    f"when.trigger({trigger_name!r}): handler must be a function",
                )
            )
            return
        registrations.append(
            RawTriggerBinding(
                trigger=trigger_name, role=role, handler=handler, file=file_label
            )
        )

    when = sandbox.table()
    when["speech"] = speech
    when["trigger"] = trigger
    return when


def _digits_readback(n: object) -> str:
    """`digits`'s own validation boundary -- every `WordSetElement` slot
    (e.g. `s.direction`) is a Lua string, not a number, and a rule's own
    arithmetic can hand this a `nan`/`inf` float, so this cannot assume
    `n` is already a finite int/float the way the pre-rules Python code
    that called `_digit_readback` directly could. Unlike
    `_make_action_wrapper`'s reject branch, there is no pre-existing
    "the rule author checks and handles this" contract for `digits` --
    a rule just does `say(digits(n))` -- so a bad call here is a rule-file
    bug, not a legitimate precondition failure, and must raise
    `RuleRuntimeError` rather than degrade to a silent "Unable.": that
    routes through `run_rule`'s own `except` clause (D6 -- stderr log,
    "Action file error." readback, one-shot state rollback) instead of
    masquerading as one of `_UNABLE_TEMPLATES`' closed reasons
    (review-security-fix.md Required Fix 1)."""
    if isinstance(n, bool) or not isinstance(n, (int, float)):
        raise RuleRuntimeError(f"digits() called with non-numeric value: {n!r}")
    if isinstance(n, float) and not math.isfinite(n):
        raise RuleRuntimeError(f"digits() called with non-finite value: {n!r}")
    return CrewConsole._digit_readback(int(n))


#: The Lua coordinate type (user direction, 2026-12-13): built from any
#: of `coord.dcs(x, z)`, `coord.latlon(lat, lon)`, `coord.mgrs("37S CU
#: 12345 67890")` or `coord.snail("37S CU 5-8-2")` (full reference, zone
#: and band included) -- always held as DCS `x`/`z`; getters `c:dcs()` -> x, z; `c:latlon()` -> lat, lon;
#: `c:mgrs()` -> "37S CU 12345 67890"; `c:snail(depth)` -> "37S CU 5-8-2".
#: Conversions go through `actions.COORD_CONVERSIONS` (validated like any
#: action, whole metres). Also rewraps `mark.add`/`mark.get`/`mark.count`
#: so a rule passes and receives coordinate objects, never bare numbers:
#: `mark.add(c [, label])` -> `{index}`; `mark.get(n)` -> `nil` or
#: `{index, coord, altitude, label, anchor}`; `mark.count()` -> a number.
#: Likewise rewraps `waypoint.get` -> `nil` or `{index, coord, altitude,
#: label, planned_altitude_m, planned_altitude_ref, speed_mps, tot,
#: notes, action}` and `waypoint.count` -> a number (`waypoint.fly_to`
#: is unwrapped).
#: Runs in the trusted runtime (`RuleSandbox.trusted_function`) because it
#: needs `setmetatable`, which rule files do not get.
_COORD_PRELUDE = """
function(conv, mark, waypoint)
  local Coord = {}
  Coord.__index = Coord
  Coord.__metatable = "coord"
  local function round(v) return math.floor(v + 0.5) end
  local function new(x, z)
    if type(x) ~= "number" or type(z) ~= "number" or x ~= x or z ~= z then
      error("coord.dcs(x, z) needs two numbers", 2)
    end
    return setmetatable({ x = x, z = z }, Coord)
  end
  function Coord:dcs() return self.x, self.z end
  function Coord:latlon()
    local r = conv.latlon(round(self.x), round(self.z))
    return r.lat, r.lon
  end
  function Coord:mgrs() return conv.mgrs(round(self.x), round(self.z)).mgrs end
  function Coord:snail(depth)
    return conv.snail(round(self.x), round(self.z), depth).snail
  end
  local function from(r) return new(r.x, r.z) end
  local api = {
    dcs = new,
    latlon = function(lat, lon) return from(conv.from_latlon(lat, lon)) end,
    mgrs = function(ref) return from(conv.from_mgrs(ref)) end,
    snail = function(ref) return from(conv.from_snail(ref)) end,
  }
  if mark ~= nil then
    local raw_add, raw_get, raw_count = mark.add, mark.get, mark.count
    mark.add = function(c, label)
      if getmetatable(c) ~= "coord" then
        error("mark.add(coord, label) needs a coordinate from coord.dcs()", 2)
      end
      return raw_add(round(c.x), round(c.z), label)
    end
    mark.get = function(index)
      local r = raw_get(index)
      if not r.found then return nil end
      return {
        index = r.index,
        coord = new(r.x, r.z),
        altitude = r.altitude,
        label = r.label,
        anchor = r.anchor,
      }
    end
    mark.count = function() return raw_count().count end
  end
  if waypoint ~= nil then
    local raw_get, raw_count = waypoint.get, waypoint.count
    waypoint.get = function(index)
      local r = raw_get(index)
      if not r.found then return nil end
      return {
        index = r.index,
        coord = new(r.x, r.z),
        altitude = r.altitude,
        label = r.label,
        planned_altitude_m = r.planned_altitude_m,
        planned_altitude_ref = r.planned_altitude_ref,
        speed_mps = r.speed_mps,
        tot = r.tot,
        notes = r.notes,
        action = r.action,
      }
    end
    waypoint.count = function() return raw_count().count end
  end
  return api
end
"""


#: `effector.sequence()` / `effector.execute(t)` (`plans/lua-trigger-
#: rules/plan.md`). Trusted, like `_COORD_PRELUDE`, for `setmetatable`
#: (the weak-keyed table that ties a `t` to its rows, so `execute` only
#: accepts a table `sequence()` built). `t.row`/`t.wait` check each row
#: as it is added, so a bad row is an error at the rule file's own line
#: (`error(..., 2)`); `execute` copies nothing back to Lua and hands the
#: rows to `submit`. Rows added to `t` after `execute(t)` are not in the
#: table already queued.
_SEQUENCE_PRELUDE = """
function(validate, submit, wait_max, step_max)
  local owned = setmetatable({}, { __mode = "k" })
  local function bad_number(v, hi)
    return type(v) ~= "number" or v ~= v or v < 0 or v > hi
  end
  local function sequence(opts)
    local step = nil
    if opts ~= nil then
      if type(opts) ~= "table" then
        error("effector.sequence{step_delay_s = n}: options must be a table", 2)
      end
      step = opts.step_delay_s
      if step ~= nil and bad_number(step, step_max) then
        error("effector.sequence: step_delay_s must be a number in 0.."
          .. step_max, 2)
      end
    end
    local rows = {}
    local t = {}
    function t.row(effector, value, says)
      if says ~= nil and type(says) ~= "string" then
        error("t.row(effector, value, says): says must be a string", 2)
      end
      local why = validate(effector, value)
      if why ~= nil then error(why, 2) end
      rows[#rows + 1] = { effector = effector, value = value, says = says or "" }
    end
    function t.wait(seconds)
      if bad_number(seconds, wait_max) then
        error("t.wait(seconds): seconds must be a number in 0.." .. wait_max, 2)
      end
      rows[#rows + 1] = { wait = seconds }
    end
    owned[t] = { rows = rows, step = step }
    return t
  end
  local function execute(t)
    local rec = owned[t]
    if rec == nil then
      error("effector.execute(t) needs a table from effector.sequence()", 2)
    end
    local why = submit(rec.rows, rec.step)
    if why ~= nil then error(why, 2) end
  end
  return sequence, execute
end
"""


def _make_sequence_api(
    sandbox: RuleSandbox, ctx: ActionContext, file_label: str
) -> tuple[Any, Any]:
    """`(sequence, execute)` for one rule file -- per file so a queued
    table carries the file's name for log lines."""

    def validate(effector: object, value: object) -> str | None:
        if not isinstance(effector, str) or not isinstance(value, str):
            return "t.row(effector, value, says): effector and value must be strings"
        if ctx.validate_effector_row is None:
            return f"t.row: unknown effector {effector!r}"
        why = ctx.validate_effector_row(effector, value)
        return None if why is None else f"t.row: {why}"

    def submit(rows: Any, step: object) -> str | None:
        specs: list[TableRowSpec] = []
        for i in range(1, len(rows) + 1):
            row = rows[i]
            wait = row["wait"]
            if wait is not None:
                specs.append(float(wait))
                continue
            effector, value, says = row["effector"], row["value"], row["says"]
            if not (
                isinstance(effector, str)
                and isinstance(value, str)
                and isinstance(says, str)
            ):
                return "effector.execute: malformed row"
            specs.append((effector, value, says[:MAX_SAY_LEN]))
        if not specs or ctx.request_effector_table is None:
            return None
        step_s = float(step) if isinstance(step, (int, float)) else None
        return ctx.request_effector_table(specs, step_s, file_label)

    install = sandbox.trusted_function(_SEQUENCE_PRELUDE)
    sequence, execute = install(
        validate, submit, TABLE_WAIT_MAX_S, TABLE_STEP_DELAY_MAX_S
    )
    return sequence, execute


def _build_param_table(sandbox: RuleSandbox, ctx: ActionContext) -> Any:
    """`param.<name>()` -- one reader per `actions.PARAMS` entry, each a
    primitive or `nil`."""
    table = sandbox.table()
    for name, read in PARAMS.items():

        def reader(*args: object, _name: str = name, _read: Any = read) -> Any:
            if args:
                raise RuleRuntimeError(f"param.{_name}() takes no arguments")
            return _read(ctx)

        table[name] = reader
    return table


def _make_env_builder(
    sandbox: RuleSandbox,
    action_namespaces: dict[str, tuple[Action, ...]],
    ctx: ActionContext,
    sink_holder: _SinkHolder,
) -> Any:
    shared: dict[str, object] = {
        "say": sink_holder.say,
        "unable": lambda reason: render_unable(reason).text,
        "digits": _digits_readback,
    }
    for namespace, actions in action_namespaces.items():
        shared[namespace] = _build_action_table(sandbox, actions, ctx)
    conversions = _build_action_table(sandbox, COORD_CONVERSIONS, ctx)
    install = sandbox.trusted_function(_COORD_PRELUDE)
    shared["coord"] = install(conversions, shared.get("mark"), shared.get("waypoint"))

    shared["param"] = _build_param_table(sandbox, ctx)
    effector_actions: Any = shared.get("effector")

    def env_builder(
        file_label: str,
        registrations: list[RawRegistration | RawTriggerBinding],
        failures: list[RuleLoadError],
    ) -> Any:
        env = sandbox.base_env()
        for name, value in shared.items():
            env[name] = value
        effector = sandbox.table()
        if effector_actions is not None:
            for key, action in effector_actions.items():
                effector[key] = action
        effector["sequence"], effector["execute"] = _make_sequence_api(
            sandbox, ctx, file_label
        )
        env["effector"] = effector
        env["when"] = _build_when_table(sandbox, file_label, registrations, failures)
        return env

    return env_builder


def run_rule(
    rule_set: RuleSet,
    rule_id: str,
    slots: dict[str, int | str] | None,
    sandbox: RuleSandbox,
) -> RuleOutcome:
    """Calls `rule_id`'s handler with `slots` as a Lua table (empty table
    if `None`), inside the dispatch instruction budget. `rule_id` not in
    `rule_set.rules` returns an empty, non-error outcome -- callers are
    expected to check `rule_id in rule_set.rules`/`enabled_rule_ids`
    before calling this at all (D4); this is a defensive fallback, not the
    primary gate.

    **An action failing ends the handler** (`RuleUnable`): the lines it
    already said are kept and `unable(reason)` is appended -- an ordinary,
    non-error outcome.

    **Catches any bare Python exception, not only `RuleRuntimeError`/
    `RuleBudgetExceeded`** (`[[BL-17]]` Stage 4, `review-stage3b.md`'s
    optional refinement) -- Stage 0's own research
    (`research/2026-11-17-lupa-sandbox.md`) found lupa propagates a
    Python exception raised inside a callback Lua calls *unwrapped*
    through the call boundary, and Stage 4 extracted several actions
    whose own precondition is an `assert` (`increment_ai_heading`'s
    `current is not None` and its siblings), correctly unreachable today
    because the category gate already guarantees it -- but "correctly
    unreachable today" is exactly the kind of guarantee a later refactor
    can quietly break. Degrading to D6's "Action file error." here, the
    same as any other dispatch-time failure, is strictly safer than
    letting a bare `AssertionError` (or any other Python exception)
    escape `run_rule` and crash the poll loop."""
    rule = rule_set.rules.get(rule_id)
    if rule is None:
        return RuleOutcome(lines=[], error=False)
    sink = rule_set._sink_holder
    sink.lines = []
    error = False
    try:
        lua_slots = sandbox.table_from(slots) if slots else sandbox.table()
        with sandbox.run_with_budget(RULE_DISPATCH_INSTRUCTION_BUDGET):
            rule.handler(lua_slots)
    except RuleUnable as exc:
        logger.info("rule %r (%s) unable: %s", rule_id, rule.file, exc.reason)
        sink.say(render_unable(exc.reason or "").text)
    except (RuleRuntimeError, RuleBudgetExceeded) as exc:
        logger.error("rule %r (%s) dispatch error: %s", rule_id, rule.file, exc)
        error = True
    except Exception as exc:  # noqa: BLE001 -- D6's own "any failure degrades
        # to Action file error, never a crash" posture; see this function's
        # own docstring.
        logger.error(
            "rule %r (%s) dispatch error (unhandled %s): %s",
            rule_id,
            rule.file,
            type(exc).__name__,
            exc,
        )
        error = True
    lines = list(sink.lines) if sink.lines else []
    sink.lines = None
    if error:
        return RuleOutcome(lines=[], error=True)
    return RuleOutcome(lines=lines, error=False)


def run_trigger_handlers(
    rule_set: RuleSet, trigger: str, role: str, sandbox: RuleSandbox
) -> TriggerOutcome:
    """Runs every handler bound to `trigger` whose role is `role`
    (Petrovich's seat now, `pilot`/`copilot`) or `any`, in load order
    (`plans/lua-trigger-rules/plan.md`). Each handler gets its own
    instruction budget. One handler failing does not stop the next
    (alignment E6, the BL-17 failure model); an action answering
    `unable` ends that handler and speaks `unable(reason)`, as in
    `run_rule`."""
    sink = rule_set._sink_holder
    lines: list[str] = []
    error = False
    for binding in rule_set.trigger_handlers:
        if binding.trigger != trigger or binding.role not in ("any", role):
            continue
        sink.lines = []
        failed = False
        try:
            with sandbox.run_with_budget(RULE_DISPATCH_INSTRUCTION_BUDGET):
                binding.handler()
        except RuleUnable as exc:
            logger.info(
                "trigger rule %s (%s) unable: %s", trigger, binding.file, exc.reason
            )
            sink.say(render_unable(exc.reason or "").text)
        except Exception as exc:  # noqa: BLE001 -- as `run_rule`: any
            # failure is "Action file error.", never a crash.
            logger.error(
                "trigger rule %s (%s) error (%s): %s",
                trigger,
                binding.file,
                type(exc).__name__,
                exc,
            )
            failed = True
        handler_lines = list(sink.lines) if sink.lines else []
        sink.lines = None
        if failed:
            error = True
        else:
            lines.extend(handler_lines)
    return TriggerOutcome(lines=lines, error=error)
