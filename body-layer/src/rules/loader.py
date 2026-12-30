"""Load Lua rule files in filename order and collect registrations and failures.

Rules may import the sibling `tools.lua` through the sandbox. The engine's
`env_builder` supplies the rule API, action tables and registration callbacks.

The loader discards a file's registrations together after a syntax error or
failed initialization. Each file and its helper instance have separate globals.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rules import RULES_CONFIG_DIR
from rules.sandbox import (
    RuleBudgetExceeded,
    RuleCompileError,
    RuleRuntimeError,
    RuleSandbox,
    RuleUnable,
)

DEFAULT_RULES_DIR = RULES_CONFIG_DIR
_TOOLS_NAME = "tools"
_TOOLS_FILE = f"{_TOOLS_NAME}.lua"


@dataclass(frozen=True)
class RuleLoadError:
    """One load-time failure. `rule_id` is `None` for a file-level failure
    (a syntax error, or an error raised by the file's own top-level code
    outside any handler) -- the only cases this module itself produces;
    `engine.py`'s duplicate-id pass is what later produces one with a
    `rule_id` set."""

    file: str
    rule_id: str | None
    reason: str


@dataclass(frozen=True)
class RawRegistration:
    """One `when.speech(id, pattern | patterns, category, handler)` call
    that ran cleanly (`pattern` may be a single string or a list of
    patterns). `handler` is the
    Lua function value, opaque to this module -- `engine.py` is what
    calls it, with a slots table, at dispatch time.

    `category` defaults to `"always"` only so this module's own tests
    (`test_rules_loader.py`), which exercise a deliberately simplified
    fake env builder that never constructs this with one, do not need to
    supply it -- the real env builder
    (`engine.py`'s `_build_when_table`) always sets it explicitly,
    already validated against `rules.gates.GATE_REGISTRY`."""

    id: str
    patterns: tuple[str, ...]
    handler: Any
    file: str
    category: str = "always"
    #: The `{aircraft = {...}}` option (BL-18): the aircraft types the rule
    #: serves; `None` (omitted) means every aircraft.
    aircraft: frozenset[str] | None = None


@dataclass(frozen=True)
class RawTriggerBinding:
    """One `when.trigger(trigger, role, handler)` call that ran cleanly.
    Name membership is checked after all files have loaded.
    Collected through the same per-file sink as
    `RawRegistration`, so a file that fails to load drops its bindings
    too."""

    trigger: str
    role: str
    handler: Any
    file: str
    #: As `RawRegistration.aircraft`.
    aircraft: frozenset[str] | None = None


@dataclass(frozen=True)
class RawTriggerDeclaration:
    """One custom trigger declared by a rule file."""

    name: str


Registration = RawRegistration | RawTriggerBinding | RawTriggerDeclaration

#: Build a separate Lua environment and registration transaction for each file.
EnvBuilder = Callable[[str, list[Registration], list[RuleLoadError]], Any]


def _load_rule_file(
    path: Path,
    sandbox: RuleSandbox,
    env_builder: EnvBuilder,
    instruction_budget: int,
    tools_source: str | OSError | UnicodeError,
) -> tuple[list[Registration], list[RuleLoadError]]:
    file_label = path.name
    registrations: list[Registration] = []
    failures: list[RuleLoadError] = []
    env = env_builder(file_label, registrations, failures)
    loading_rule = True
    loading_tools = False
    tools: Any = None

    def require(*args: object) -> Any:
        nonlocal loading_tools, tools
        if not loading_rule:
            raise RuleRuntimeError('require("tools") is only allowed at file scope')
        if args != (_TOOLS_NAME,):
            raise RuleRuntimeError('require expects exactly one module name, "tools"')
        if tools is not None:
            return tools
        if not isinstance(tools_source, str):
            raise RuleRuntimeError(f"could not read {_TOOLS_FILE}: {tools_source}")
        module_env = env_builder(_TOOLS_FILE, [], [])
        module_env["when"] = None
        module_env["trigger"] = None
        chunk = sandbox.compile(tools_source, _TOOLS_FILE, module_env)
        # The importer already has an instruction hook. Replacing it here
        # would let the module bypass the importing file's load budget.
        loading_tools = True
        try:
            exports = chunk()
        except RuleUnable as exc:
            reason = exc.reason or "no reason given"
            raise RuleRuntimeError(
                f"action refused during initialization ({reason})"
            ) from exc
        if not sandbox.is_table(exports):
            raise RuleRuntimeError("expected the module to return a table")
        loading_tools = False
        tools = exports
        return tools

    env["require"] = require
    try:
        source = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [], [RuleLoadError(file_label, None, f"could not read: {exc}")]
    try:
        chunk = sandbox.compile(source, file_label, env)
        with sandbox.run_with_budget(instruction_budget):
            chunk()
    except (RuleCompileError, RuleRuntimeError, RuleBudgetExceeded) as exc:
        reason = f"{_TOOLS_FILE}: {exc}" if loading_tools else str(exc)
        return [], [RuleLoadError(file_label, None, reason)]
    finally:
        loading_rule = False
    return registrations, failures


def load_rules(
    rules_dir: Path,
    sandbox: RuleSandbox,
    env_builder: EnvBuilder,
    instruction_budget: int,
) -> tuple[list[Registration], list[RuleLoadError]]:
    """Load rule files directly under `rules_dir` in filename order.

    Each importing rule file gets its own instance of `tools.lua`. A missing
    rules directory behaves like an empty one.
    """
    registrations: list[Registration] = []
    failures: list[RuleLoadError] = []
    if not rules_dir.is_dir():
        return registrations, failures
    tools_source: str | OSError | UnicodeError
    try:
        tools_source = (rules_dir / _TOOLS_FILE).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        tools_source = exc
    for path in sorted(rules_dir.glob("*.lua")):
        if path.name == _TOOLS_FILE:
            continue
        file_registrations, file_failures = _load_rule_file(
            path, sandbox, env_builder, instruction_budget, tools_source
        )
        registrations.extend(file_registrations)
        failures.extend(file_failures)
    return registrations, failures
