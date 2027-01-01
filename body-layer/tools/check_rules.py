"""Check `config/rules/*.lua` without flying (`[[BL-17]]`). User: *"Syntax
check and type check to catch errors while editing the rule lua files,
without actually flying."*

Five checks, each reported as `file: rule 'id': message` (a Lua error's own
message carries the line number):

1. **Lua syntax and load errors** -- every file is loaded in the same
   sandbox body-layer uses.
2. **`when.speech` declarations** -- duplicate id, unknown category, a bad
   argument count; the loader's own checks, unchanged.
3. **Wording** -- the pattern grammar and the collision check `PUT /rules`
   runs, offline, through audio-adapter's own
   `tools/check_rule_patterns.py` (a subprocess, not an import -- the
   subprojects stay independent). Skipped with a warning when
   audio-adapter's venv is missing.
4. **Handlers, by dry run** -- every handler is called with sample slot
   values from step 3 (each directive alternative, each slot form),
   against the real actions on a throwaway `CrewConsole` that is flying
   through the AI overlay (and, separately, hovering, and separately
   flying on the raw axes in mode 1, so the `_by_mode`-wrapped actions'
   own axes bodies run too, not just the overlay ones), and once more
   with every action failing, so the "unable" path runs too (an action
   failing is a normal outcome, not a finding). Catches a misspelt
   action, a wrong argument, `nil` arithmetic, a `digits()` of a string,
   and an `effector.write` naming an effector or value the registry does
   not have. A branch none of the samples reaches is not checked -- this
   is a dry run, not a type checker.
5. **Trigger handlers, by dry run** (`when.trigger`) -- every handler is
   called for each player seat (pilot, operator) times who flies (the
   player, Petrovich in mode 1, Petrovich in mode 2), as Petrovich in the
   pilot and the copilot seat (a handler runs only where its role
   matches), with `t.row` and `effector.execute` checked against the real
   registry.

Both dry runs play every configured aircraft (`config/rules/*/
aircraft.toml`) and one unconfigured aircraft (no equipment, no effectors),
each with only the rules that serve it (the `aircraft` option, BL-18): a
rule for every aircraft that writes an effector one of them does not map is
reported. An `aircraft` option naming an unconfigured type is a load error
(check 2).

Exit status: 0 clean, 1 errors found.

    cd body-layer && .venv/bin/python tools/check_rules.py [RULES_DIR]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

_BODY_LAYER_ROOT = Path(__file__).resolve().parent.parent
_SRC_DIR = _BODY_LAYER_ROOT / "src"
_WORLD_MODEL_SRC_DIR = _BODY_LAYER_ROOT.parent / "world-model" / "src"
_DCS_COORDS_SRC_DIR = _BODY_LAYER_ROOT.parent / "dcs-coords" / "src"
for _path in (_SRC_DIR, _WORLD_MODEL_SRC_DIR, _DCS_COORDS_SRC_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from belief.ai_pilot_wheel import ParkedFlightState
from belief.aircraft_config import (
    AircraftConfig,
    known_aircraft_types,
    load_aircraft_config,
)
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.effector_registry import (
    EffectorDef,
    PolledSet,
    aircraft_dir_name,
)
from belief.effector_sequences import Row, SwitchRow, WaitRow, make_effector_table
from belief.flight_authority import FlightAuthorityState
from belief.flight_control import FlightControlState
from body import _bind_rule_cockpit_reads, _load_effector_config
from rules.actions import ACTION_NAMESPACES, Action, ActionContext, TableRowSpec
from rules.engine import (
    FIRING_EVENTS_TRIGGER,
    RULE_DISPATCH_INSTRUCTION_BUDGET,
    CompiledLuaRule,
    RuleSet,
    RuleUnable,
    firing_events_table,
    serves,
)
from rules.gates import rule_channel
from rules.loader import DEFAULT_RULES_DIR
from rules.sandbox import RuleSandbox
from wingbrain.commands import parse_command
from wingbrain.triggers import WINGMAN_LOST

#: The aircraft no configuration names, which every dry run also plays.
UNCONFIGURED_AIRCRAFT = "an unconfigured aircraft"


def _aircraft_cases() -> list[AircraftConfig]:
    """Every configured aircraft, then one unconfigured one."""
    return [
        *(load_aircraft_config(name) for name in sorted(known_aircraft_types())),
        AircraftConfig(type_name=UNCONFIGURED_AIRCRAFT),
    ]


def _registry_for(
    registries: Mapping[str, Mapping[str, EffectorDef]], aircraft: AircraftConfig
) -> Mapping[str, EffectorDef]:
    if aircraft.type_name == UNCONFIGURED_AIRCRAFT:
        return {}
    return registries.get(aircraft_dir_name(aircraft.type_name), {})


def _effector_source(aircraft: AircraftConfig) -> str:
    if aircraft.type_name == UNCONFIGURED_AIRCRAFT:
        return "not mapped on an unconfigured aircraft"
    return f"no such effector/value in {aircraft_dir_name(aircraft.type_name)}/effectors.toml"


_ADAPTER_ROOT = _BODY_LAYER_ROOT.parent / "audio-adapter"
_ADAPTER_PYTHON = _ADAPTER_ROOT / ".venv" / "bin" / "python"
_ADAPTER_TOOL = _ADAPTER_ROOT / "tools" / "check_rule_patterns.py"
#: The shipped rules as audio-adapter's tests see them (`--dump-rules`).
SHIPPED_RULES_FIXTURE = _ADAPTER_ROOT / "tests" / "fixtures" / "shipped_rules.json"

#: The flight states a handler is dry-run in. Held values are set so the
#: real actions take their success path; the category gate itself is not
#: run (a dry run checks the handler, not who may call it).
_FLYING = ParkedFlightState(
    parked_active=True,
    ai_mode="FLT",
    held_heading=120.0,
    held_altitude=300.0,
    held_altitude_ref="R",
    held_speed=150.0,
)
#: Never parked -- `console.parked_flight_state` for every scenario that
#: is not flying through the AI overlay (the two mode-1 scenarios below).
_NOT_PARKED = ParkedFlightState()
#: Mode 1 -- `_AXES_FLYING_DIAG` is the plain diagnostics mirror
#: (`FlightControlState` carries nothing else), `_AXES_FLYING_AUTHORITY`
#: the desired-state/authority mirror a dry run needs so the
#: `_by_mode`-wrapped actions' own axes bodies
#: (`axes_set_heading`/`axes_step_speed`/...) actually run, not just the
#: overlay ones the other scenarios cover.
_AXES_FLYING_DIAG = FlightControlState(
    measured_heading=120.0,
    measured_altitude=300.0,
    measured_speed=150.0,
)
_AXES_FLYING_AUTHORITY = FlightAuthorityState(
    fd_mode="m1",
    hdg_mode="heading",
    heading_deg=120.0,
    alt_m=300.0,
    alt_ref="agl",
    ias_kmh=150.0,
)


def _authority_for(
    state: ParkedFlightState, axes_authority: FlightAuthorityState | None
) -> FlightAuthorityState:
    """`CrewConsole.flight_mode()`/`current_crew_state()` read
    `flight_authority_state`, not `parked_flight_state`/
    `flight_control_state` directly -- mirror the same scenario onto it so
    a dry run still reaches the real action bodies, not just the gate.
    `state.held_altitude_ref` is `ParkedFlightState`'s own "R"/"B" letter
    -- mapped onto `FlightAuthorityState.alt_ref`'s own `"agl"`/`"baro"`
    vocabulary, never passed through verbatim."""
    if state.parked_active:
        return FlightAuthorityState(
            fd_mode="m2",
            hdg_mode="heading" if state.held_heading is not None else None,
            heading_deg=state.held_heading,
            alt_m=state.held_altitude,
            alt_ref="baro" if state.held_altitude_ref == "B" else "agl",
            ias_kmh=state.held_speed,
        )
    if axes_authority is not None:
        return axes_authority
    return FlightAuthorityState()


_SCENARIOS: tuple[
    tuple[
        str, ParkedFlightState, FlightControlState, FlightAuthorityState | None, bool
    ],
    ...,
] = (
    ("flying", _FLYING, FlightControlState(), None, False),
    (
        "hovering",
        replace(_FLYING, ai_mode="HVRT"),
        FlightControlState(),
        None,
        False,
    ),
    (
        "axes flying",
        _NOT_PARKED,
        _AXES_FLYING_DIAG,
        _AXES_FLYING_AUTHORITY,
        False,
    ),
    ("every action fails", _FLYING, FlightControlState(), None, True),
)


@dataclass(frozen=True)
class Finding:
    file: str
    rule_id: str | None
    message: str

    def render(self) -> str:
        where = f" rule '{self.rule_id}':" if self.rule_id else ""
        return f"{self.file}:{where} {self.message}"


def _first_line(exc: Exception) -> str:
    # A Lua error carries a stack traceback after the first line; the first
    # line already names the file and line number.
    return str(exc).splitlines()[0] if str(exc) else type(exc).__name__


def _failing_namespaces() -> dict[str, tuple[Action, ...]]:
    def fail(_ctx: ActionContext, _args: dict[str, object]) -> dict[str, object]:
        return {"ok": False, "reason": None}

    return {
        namespace: tuple(replace(action, invoke=fail) for action in actions)
        for namespace, actions in ACTION_NAMESPACES.items()
    }


def _dry_wingman_command(data: dict[str, object]) -> dict[str, object]:
    """`wingman.*` in a dry run: the command is checked as the wingbrain
    manager checks it (a malformed one is a finding) and reaches wingman 2."""
    parse_command(data)
    return {"ok": True, "numbers": [2]}


def rules_payload(rule_set: RuleSet) -> list[dict[str, Any]]:
    """The `PUT /rules` rule list, sorted by id (rule files carry no
    meaningful order): the one form every audio-adapter consumer (server,
    tools, test fixture) reads."""
    return [
        {
            "id": rule_id,
            "patterns": list(patterns),
            "category": category,
            "channel": rule_channel(category),
        }
        for rule_id, patterns, category in sorted(rule_set.ids_and_pattern_lists())
    ]


def dump_rules(rules_dir: Path) -> str:
    """`rules_payload` of `rules_dir` as stable JSON text."""
    sandbox = RuleSandbox()
    ctx = ActionContext(console=CrewConsole(store=ContactStore()))
    rule_set = RuleSet.load(
        rules_dir, sandbox, ACTION_NAMESPACES, ctx, known_aircraft_types()
    )
    return json.dumps(rules_payload(rule_set), indent=1) + "\n"


def _check_wording(
    rule_set: RuleSet, adapter_python: Path
) -> tuple[list[Finding], dict[str, list[dict[str, Any]]] | None, str | None]:
    """Runs audio-adapter's pattern checker. Returns findings, per-rule
    samples, and a warning when the check could not run at all."""
    if not adapter_python.is_file():
        return (
            [],
            None,
            (
                f"wording not checked: {adapter_python} not found "
                "(build audio-adapter's .venv to enable it)"
            ),
        )
    payload = rules_payload(rule_set)
    proc = subprocess.run(
        [str(adapter_python), str(_ADAPTER_TOOL)],
        check=False,
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=_ADAPTER_ROOT,
        env={"PYTHONPATH": str(_ADAPTER_ROOT / "src"), "PATH": "/usr/bin:/bin"},
        timeout=120,
    )
    if proc.returncode != 0:
        return [], None, f"wording not checked: pattern checker failed:\n{proc.stderr}"
    result = json.loads(proc.stdout)
    files = {rule.id: rule.file for rule in rule_set.rules.values()}
    findings = [
        Finding(files.get(item["id"], "?"), item["id"], item["reason"])
        for item in result["rejected"]
    ]
    return findings, result["samples"], None


def _slot_sets(
    rule: CompiledLuaRule, samples: dict[str, list[dict[str, Any]]] | None
) -> Iterator[tuple[str, dict[str, Any] | None]]:
    if samples is None:
        # No wording check, so no slot values: a rule with slots cannot be
        # dry-run meaningfully (`check` warns), one without still can.
        if not any("<" in p for p in rule.patterns):
            yield "(no slots)", None
        return
    if not samples.get(rule.id):
        yield "(no slots)", None
        return
    for sample in samples[rule.id]:
        yield sample["utterance"], sample["slots"] or None


def _dry_run(
    rules_dir: Path,
    samples: dict[str, list[dict[str, Any]]] | None,
    cockpit_registries: Mapping[str, Mapping[str, EffectorDef]],
    cockpit_polled: Mapping[str, PolledSet],
) -> list[Finding]:
    findings: list[Finding] = []
    reported: set[tuple[str, str]] = set()
    current: dict[str, str] = {}
    flown: dict[str, AircraftConfig] = {}

    def report(message: str) -> None:
        key = (current["rule"], message)
        if key not in reported:
            reported.add(key)
            findings.append(Finding(current["file"], current["rule"], message))

    def request_effector_write(
        name: str, value: str, _says: str | None
    ) -> dict[str, object]:
        aircraft = flown["aircraft"]
        effector = _registry_for(cockpit_registries, aircraft).get(name)
        if effector is None or value not in effector.values:
            report(f"effector.write({name!r}, {value!r}): {_effector_source(aircraft)}")
            return {"ok": False, "reason": "UNKNOWN_EFFECTOR"}
        return {"ok": True, "reason": None}

    for aircraft in _aircraft_cases():
        flown["aircraft"] = aircraft
        findings.extend(
            _dry_run_aircraft(
                rules_dir,
                samples,
                aircraft,
                request_effector_write,
                current,
                reported,
                cockpit_registries,
                cockpit_polled,
            )
        )
    return findings


def _dry_run_aircraft(
    rules_dir: Path,
    samples: dict[str, list[dict[str, Any]]] | None,
    aircraft: AircraftConfig,
    request_effector_write: Any,
    current: dict[str, str],
    reported: set[tuple[str, str]],
    cockpit_registries: Mapping[str, Mapping[str, EffectorDef]],
    cockpit_polled: Mapping[str, PolledSet],
) -> list[Finding]:
    findings: list[Finding] = []
    for label, state, axes_state, axes_authority, all_fail in _SCENARIOS:
        console = CrewConsole(store=ContactStore())
        console.aircraft_config = aircraft
        sandbox = RuleSandbox()
        ctx = ActionContext(
            console=console,
            request_effector_write=request_effector_write,
            wingman_command=_dry_wingman_command,
            wingman_view=lambda: ({"number": 2, "target": "dry"},),
            wingman_has_target=lambda _n, _cid, _now: True,
        )
        _bind_rule_cockpit_reads(ctx, cockpit_registries, cockpit_polled)
        namespaces = _failing_namespaces() if all_fail else ACTION_NAMESPACES
        rule_set = RuleSet.load(
            rules_dir, sandbox, namespaces, ctx, known_aircraft_types()
        )
        for rule in rule_set.rules.values():
            if not serves(rule.aircraft, aircraft.type_name):
                continue
            current["file"], current["rule"] = rule.file, rule.id
            for utterance, slots in _slot_sets(rule, samples):
                console.parked_flight_state = state
                console.flight_control_state = axes_state
                console.flight_authority_state = _authority_for(state, axes_authority)
                try:
                    lua_slots = sandbox.table_from(slots) if slots else sandbox.table()
                    with (
                        rule_set.handler_scope(),
                        sandbox.run_with_budget(RULE_DISPATCH_INSTRUCTION_BUDGET),
                    ):
                        rule.handler(lua_slots)
                except RuleUnable:
                    pass
                except Exception as exc:  # noqa: BLE001 -- report every failure
                    message = _first_line(exc)
                    if (rule.id, message) not in reported:
                        reported.add((rule.id, message))
                        findings.append(
                            Finding(
                                rule.file,
                                rule.id,
                                f'{message} (dry run: "{utterance}", {label}, '
                                f"{aircraft.type_name})",
                            )
                        )
    return findings


#: Who flies, as `flight_authority_state.fd_mode`, for the trigger dry
#: run -- the three states a rule can tell apart (`param.flying()` /
#: `param.flight_mode()`).
_WHO_FLIES: tuple[tuple[str, str], ...] = (
    ("player flies", "off"),
    ("Petrovich mode 1", "m1"),
    ("Petrovich mode 2", "m2"),
)
_PLAYER_SEATS: tuple[str, ...] = ("pilot", "operator")


def _dry_run_triggers(
    rules_dir: Path,
    cockpit_registries: Mapping[str, Mapping[str, EffectorDef]],
    cockpit_polled: Mapping[str, PolledSet],
) -> list[Finding]:
    findings: list[Finding] = []
    reported: set[tuple[str, str]] = set()
    flown: dict[str, AircraftConfig] = {}

    def validate_row(name: str, value: str) -> str | None:
        aircraft = flown["aircraft"]
        effector = _registry_for(cockpit_registries, aircraft).get(name)
        if effector is None:
            return f"unknown effector {name!r} ({aircraft.type_name})"
        if value not in effector.values:
            return f"effector {name!r} has no value {value!r}"
        return None

    def request_table(
        specs: list[TableRowSpec], step: float | None, label: str
    ) -> str | None:
        rows: list[Row] = [
            WaitRow(wait_s=spec) if isinstance(spec, float) else SwitchRow(*spec)
            for spec in specs
        ]
        try:
            make_effector_table(
                rows, step, label, _registry_for(cockpit_registries, flown["aircraft"])
            )
        except ValueError as exc:
            return f"effector.execute: {exc}"
        return None

    current: dict[str, str] = {}

    def request_effector_write(
        name: str, value: str, _says: str | None
    ) -> dict[str, object]:
        why = validate_row(name, value)
        if why is not None:
            message = f"effector.write({name!r}, {value!r}): {why}"
            key = (current["where"], message)
            if key not in reported:
                reported.add(key)
                findings.append(
                    Finding(current["file"], None, f"{current['where']}: {message}")
                )
            return {"ok": False, "reason": "UNKNOWN_EFFECTOR"}
        return {"ok": True, "reason": None}

    console = CrewConsole(store=ContactStore())
    sandbox = RuleSandbox()
    ctx = ActionContext(
        console=console,
        request_effector_write=request_effector_write,
        validate_effector_row=validate_row,
        request_effector_table=request_table,
        wingman_command=_dry_wingman_command,
        wingman_view=lambda: ({"number": 2, "target": "dry"},),
        wingman_has_target=lambda _n, _cid, _now: True,
    )
    _bind_rule_cockpit_reads(ctx, cockpit_registries, cockpit_polled)
    rule_set = RuleSet.load(
        rules_dir, sandbox, ACTION_NAMESPACES, ctx, known_aircraft_types()
    )
    cases = [
        (aircraft, binding)
        for aircraft in _aircraft_cases()
        for binding in rule_set.trigger_handlers
        if serves(binding.aircraft, aircraft.type_name)
    ]
    for aircraft, binding in cases:
        flown["aircraft"] = aircraft
        console.aircraft_config = aircraft
        current["file"] = binding.file
        current["where"] = f"trigger {binding.trigger!r}"
        if binding.role == "wingman":
            ctx.wingman_scope.begin(2, lost=binding.trigger == WINGMAN_LOST)
            try:
                with (
                    rule_set.handler_scope(),
                    sandbox.run_with_budget(RULE_DISPATCH_INSTRUCTION_BUDGET),
                ):
                    binding.handler()
            except RuleUnable:
                pass
            except Exception as exc:  # noqa: BLE001 -- report every failure
                message = _first_line(exc)
                if (current["where"], message) not in reported:
                    reported.add((current["where"], message))
                    findings.append(
                        Finding(
                            binding.file,
                            None,
                            f"trigger {binding.trigger!r}: {message} "
                            f"(dry run: wingman 2, {aircraft.type_name})",
                        )
                    )
            finally:
                ctx.wingman_scope.end()
            continue
        for seat in _PLAYER_SEATS:
            for flies_label, fd_mode in _WHO_FLIES:
                for role in ("pilot", "copilot"):
                    if binding.role not in ("any", role):
                        continue
                    console.parked_flight_state = ParkedFlightState(
                        player_seat=seat  # type: ignore[arg-type]
                    )
                    console.flight_authority_state = FlightAuthorityState(
                        fd_mode=fd_mode
                    )
                    try:
                        with (
                            rule_set.handler_scope(),
                            sandbox.run_with_budget(RULE_DISPATCH_INSTRUCTION_BUDGET),
                        ):
                            if binding.trigger == FIRING_EVENTS_TRIGGER:
                                binding.handler(
                                    firing_events_table(
                                        sandbox,
                                        [
                                            {
                                                "initiator": 1,
                                                "initiator_class": "AAA",
                                                "initiator_position": {"x": 0, "y": 0},
                                                "target": 2,
                                                "target_class": "aircraft",
                                                "target_position": {"x": 10, "y": 20},
                                                "start_time": 1,
                                                "end_time": 2,
                                                "weapon": "sample",
                                                "hit": True,
                                            }
                                        ],
                                    )
                                )
                            else:
                                binding.handler()
                    except RuleUnable:
                        pass
                    except Exception as exc:  # noqa: BLE001 -- report every failure
                        message = _first_line(exc)
                        key = (current["where"], message)
                        if key not in reported:
                            reported.add(key)
                            findings.append(
                                Finding(
                                    binding.file,
                                    None,
                                    f"trigger {binding.trigger!r}: {message} "
                                    f"(dry run: player in the {seat} seat, "
                                    f"{flies_label}, Petrovich {role}, "
                                    f"{aircraft.type_name})",
                                )
                            )
    return findings


def check(rules_dir: Path, adapter_python: Path) -> tuple[list[Finding], list[str]]:
    sandbox = RuleSandbox()
    ctx = ActionContext(console=CrewConsole(store=ContactStore()))
    rule_set = RuleSet.load(
        rules_dir, sandbox, ACTION_NAMESPACES, ctx, known_aircraft_types()
    )
    findings = [
        Finding(failure.file, failure.rule_id, failure.reason)
        for failure in rule_set.failures
    ]
    warnings: list[str] = []
    wording, samples, warning = _check_wording(rule_set, adapter_python)
    findings.extend(wording)
    if warning is not None:
        warnings.append(warning)
        warnings.append("rules with slots were not dry-run (no sample values)")
    cockpit_registries, _, cockpit_polled = _load_effector_config()
    findings.extend(_dry_run(rules_dir, samples, cockpit_registries, cockpit_polled))
    findings.extend(_dry_run_triggers(rules_dir, cockpit_registries, cockpit_polled))
    return findings, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "rules_dir",
        nargs="?",
        type=Path,
        default=DEFAULT_RULES_DIR,
        help="directory of *.lua rule files (default: config/rules)",
    )
    parser.add_argument(
        "--adapter-python",
        type=Path,
        default=_ADAPTER_PYTHON,
        help="audio-adapter's Python, for the wording check",
    )
    parser.add_argument(
        "--dump-rules",
        type=Path,
        metavar="FILE",
        help=(
            "write the loaded rules as PUT /rules JSON to FILE, for "
            "audio-adapter's tools and tests (its fixture: "
            "audio-adapter/tests/fixtures/shipped_rules.json)"
        ),
    )
    args = parser.parse_args(argv)
    if not args.rules_dir.is_dir():
        print(f"{args.rules_dir}: not a directory", file=sys.stderr)
        return 1
    files = sorted(p.name for p in args.rules_dir.glob("*.lua"))
    findings, warnings = check(args.rules_dir, args.adapter_python)
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    for finding in findings:
        print(finding.render())
    if findings:
        print(f"{len(findings)} problem(s) in {len(files)} rule file(s)")
        return 1
    print(f"ok: {len(files)} rule file(s) checked")
    if args.dump_rules is not None:
        args.dump_rules.write_text(dump_rules(args.rules_dir))
        print(f"rules written to {args.dump_rules}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
