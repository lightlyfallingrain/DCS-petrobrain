"""The shipped rules for adapter tests: `fixtures/shipped_rules.json`, the
`PUT /rules` list body-layer's `tools/check_rules.py --dump-rules` writes
(body-layer's checks fail when it is stale). Named selections keep each
test to the rules it is about."""

import json
from pathlib import Path

from rule_patterns import (
    TARGETING_RULE_IDS,
    CompiledPattern,
    CompiledRule,
    parse_pattern,
)

_FIXTURE = Path(__file__).parent / "fixtures" / "shipped_rules.json"

SHIPPED_PATTERNS: dict[str, tuple[str, ...]] = {
    rule["id"]: tuple(rule["patterns"]) for rule in json.loads(_FIXTURE.read_text())
}


def _compile(ids: list[str]) -> tuple[CompiledRule, ...]:
    return tuple(
        CompiledRule(
            id=rule_id,
            patterns=tuple(
                CompiledPattern(p, parse_pattern(p)) for p in SHIPPED_PATTERNS[rule_id]
            ),
        )
        for rule_id in ids
    )


#: Every shipped rule.
SHIPPED = _compile(list(SHIPPED_PATTERNS))

DIRECTION_PATTERNS = {
    k: v
    for k, v in SHIPPED_PATTERNS.items()
    if k.startswith(("scan_clock_", "scan_bearing_", "report_bearing_"))
    or k in ("scan_boresight", "report_all", "report")
}
DIRECTIONS = _compile(list(DIRECTION_PATTERNS))

TARGETING_PATTERNS = {
    k: v for k, v in SHIPPED_PATTERNS.items() if k in TARGETING_RULE_IDS
}
TARGETING = _compile(list(TARGETING_PATTERNS))

#: The cancel, launch, look, where-is-it and mark-target rules.
PORTED = _compile(
    [
        "cancel_task",
        "cancel_scan",
        "cancel_watch",
        "launch",
        "point",
        "where_is_it",
        "mark_target",
    ]
)
