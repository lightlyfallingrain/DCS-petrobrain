"""`RuleSet` (id -> pattern/handler/file) and `run_rule`, plus the Lua-side
API every rule file sees on top of `RuleSandbox.base_env()`: `when.speech`,
`when.trigger`, custom trigger registration and dispatch,
`say`/`unable`/`digits` (what a handler may *say*), and
one Lua table per `rules.actions.ACTION_NAMESPACES` entry (what a handler
may *do`).

**Every value this module hands to Lua is a primitive or a genuine Lua
table** (`sandbox.RuleSandbox.table_from`), never a raw Python object --
`sandbox.py`'s module docstring on why that discipline, not
`attribute_filter`, is the real guarantee. `unable`/`digits` reuse
`belief.speech.render_unable`/`belief.crew_console.CrewConsole.
_digit_readback` verbatim rather than a second copy -- this module may
import `belief.*`; `belief.crew_console` must never import this package
back (no `belief` <-> `rules` import cycle), so the one `CrewConsole` method a rule calls
(`increment_ai_heading`, via `rules.actions`) is reached through the
action registry, never a direct reference stored on this module's own
state."""

from __future__ import annotations

import hashlib
import logging
import math
from collections import deque
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from threading import Lock
from typing import Any, Final, NoReturn

from belief.crew_console import ACTION_FILE_ERROR_LINE, CrewConsole
from belief.effector_registry import aircraft_key
from belief.effector_sequences import EffectorTrigger
from belief.speech import render_unable
from perception.unit_sight import mission_unit_id
from rules.actions import (
    COORD_CONVERSIONS,
    MAX_SAY_LEN,
    PARAMS,
    TABLE_STEP_DELAY_MAX_S,
    TABLE_WAIT_MAX_S,
    Action,
    ActionContext,
    RadioRuleActions,
    TableRowSpec,
    radio_action_scope,
)
from rules.gates import GATE_REGISTRY
from rules.loader import (
    RawRegistration,
    RawTriggerBinding,
    RawTriggerDeclaration,
    Registration,
    RuleLoadError,
    load_rules,
)
from rules.sandbox import RuleBudgetExceeded, RuleRuntimeError, RuleSandbox
from rules.sandbox import RuleUnable as RuleUnable  # noqa: PLC0414
from wingbrain.recovery_message import COCKPIT_RECOVERY_TRIGGER
from wingbrain.triggers import WINGMAN_TRIGGER_NAMES

logger = logging.getLogger(__name__)

#: Safety limits, not behaviour-affecting -- ordinary literals, not
#: `tuning.*` declarations (these bound how long a load/dispatch may run
#: before it is aborted, never what Petrovich does within that bound).
#: Generous for any
#: plausible rule file -- the budget exists to catch a genuine infinite
#: loop, not to ration ordinary rule logic.
RULE_LOAD_INSTRUCTION_BUDGET: Final[int] = 2_000_000
RULE_DISPATCH_INSTRUCTION_BUDGET: Final[int] = 200_000
#: Shared across the entire chain. Both emissions and custom listener calls use it.
CUSTOM_TRIGGER_WORK_LIMIT: Final[int] = 64


@dataclass(frozen=True)
class RuleOutcome:
    """What `run_rule` hands back to `CrewConsole` (via `body.py`'s
    injected closure, never this module's types directly -- see module
    docstring). `error=True` means a Lua error happened during dispatch:
    `lines` is then always `[]`, and the caller speaks `ACTION_FILE_
    ERROR_LINE` in its place and rolls back whatever one-shot state this
    dispatch set."""

    lines: list[str]
    error: bool = False
    # Custom listeners can fail after the speech handler produced its lines.
    trigger_error: bool = False


@dataclass(frozen=True)
class CompiledLuaRule:
    """One rule that loaded cleanly. `handler` is the Lua function value
    `when.speech`'s fourth argument captured -- opaque beyond "callable
    with one table argument", called only from `run_rule`. `category` is
    validated against `rules.gates.GATE_REGISTRY` before this is ever
    constructed (`_build_when_table`'s `speech` closure below) --
    `_handle_rule`'s own gate lookup can trust it. `patterns` is at least
    one spoken
    wording -- a plain `when.speech(id, "a pattern", ...)` call still
    produces a one-element tuple, never a bare string on this type."""

    id: str
    patterns: tuple[str, ...]
    handler: Any
    file: str
    category: str
    #: The aircraft types this rule serves (BL-18); `None` = every aircraft.
    aircraft: frozenset[str] | None = None


@dataclass(frozen=True)
class CompiledTriggerHandler:
    """One `when.trigger(trigger, role, handler)` binding that loaded
    cleanly. No id: nothing refers to a trigger binding by id. `handler`
    takes no arguments."""

    trigger: str
    role: str
    handler: Any
    file: str
    #: As `CompiledLuaRule.aircraft`.
    aircraft: frozenset[str] | None = None


def serves(aircraft: frozenset[str] | None, aircraft_type: str | None) -> bool:
    """Whether a rule with the `aircraft` option serves `aircraft_type`.
    An unfiltered rule serves every aircraft; a filtered one serves only
    its own (by `aircraft_key`), and none before the aircraft is known
    (`None`): never the wrong aircraft."""
    if aircraft is None:
        return True
    return aircraft_type is not None and aircraft_key(aircraft_type) in aircraft


@dataclass(frozen=True)
class TriggerOutcome:
    """What `run_trigger_handlers` hands back: the lines every bound
    handler said, and `error=True` when any of them raised (the caller
    announces "Action file error." once). A failing handler's own lines
    are dropped, as `run_rule` drops them; tables it already executed
    stay queued (no rollback of side effects)."""

    lines: list[str]
    error: bool = False


#: `when.trigger`'s role argument -- Petrovich's seat when the trigger
#: fires, as a `.md` file's `petrovich-role`, plus `any`; and `wingman`
#: (`[[WB-4]]`).
TRIGGER_ROLES: Final[frozenset[str]] = frozenset({"pilot", "copilot", "any", "wingman"})
FIRING_EVENTS_TRIGGER: Final = "firing-events"

#: Reserved built-in trigger names.
TRIGGER_NAMES: Final[frozenset[str]] = (
    frozenset(t.value for t in EffectorTrigger)
    | WINGMAN_TRIGGER_NAMES
    | {FIRING_EVENTS_TRIGGER, COCKPIT_RECOVERY_TRIGGER}
)


def binds(binding_role: str, role: str) -> bool:
    """Whether a binding with `binding_role` runs for a firing with `role`:
    the same role, or `any` for one of Petrovich's seats. `wingman` runs
    only for `wingman`."""
    return binding_role == role or (binding_role == "any" and role != "wingman")


# A delivery wrapper can restore an actor's scope around a future dispatch.
DelayedDelivery = Callable[[Callable[[], TriggerOutcome]], TriggerOutcome]


@dataclass(frozen=True)
class _DelayedTrigger:
    name: str
    delay_s: float
    queued_at: float | None
    role: str
    aircraft_type: str | None
    deliver: DelayedDelivery | None


@dataclass
class _CustomDispatch:
    bindings: dict[str, tuple[CompiledTriggerHandler, ...]]
    pending: deque[str] = field(default_factory=deque)
    remaining: int = CUSTOM_TRIGGER_WORK_LIMIT
    exhausted: bool = False
    schedule: Callable[[list[tuple[str, float]]], None] | None = None
    radio_actions: RadioRuleActions | None = None
    role: str | None = None

    def charge(self) -> None:
        if not self.remaining:
            self.exhausted = True
            raise RuleBudgetExceeded("custom trigger work limit exceeded")
        self.remaining -= 1


@dataclass
class _HandlerDispatch:
    events: _CustomDispatch
    lines: list[str] = field(default_factory=list)
    emissions: list[str] = field(default_factory=list)
    delayed: list[tuple[str, float]] = field(default_factory=list)

    def fire(self, args: tuple[object, ...]) -> None:
        if not 1 <= len(args) <= 2 or not isinstance(args[0], str) or not args[0]:
            raise RuleRuntimeError(
                "trigger.fire: expected a trigger name and optional delay"
            )
        name = args[0]
        if name not in self.events.bindings:
            raise RuleRuntimeError(f"trigger.fire: unknown custom trigger {name!r}")
        delay = args[1] if len(args) == 2 else None
        if delay is None:
            delay = 0.0
        if (
            isinstance(delay, bool)
            or not isinstance(delay, (int, float))
            or not math.isfinite(delay)
            or delay < 0
        ):
            raise RuleRuntimeError(
                "trigger.fire: delay must be finite nonnegative seconds"
            )
        self.events.charge()
        if delay == 0:
            self.emissions.append(name)
        else:
            self.delayed.append((name, float(delay)))


class _SinkHolder:
    """Lua callbacks share the current handler's context within one rule set."""

    def __init__(self) -> None:
        self.active: ContextVar[_HandlerDispatch | None] = ContextVar(
            "active_lua_rule_handler", default=None
        )

    def say(self, text: object) -> None:
        active = self.active.get()
        if active is not None:
            active.lines.append(str(text)[:MAX_SAY_LEN])


@dataclass(frozen=True)
class RuleSet:
    """`version` is a hash of the sorted `(id, pattern)` set --
    pushing the same set twice to the adapter is then harmless. `rules`
    holds only what loaded cleanly; `failures` is every `RuleLoadError`
    from this load, file-level and duplicate-id alike, for the startup/
    reload banner."""

    version: str
    rules: dict[str, CompiledLuaRule]
    failures: tuple[RuleLoadError, ...]
    #: Callbacks use this holder to reach the active handler's context.
    _sink_holder: _SinkHolder = field(repr=False, compare=False)
    #: `when.trigger` bindings in load order -- file name, then the
    #: order the file declares them.
    trigger_handlers: tuple[CompiledTriggerHandler, ...] = ()
    _custom_triggers: dict[str, tuple[CompiledTriggerHandler, ...]] = field(
        default_factory=dict, repr=False
    )

    _now_sim: Callable[[], float | None] | None = field(
        default=None, repr=False, compare=False
    )
    debug_log: bool = False
    _delayed: list[_DelayedTrigger] = field(
        default_factory=list, init=False, repr=False, compare=False
    )
    _delayed_lock: Lock = field(
        default_factory=Lock, init=False, repr=False, compare=False
    )

    def _log_dispatch(self, event: str, name: str) -> None:
        if self.debug_log:
            with suppress(OSError):
                print(f"{event}: {name!a}", flush=True)

    def _dispatch(
        self, role: str, aircraft_type: str | None, deliver: DelayedDelivery | None
    ) -> _CustomDispatch:
        def schedule(emissions: list[tuple[str, float]]) -> None:
            now = self._now_sim() if self._now_sim is not None else None
            with self._delayed_lock:
                pending = len(self._delayed)
                if pending + len(emissions) <= CUSTOM_TRIGGER_WORK_LIMIT:
                    self._delayed.extend(
                        _DelayedTrigger(name, delay, now, role, aircraft_type, deliver)
                        for name, delay in emissions
                    )
                    return
            print(
                f"Lua trigger queue overflow: {pending} pending, "
                f"{len(emissions)} rejected (limit {CUSTOM_TRIGGER_WORK_LIMIT}).",
                flush=True,
            )
            raise RuleBudgetExceeded("delayed custom trigger queue is full")

        return _CustomDispatch(self._custom_triggers, schedule=schedule, role=role)

    def advance_delayed_triggers(
        self, now_sim: float, sandbox: RuleSandbox, aircraft_type: str | None
    ) -> TriggerOutcome:
        """Run due events in deadline order, leaving excess work queued."""
        due: list[tuple[float, _DelayedTrigger]] = []
        waiting: list[_DelayedTrigger] = []
        with self._delayed_lock:
            for event in self._delayed:
                if (
                    event.aircraft_type is not None
                    and event.aircraft_type != aircraft_type
                ):
                    continue
                if event.queued_at is None:
                    event = replace(event, queued_at=now_sim)
                assert event.queued_at is not None
                deadline = event.queued_at + event.delay_s
                if event.queued_at < now_sim and deadline <= now_sim:
                    due.append((deadline, event))
                else:
                    waiting.append(event)
            due.sort(key=lambda item: item[0])
            self._delayed[:] = [event for _, event in due] + waiting

        lines: list[str] = []
        error = False
        work = 0
        for index, _ in enumerate(due):
            # Give a started event its normal budget and leave other events
            # queued once this tick has done a dispatch's worth of work.
            if work >= CUSTOM_TRIGGER_WORK_LIMIT:
                print(
                    f"Lua trigger tick overflow: {len(due) - index} due "
                    "event(s) carried to the next tick.",
                    flush=True,
                )
                break
            with self._delayed_lock:
                event = self._delayed.pop(0)
            events = self._dispatch(event.role, event.aircraft_type, event.deliver)
            events.pending.append(event.name)
            drain = partial(
                _drain_custom_triggers,
                self,
                sandbox,
                events,
                event.role,
                event.aircraft_type,
            )
            outcome = event.deliver(drain) if event.deliver is not None else drain()
            work += 1 + CUSTOM_TRIGGER_WORK_LIMIT - events.remaining
            lines.extend(outcome.lines)
            error |= outcome.error
        return TriggerOutcome(lines, error)

    @contextmanager
    def handler_scope(
        self, events: _CustomDispatch | None = None
    ) -> Iterator[_HandlerDispatch]:
        """Capture a single handler, also used by the offline checker."""
        active = _HandlerDispatch(
            events if events is not None else _CustomDispatch(self._custom_triggers)
        )
        token = self._sink_holder.active.set(active)
        try:
            with radio_action_scope(active.events.radio_actions):
                yield active
        finally:
            self._sink_holder.active.reset(token)

    def ids_and_pattern_lists(self) -> list[tuple[str, tuple[str, ...], str]]:
        """What `PUT /rules` sends -- `(id, patterns, category)` per
        accepted rule, in no particular order (the adapter/`body.py`
        sort as needed). `category` rides along for the adapter -- the
        gate check itself is entirely local to body-layer and never reads
        this wire value back. The wire carries every rule's full pattern
        list, not one string each."""
        return [(rule.id, rule.patterns, rule.category) for rule in self.rules.values()]

    @classmethod
    def load(
        cls,
        rules_dir: Path,
        sandbox: RuleSandbox,
        action_namespaces: dict[str, tuple[Action, ...]],
        ctx: ActionContext,
        known_aircraft: frozenset[str] | None = None,
        *,
        debug_log: bool = False,
    ) -> RuleSet:
        """`known_aircraft` is every aircraft type with a configuration
        (`belief.aircraft_config.known_aircraft_types`): an `aircraft`
        option naming another is a load error for that rule (a misspelt
        type would otherwise disable it silently). `None` skips that
        check."""
        sink_holder = _SinkHolder()
        env_builder = _make_env_builder(
            sandbox, action_namespaces, ctx, sink_holder, known_aircraft
        )
        registrations, load_failures = load_rules(
            rules_dir, sandbox, env_builder, RULE_LOAD_INSTRUCTION_BUDGET
        )
        rules, dup_failures = _dedupe(
            [reg for reg in registrations if isinstance(reg, RawRegistration)]
        )
        failures = [*load_failures, *dup_failures]
        custom: dict[str, list[CompiledTriggerHandler]] = {
            reg.name: []
            for reg in registrations
            if isinstance(reg, RawTriggerDeclaration)
        }
        trigger_handlers: list[CompiledTriggerHandler] = []
        for reg in registrations:
            if not isinstance(reg, RawTriggerBinding):
                continue
            if reg.trigger not in TRIGGER_NAMES and reg.trigger not in custom:
                failures.append(
                    RuleLoadError(
                        reg.file, None, f"when.trigger: unknown trigger {reg.trigger!r}"
                    )
                )
                continue
            binding = CompiledTriggerHandler(
                trigger=reg.trigger,
                role=reg.role,
                handler=reg.handler,
                file=reg.file,
                aircraft=reg.aircraft,
            )
            trigger_handlers.append(binding)
            if reg.trigger in custom:
                custom[reg.trigger].append(binding)
        return cls(
            version=_version_of(rules),
            rules=rules,
            failures=tuple(failures),
            _sink_holder=sink_holder,
            _now_sim=ctx.now_sim,
            debug_log=debug_log,
            trigger_handlers=tuple(trigger_handlers),
            _custom_triggers={
                name: tuple(bindings) for name, bindings in custom.items()
            },
        )


def _dedupe(
    registrations: list[RawRegistration],
) -> tuple[dict[str, CompiledLuaRule], list[RuleLoadError]]:
    """A duplicate rule id -- within one file or across two -- disables
    every registration carrying it, not just the second one: there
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
            aircraft=reg.aircraft,
        )
    return rules, failures


def _version_of(rules: dict[str, CompiledLuaRule]) -> str:
    """A rule's own patterns join with a fixed separator inside its own
    line -- declaration order is preserved, not re-sorted (already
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
    (user's rule: rules are fixed, not recovered from).

    **Arity**: a trailing `optional` parameter (`ActionParam.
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
            if param.kind == "function":
                if not sandbox.is_function(value):
                    reject(f"{param.name} must be a Lua function")
                args[param.name] = value
                continue
            if param.kind == "str":
                if not isinstance(value, str):
                    reject(f"{param.name} must be a string, got {value!r}")
                args[param.name] = value
                continue
            if param.kind == "bool":
                if not isinstance(value, bool):
                    reject(f"{param.name} must be a boolean")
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
                # this wrapper uncaught. Reject the same way as any other
                # out-of-contract value.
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
        return sandbox.table_from(result, recursive=True)

    return wrapper


def _build_action_table(
    sandbox: RuleSandbox, actions: tuple[Action, ...], ctx: ActionContext
) -> Any:
    table = sandbox.table()
    for action in actions:
        table[action.name] = _make_action_wrapper(sandbox, action, ctx)
    return table


def _coerce_patterns(value: object) -> tuple[str, ...] | None:
    """`when.speech`'s second positional argument: either a Lua
    string (becomes a one-element tuple) or
    a non-empty Lua array table of non-empty strings. `None` on any
    other shape -- an empty table, a table containing a non-string
    (including `nil`/a hole), or anything that is not a string and not a
    table at all -- which the caller turns into an ordinary
    `RuleLoadError`, never a crash.

    A lupa table supports Python `len()` and 1-based `tbl[i]` indexing
    exactly like a Lua array -- confirmed against the pinned `lupa==2.8`
    (`len(nil-free table) == entry count`, `tbl[1]` is the first entry).
    A string is never also "array-like" by this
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


def _coerce_options(
    value: object, known_aircraft: frozenset[str] | None
) -> frozenset[str] | None | str:
    """A rule's optional last argument, `{aircraft = {"Mi-24P", ...}}`
    (BL-18): the aircraft set, or an error message (a `str`) the caller
    turns into a `RuleLoadError`. The table takes only `aircraft`, a
    non-empty list of type names, each in `known_aircraft` when that is
    given."""
    try:
        items = list(value.items())  # type: ignore[attr-defined]
    except (AttributeError, TypeError):
        return 'options must be a table, e.g. {aircraft = {"Mi-24P"}}'
    unknown = sorted(str(key) for key, _ in items if key != "aircraft")
    if unknown:
        return f"unknown option(s) {', '.join(unknown)}; only aircraft"
    names = _coerce_patterns(dict(items).get("aircraft"))
    if names is None:
        return "aircraft must be a non-empty list of aircraft types"
    if known_aircraft is not None:
        missing = sorted(set(names) - known_aircraft)
        if missing:
            return (
                f"unknown aircraft {', '.join(missing)}; known: "
                f"{', '.join(sorted(known_aircraft)) or 'none'}"
            )
    return frozenset(names)


def _build_when_table(
    sandbox: RuleSandbox,
    file_label: str,
    registrations: list[Registration],
    failures: list[RuleLoadError],
    known_aircraft: frozenset[str] | None = None,
) -> Any:
    def speech(*args: object) -> None:
        """`when.speech(id, pattern | patterns, category, handler)`
        (category required, no default -- a missing category is exactly
        the kind of mistake a closed, visible load error should catch).
        Takes `*args` rather than four named parameters so a wrong-arity
        call (e.g. three positionals, no category) degrades to an
        ordinary `RuleLoadError` disabling this one
        rule -- never a bare Python `TypeError`, which lupa propagates
        through the Lua call boundary unwrapped (`research/
        2026-11-17-lupa-sandbox.md`'s own finding on exceptions raised
        inside a Python callback) and would otherwise escape `load_
        rules`'s `except (RuleCompileError, RuleRuntimeError,
        RuleBudgetExceeded)` entirely, discarding the whole file instead
        of just the one bad call."""
        if len(args) not in (4, 5):
            bad_id = args[0] if args and isinstance(args[0], str) else None
            failures.append(
                RuleLoadError(
                    file_label,
                    bad_id,
                    "when.speech: expected 4 arguments (id, pattern, "
                    f"category, handler) and optional options, got {len(args)}",
                )
            )
            return
        rule_id, pattern_arg, category, handler = args[:4]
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
        aircraft: frozenset[str] | None = None
        if len(args) == 5:
            options = _coerce_options(args[4], known_aircraft)
            if isinstance(options, str):
                failures.append(
                    RuleLoadError(file_label, rule_id, f"when.speech: {options}")
                )
                return
            aircraft = options
        registrations.append(
            RawRegistration(
                id=rule_id,
                patterns=patterns,
                handler=handler,
                file=file_label,
                category=category,
                aircraft=aircraft,
            )
        )

    def trigger(*args: object) -> None:
        """`when.trigger(trigger, role, handler)`. A bad call is a load error for this one binding
        only, never the whole file -- `*args` for the same reason as
        `speech` above."""
        if len(args) not in (3, 4):
            failures.append(
                RuleLoadError(
                    file_label,
                    None,
                    "when.trigger: expected 3 arguments (trigger, role, "
                    f"handler) and optional options, got {len(args)}",
                )
            )
            return
        trigger_name, role, handler = args[:3]
        if not isinstance(trigger_name, str) or not trigger_name:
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
                    f"copilot, any or wingman, got {role!r}",
                )
            )
            return
        if trigger_name in TRIGGER_NAMES and (role == "wingman") != (
            trigger_name in WINGMAN_TRIGGER_NAMES
        ):
            failures.append(
                RuleLoadError(
                    file_label,
                    None,
                    f"when.trigger({trigger_name!r}): built-in wingman triggers "
                    f"require role wingman, and other built-ins require pilot, copilot or any "
                    f"(wingman triggers: {', '.join(sorted(WINGMAN_TRIGGER_NAMES))})",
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
        aircraft: frozenset[str] | None = None
        if len(args) == 4:
            options = _coerce_options(args[3], known_aircraft)
            if isinstance(options, str):
                failures.append(
                    RuleLoadError(
                        file_label, None, f"when.trigger({trigger_name!r}): {options}"
                    )
                )
                return
            aircraft = options
        registrations.append(
            RawTriggerBinding(
                trigger=trigger_name,
                role=role,
                handler=handler,
                file=file_label,
                aircraft=aircraft,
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
    `n` is already a finite int/float the way a direct Python caller of
    `_digit_readback` could. Unlike `_make_action_wrapper`'s reject
    branch, there is no "the rule author checks and handles this"
    contract for `digits` --
    a rule just does `say(digits(n))` -- so a bad call here is a rule-file
    bug, not a legitimate precondition failure, and must raise
    `RuleRuntimeError` rather than degrade to a silent "Unable.": that
    routes through `run_rule`'s own `except` clause (stderr log,
    "Action file error." readback, one-shot state rollback) instead of
    masquerading as one of `_UNABLE_TEMPLATES`' closed reasons."""
    if isinstance(n, bool) or not isinstance(n, (int, float)):
        raise RuleRuntimeError(f"digits() called with non-numeric value: {n!r}")
    if isinstance(n, float) and not math.isfinite(n):
        raise RuleRuntimeError(f"digits() called with non-finite value: {n!r}")
    return CrewConsole._digit_readback(int(n))


#: The Lua coordinate type (user's design): built from any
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
#: notes, action}` and `waypoint.count` -> a number. `flight.fly_to` accepts
#: a coordinate and forwards the
#: horizontal position and optional arrival label to its action wrapper.
#: Runs in the trusted runtime (`RuleSandbox.trusted_function`) because it
#: needs `setmetatable`, which rule files do not get.
_COORD_PRELUDE = """
function(conv, mark, waypoint, flight)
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
  function Coord:snail(depth, allow_missing)
    return conv.snail(self.x, self.z, depth, allow_missing).snail
  end
  local function from(r) return new(r.x, r.z) end
  function Coord:translate(bearing, distance)
    return from(conv.translate(self.x, self.z, bearing, distance))
  end
  local api = {
    dcs = new,
    latlon = function(lat, lon) return from(conv.from_latlon(lat, lon)) end,
    mgrs = function(ref) return from(conv.from_mgrs(ref)) end,
    snail = function(ref) return from(conv.from_snail(ref)) end,
  }
  if mark ~= nil then
    local raw_add, raw_add_offset = mark.add, mark.add_offset
    local raw_get, raw_count = mark.get, mark.count
    mark.add_offset = nil
    mark.add = function(c, label, anchor)
      if getmetatable(c) ~= "coord" then
        error("mark.add(coord, label) needs a coordinate from coord.dcs()", 2)
      end
      if anchor == "offset" then
        return raw_add_offset(c.x, c.z, label)
      end
      if anchor ~= nil and anchor ~= "rule" then
        error("mark.add anchor must be 'rule' or 'offset'", 2)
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
  if flight ~= nil and flight.fly_to ~= nil then
    local raw_fly_to = flight.fly_to
    flight.fly_to = function(c, label)
      if getmetatable(c) ~= "coord" then
        error("flight.fly_to needs a coordinate", 2)
      end
      return raw_fly_to(c.x, c.z, label)
    end
  end
  return api
end
"""


#: The global `vec` (BL-B189). The maths lives in `vec.lua` beside this file
#: (read once; a stateless, process-wide instance, unlike `tools.lua`). It sits
#: here, not in the rules directory, because the loader treats every
#: `*.lua` there as a rule file. Trusted, like `_COORD_PRELUDE`, for
#: `setmetatable`.
_VEC_SOURCE = (Path(__file__).with_name("vec.lua")).read_text(encoding="utf-8")
_VEC_PRELUDE = """
function(param, source)
  local Vec = {}
  Vec.__index = Vec
  Vec.__metatable = "vec"
  local function finite(n) return type(n) == "number" and n - n == 0 end
  local function new(x, y, z)
    if not (finite(x) and finite(y) and finite(z)) then
      error("vec needs three finite numbers", 2)
    end
    -- Floats only: integer components would wrap in products.
    return setmetatable({ x = x + 0.0, y = y + 0.0, z = z + 0.0 }, Vec)
  end
  return load("return " .. source)()(new, Vec, param)
end
"""

#: `effector.sequence()` / `effector.execute(t)`. Trusted, like `_COORD_PRELUDE`, for `setmetatable`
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


def _make_cockpit_reader(
    api: str, read: Callable[[str], str | bool | float | None] | None
) -> Callable[..., str | bool | float | None]:
    def reader(*args: object) -> str | bool | float | None:
        if len(args) != 1 or not isinstance(args[0], str):
            raise RuleRuntimeError(f"{api} requires one string name")
        if read is None:
            raise RuleRuntimeError(f"{api}: cockpit readings unavailable")
        try:
            return read(args[0])
        except ValueError as exc:
            raise RuleRuntimeError(f"{api}: {exc}") from exc

    return reader


def _build_param_table(sandbox: RuleSandbox, ctx: ActionContext) -> Any:
    """One reader per `actions.PARAMS` entry, with fresh Lua tables for mappings."""
    table = sandbox.table()
    for name, read in PARAMS.items():

        def reader(*args: object, _name: str = name, _read: Any = read) -> Any:
            if args:
                raise RuleRuntimeError(f"param.{_name}() takes no arguments")
            value = _read(ctx)
            return sandbox.table_from(value) if isinstance(value, dict) else value

        table[name] = reader
    return table


def _build_trigger_table(
    sandbox: RuleSandbox,
    sink: _SinkHolder,
    file_label: str,
    registrations: list[Registration],
    failures: list[RuleLoadError],
) -> Any:
    def register(*args: object) -> None:
        if sink.active.get() is not None:
            raise RuleRuntimeError("trigger.register: only allowed while loading rules")
        if len(args) != 1 or not isinstance(args[0], str) or not args[0]:
            failures.append(
                RuleLoadError(
                    file_label,
                    None,
                    "trigger.register: expected one nonempty trigger name",
                )
            )
            return
        name = args[0]
        if name in TRIGGER_NAMES:
            failures.append(
                RuleLoadError(
                    file_label, None, f"trigger.register: reserved name {name!r}"
                )
            )
            return
        registrations.append(RawTriggerDeclaration(name))

    def fire(*args: object) -> None:
        active = sink.active.get()
        if active is None:
            failures.append(
                RuleLoadError(
                    file_label, None, "trigger.fire: only allowed inside handlers"
                )
            )
            return
        active.fire(args)

    trigger = sandbox.table()
    trigger["register"] = register
    trigger["fire"] = fire
    return trigger


_RADIO_PRELUDE = """
function(radio)
  local transmit_mark = radio.transmit_mark
  radio.transmit_mark = nil
  radio.transmit = function(message)
    if type(message) ~= "table" or type(message.data) ~= "table" then
      error("radio.transmit needs a message with speech and data", 2)
    end
    for key in pairs(message) do
      if key ~= "speech" and key ~= "data" then
        error("radio.transmit: unsupported message field", 2)
      end
    end
    local data = message.data
    if data.kind ~= "mark" then error("radio.transmit: unsupported message kind", 2) end
    for key in pairs(data) do
      if key ~= "kind" and key ~= "index" and key ~= "snail" and key ~= "addressee" then
        error("radio.transmit: unsupported mark field", 2)
      end
    end
    return transmit_mark(message.speech, data.index, data.snail, data.addressee)
  end
end
"""


def _make_env_builder(
    sandbox: RuleSandbox,
    action_namespaces: dict[str, tuple[Action, ...]],
    ctx: ActionContext,
    sink_holder: _SinkHolder,
    known_aircraft: frozenset[str] | None = None,
) -> Any:
    def unit_sight_query(detection: bool, args: tuple[object, ...]) -> bool:
        active = sink_holder.active.get()
        unit_id = mission_unit_id(args[0]) if len(args) == 1 else None
        if active is None or unit_id is None:
            return False
        sight = ctx.unit_sight(wingman_role=active.events.role == "wingman")
        return unit_id in (sight.detected if detection else sight.visible)

    def detect(*args: object) -> bool:
        return unit_sight_query(True, args)

    shared: dict[str, object] = {
        "can_see_unit": lambda *args: unit_sight_query(False, args),
        "is_detected": detect,
        "is_deteceted": detect,
        "say": sink_holder.say,
        "unable": lambda reason: render_unable(reason).text,
        "digits": _digits_readback,
    }
    for namespace, actions in action_namespaces.items():
        shared[namespace] = _build_action_table(sandbox, actions, ctx)
    radio: Any = shared.get("radio")
    if radio is not None and radio.transmit_mark is not None:
        sandbox.trusted_function(_RADIO_PRELUDE)(radio)
    if radio is not None:

        def send_command(
            speech: object, token: object, slots: Any, recipient: object
        ) -> Any:
            if (
                not isinstance(speech, str)
                or not speech.strip()
                or len(speech) > MAX_SAY_LEN
                or not isinstance(token, str)
                or not (
                    recipient == "flight"
                    or type(recipient) is int
                    and 1 <= recipient <= 16
                )
                or not (slots is None or sandbox.is_table(slots))
            ):
                raise RuleRuntimeError("radio.send_command: invalid command")
            assert isinstance(recipient, (int, str))
            payload: dict[str, int | str] = {}
            if slots is not None:
                for key, value in slots.items():
                    if (
                        not isinstance(key, str)
                        or len(key) > 64
                        or not (
                            type(value) is int
                            or isinstance(value, str)
                            and len(value) <= MAX_SAY_LEN
                        )
                        or len(payload) >= 24
                    ):
                        raise RuleRuntimeError("radio.send_command: invalid slots")
                    payload[key] = value
            scope = ctx.wingman_scope
            active = sink_holder.active.get()
            actor = scope.number if not scope.lost else None
            queued = (
                active is not None
                and (scope.recipients is None or actor is not None)
                and ctx.radio_send_command is not None
                and ctx.radio_send_command(speech, token, payload, recipient, actor)
            )
            return sandbox.table_from({"ok": True, "queued": queued})

        radio["send_command"] = send_command
    conversions = _build_action_table(sandbox, COORD_CONVERSIONS, ctx)
    install = sandbox.trusted_function(_COORD_PRELUDE)
    shared["coord"] = install(
        conversions, shared.get("mark"), shared.get("waypoint"), shared.get("flight")
    )

    shared["param"] = _build_param_table(sandbox, ctx)
    shared["vec"] = sandbox.trusted_function(_VEC_PRELUDE)(shared["param"], _VEC_SOURCE)
    effector_actions: Any = shared.get("effector")
    read_effector = _make_cockpit_reader("effector.read", ctx.read_effector)
    read_indicator = _make_cockpit_reader("indicator.read", ctx.read_indicator)

    def env_builder(
        file_label: str,
        registrations: list[Registration],
        failures: list[RuleLoadError],
    ) -> Any:
        env = sandbox.base_env()
        for name, value in shared.items():
            env[name] = value
        effector = sandbox.table()
        if effector_actions is not None:
            for key, action in effector_actions.items():
                effector[key] = action
        effector["read"] = read_effector
        effector["sequence"], effector["execute"] = _make_sequence_api(
            sandbox, ctx, file_label
        )
        env["effector"] = effector
        indicator = sandbox.table()
        indicator["read"] = read_indicator
        env["indicator"] = indicator
        env["when"] = _build_when_table(
            sandbox, file_label, registrations, failures, known_aircraft
        )
        env["trigger"] = _build_trigger_table(
            sandbox, sink_holder, file_label, registrations, failures
        )
        return env

    return env_builder


def _invoke_handler(
    rule_set: RuleSet,
    sandbox: RuleSandbox,
    events: _CustomDispatch,
    label: str,
    file: str,
    run: Callable[[], None],
) -> RuleOutcome:
    with rule_set.handler_scope(events) as active:
        try:
            with sandbox.run_with_budget(RULE_DISPATCH_INSTRUCTION_BUDGET):
                try:
                    run()
                except RuleUnable as exc:
                    logger.info("%s (%s) unable: %s", label, file, exc.reason)
                    rule_set._sink_holder.say(render_unable(exc.reason or "").text)
            if active.delayed and events.schedule is not None:
                events.schedule(active.delayed)
        except Exception as exc:  # noqa: BLE001 -- Python callbacks in Lua may raise.
            logger.error(
                "%s (%s) dispatch error (%s): %s", label, file, type(exc).__name__, exc
            )
            return RuleOutcome(lines=[], error=True)
        events.pending.extend(active.emissions)
        return RuleOutcome(lines=active.lines)


def _drain_custom_triggers(
    rule_set: RuleSet,
    sandbox: RuleSandbox,
    events: _CustomDispatch,
    role: str,
    aircraft_type: str | None,
) -> TriggerOutcome:
    lines: list[str] = []
    error = False
    while events.pending and not events.exhausted:
        name = events.pending.popleft()
        rule_set._log_dispatch("Trigger fired", name)
        for binding in events.bindings[name]:
            if not binds(binding.role, role) or not serves(
                binding.aircraft, aircraft_type
            ):
                continue
            try:
                events.charge()
            except RuleBudgetExceeded:
                logger.error("custom trigger %r: work limit exceeded", name)
                break
            outcome = _invoke_handler(
                rule_set,
                sandbox,
                events,
                f"trigger rule {name!r}",
                binding.file,
                binding.handler,
            )
            lines.extend(outcome.lines)
            error |= outcome.error
            if events.exhausted:
                break
    if events.exhausted:
        events.pending.clear()
    return TriggerOutcome(lines=lines, error=error or events.exhausted)


def run_rule(
    rule_set: RuleSet,
    rule_id: str,
    slots: dict[str, int | str] | None,
    sandbox: RuleSandbox,
    aircraft_type: str | None = None,
    *,
    role: str = "copilot",
    deliver_delayed: DelayedDelivery | None = None,
    radio_actions: RadioRuleActions | None = None,
) -> RuleOutcome:
    """Run a speech handler and deliver its custom triggers for the same actor.

    The handler takes a Lua slots table. Missing IDs produce an empty
    outcome. An aircraft mismatch produces the standard refusal.

    An action refusal stops only its handler and keeps its earlier lines
    and emissions. On a speech handler error, discard its lines and
    emissions and let the caller roll back the command. Custom listener
    failures keep the speech result and report an action-file error
    alongside the readback.
    """
    rule = rule_set.rules.get(rule_id)
    if rule is None:
        return RuleOutcome(lines=[])
    if not serves(rule.aircraft, aircraft_type):
        logger.info("rule %r: not for aircraft %s", rule_id, aircraft_type)
        return RuleOutcome(lines=[render_unable("NO_EQUIPMENT").text])

    def invoke() -> None:
        rule.handler(sandbox.table_from(slots) if slots else sandbox.table())

    events = rule_set._dispatch(role, aircraft_type, deliver_delayed)
    events.radio_actions = radio_actions
    rule_set._log_dispatch("Running rule", rule.id)
    outcome = _invoke_handler(
        rule_set, sandbox, events, f"rule {rule_id!r}", rule.file, invoke
    )
    if outcome.error:
        return outcome
    emitted = _drain_custom_triggers(rule_set, sandbox, events, role, aircraft_type)
    lines = outcome.lines + emitted.lines
    if emitted.error:
        lines.append(ACTION_FILE_ERROR_LINE)
    return RuleOutcome(lines=lines, trigger_error=emitted.error)


def run_radio_readback(
    rule_set: RuleSet,
    sandbox: RuleSandbox,
    handler: Callable[[int, str | None], None],
    number: int,
    aircraft_type: str | None,
    actions: RadioRuleActions,
    file: str,
) -> RuleOutcome:
    """Run one readback continuation with fresh speech and radio scopes."""
    completed = False

    def invoke() -> None:
        nonlocal completed
        handler(number, aircraft_type)
        completed = True

    outcome = _invoke_handler(
        rule_set,
        sandbox,
        _CustomDispatch({}, radio_actions=actions),
        "radio readback",
        file,
        invoke,
    )
    return outcome if completed else RuleOutcome(lines=[], error=True)


def firing_events_table(
    sandbox: RuleSandbox, records: Sequence[Mapping[str, Any]]
) -> Any:
    """Copy the observed fields into a fresh Lua array for each handler."""
    rows = {}
    for index, record in enumerate(records, start=1):
        row = {
            field: record.get(field)
            for field in (
                "initiator",
                "initiator_class",
                "target",
                "target_class",
                "start_time",
                "end_time",
                "weapon",
                "hit",
            )
        }
        for key in ("initiator_position", "target_position"):
            position = record.get(key)
            if position is not None:
                row[key] = sandbox.table_from({"x": position["x"], "y": position["y"]})
        rows[index] = sandbox.table_from(row)
    return sandbox.table_from(rows)


def run_trigger_handlers(
    rule_set: RuleSet,
    trigger: str,
    role: str,
    sandbox: RuleSandbox,
    aircraft_type: str | None = None,
    *,
    deliver_delayed: DelayedDelivery | None = None,
    firing_events: Sequence[Mapping[str, Any]] = (),
) -> TriggerOutcome:
    """Dispatch a built-in trigger in load order, draining custom emissions
    after each handler. Failed handlers contribute no lines or emissions.
    """
    if trigger not in TRIGGER_NAMES:
        return TriggerOutcome(lines=[])
    if trigger == FIRING_EVENTS_TRIGGER and not firing_events:
        return TriggerOutcome(lines=[])
    rule_set._log_dispatch("Trigger fired", trigger)
    events = rule_set._dispatch(role, aircraft_type, deliver_delayed)
    lines: list[str] = []
    error = False
    for binding in rule_set.trigger_handlers:
        if binding.trigger != trigger or not binds(binding.role, role):
            continue
        if not serves(binding.aircraft, aircraft_type):
            continue
        invoke = binding.handler
        if trigger == FIRING_EVENTS_TRIGGER:
            invoke = partial(
                binding.handler, firing_events_table(sandbox, firing_events)
            )
        outcome = _invoke_handler(
            rule_set,
            sandbox,
            events,
            f"trigger rule {trigger!r}",
            binding.file,
            invoke,
        )
        lines.extend(outcome.lines)
        error |= outcome.error
        if events.pending:
            emitted = _drain_custom_triggers(
                rule_set, sandbox, events, role, aircraft_type
            )
            lines.extend(emitted.lines)
            error |= emitted.error
    return TriggerOutcome(lines=lines, error=error)
