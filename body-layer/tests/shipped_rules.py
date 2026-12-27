from belief.crew_console import CrewConsole


def install_rules(console: CrewConsole) -> None:
    from rules.actions import ACTION_NAMESPACES, ActionContext
    from rules.engine import RuleSet, run_rule
    from rules.loader import DEFAULT_RULES_DIR
    from rules.sandbox import RuleSandbox

    sandbox = RuleSandbox()
    ctx = ActionContext(console=console, now_sim=lambda: 0.0)
    rules = RuleSet.load(DEFAULT_RULES_DIR, sandbox, ACTION_NAMESPACES, ctx)

    def run(token: str, slots: dict[str, int | str] | None) -> tuple[list[str], bool]:
        outcome = run_rule(rules, token, slots, sandbox)
        return outcome.lines, outcome.error

    console.rule_runner = run
    console.set_enabled_rule_ids(
        frozenset(rules.rules),
        {rule.id: rule.category for rule in rules.rules.values()},
        {rule.id: rule.patterns for rule in rules.rules.values()},
    )
