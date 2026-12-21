"""Patterns mirrored from the shipped cancel, launch, look, where-is-it and
mark-target rules (`body-layer/config/rules/`) for adapter tests."""

from rule_patterns import CompiledPattern, CompiledRule, parse_pattern

PORTED_PATTERNS: dict[str, tuple[str, ...]] = {
    "cancel_task": ("cancel task", "cancel"),
    "cancel_scan": ("cancel scan", "stop scan", "stop scanning"),
    "cancel_watch": (
        "cancel watch",
        "stop watch",
        "stop watching",
        "cancel follow",
        "stop following",
    ),
    "launch": ("launch",),
    "point": (
        "look <where:point_filters>",
        "sight <where:point_filters>",
        "what <where:point_filters>",
    ),
    "where_is_it": ("where is target", "where is <filters:referent_filters>"),
    "mark_target": (
        "mark target",
        "remember target",
        "mark <filters:referent_filters>",
    ),
}
PORTED = tuple(
    CompiledRule(
        key, tuple(CompiledPattern(text, parse_pattern(text)) for text in patterns)
    )
    for key, patterns in PORTED_PATTERNS.items()
)
