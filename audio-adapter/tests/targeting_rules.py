"""Patterns mirrored from the shipped targeting rules for adapter tests."""

from rule_patterns import CompiledPattern, CompiledRule, parse_pattern
from vocabulary import PHRASES

TARGETING_PATTERNS = {
    key: PHRASES[key]
    for key in (
        "watch_nearest",
        "watch_nearest_air_defence",
        "drop_target",
        "disengage",
    )
}
TARGETING_PATTERNS.update(
    {
        "follow": (
            "follow",
            "follow <filters:follow_filters>",
            "watch <filters:watch_filters>",
        ),
        "select_target": (
            "select target <filters:target_filters>",
            "set target <filters:target_filters>",
            "target <filters:target_filters>",
            "target boresight",
            "set target boresight",
            "select target boresight",
        ),
        "choose_group": ("group <option:group_option>",),
        "set_identification": ("set <filters:identification_filters>",),
        "step": ("step <filters:step_filters>",),
        "engage": (
            "engage",
            "engage target",
            "engage <filters:engage_filters>",
            "engage boresight",
            "engage boresight [with] <weapon:guns|rockets|missiles>",
        ),
    }
)
TARGETING = tuple(
    CompiledRule(
        key, tuple(CompiledPattern(text, parse_pattern(text)) for text in patterns)
    )
    for key, patterns in TARGETING_PATTERNS.items()
)
