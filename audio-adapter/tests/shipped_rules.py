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

_RULES = json.loads(_FIXTURE.read_text())

#: The intercom (Petrovich) rules; the radio's are `RADIO_PATTERNS`.
SHIPPED_PATTERNS: dict[str, tuple[str, ...]] = {
    rule["id"]: tuple(rule["patterns"])
    for rule in _RULES
    if rule.get("channel", "ics") == "ics"
}
#: The radio (wingman) rules (`[[WB-4]]`).
RADIO_PATTERNS: dict[str, tuple[str, ...]] = {
    rule["id"]: tuple(rule["patterns"])
    for rule in _RULES
    if rule.get("channel", "ics") == "radio"
}


def _compile(
    ids: list[str], patterns: dict[str, tuple[str, ...]] = SHIPPED_PATTERNS
) -> tuple[CompiledRule, ...]:
    return tuple(
        CompiledRule(
            id=rule_id,
            patterns=tuple(
                CompiledPattern(p, parse_pattern(p)) for p in patterns[rule_id]
            ),
        )
        for rule_id in ids
    )


#: Every shipped intercom rule.
SHIPPED = _compile(list(SHIPPED_PATTERNS))
#: Every shipped radio rule.
RADIO = _compile(list(RADIO_PATTERNS), RADIO_PATTERNS)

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
