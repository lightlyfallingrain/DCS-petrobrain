from functools import cache

from belief.aircraft_config import load_aircraft_config
from belief.crew_console import CrewConsole
from belief.effector_registry import EffectorDef, PolledSet, aircraft_dir_name


@cache
def _cockpit_config() -> tuple[dict[str, dict[str, EffectorDef]], dict[str, PolledSet]]:
    from belief.effector_registry import load_polled_config, load_registries_by_aircraft
    from rules.loader import DEFAULT_RULES_DIR

    registries = {
        name: registry for name, (registry, _) in load_registries_by_aircraft().items()
    }
    polled = {
        name: load_polled_config(
            DEFAULT_RULES_DIR / name / "polled.toml", registry, {}
        )[0]
        for name, registry in registries.items()
    }
    return registries, polled


def install_rules(
    console: CrewConsole,
    *,
    aircraft_type: str | None = None,
    guidance_ready: bool | None = None,
) -> None:
    from body import _bind_rule_cockpit_reads
    from rules.actions import ACTION_NAMESPACES, ActionContext
    from rules.engine import RuleSet, run_rule
    from rules.loader import DEFAULT_RULES_DIR
    from rules.sandbox import RuleSandbox

    if aircraft_type is not None:
        console.aircraft_config = load_aircraft_config(aircraft_type)
    registries, polled_by_aircraft = _cockpit_config()
    if guidance_ready is not None:
        aircraft = console.aircraft_config
        assert aircraft is not None
        polled = polled_by_aircraft[aircraft_dir_name(aircraft.type_name)]
        ready_arg = polled.indicators["ready_lamp"].arg
        console.cockpit_readback = console.cockpit_readback.update(
            aircraft, polled.args, {str(ready_arg): float(guidance_ready)}
        )

    sandbox = RuleSandbox()
    ctx = ActionContext(console=console, now_sim=lambda: 0.0)
    _bind_rule_cockpit_reads(ctx, registries, polled_by_aircraft)
    rules = RuleSet.load(DEFAULT_RULES_DIR, sandbox, ACTION_NAMESPACES, ctx)

    def run(token: str, slots: dict[str, int | str] | None) -> tuple[list[str], bool]:
        config = console.aircraft_config
        outcome = run_rule(
            rules, token, slots, sandbox, config.type_name if config else None
        )
        return outcome.lines, outcome.error

    console.rule_runner = run
    console.set_enabled_rule_ids(
        frozenset(rules.rules),
        {rule.id: rule.category for rule in rules.rules.values()},
        {rule.id: rule.patterns for rule in rules.rules.values()},
    )
