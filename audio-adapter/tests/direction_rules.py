"""Patterns mirrored from the shipped scans and reports for adapter-only tests."""

from rule_patterns import CompiledPattern, CompiledRule, parse_pattern
from vocabulary import PHRASES

DIRECTION_PATTERNS = {
    k: v
    for k, v in PHRASES.items()
    if k.startswith(("scan_clock_", "scan_bearing_"))
    or k in ("scan_boresight", "report_all")
}
DIRECTION_PATTERNS.update(
    {
        "scan_bearing_deg": ("scan bearing <bearing_degrees:bearing>",),
        "report_bearing_deg": ("report bearing <bearing_degrees:bearing>",),
        "report": (
            "report <filters:report_filters>",
            "describe <filters:report_filters>",
        ),
    }
)
DIRECTIONS = tuple(
    CompiledRule(id=k, patterns=tuple(CompiledPattern(p, parse_pattern(p)) for p in v))
    for k, v in DIRECTION_PATTERNS.items()
)
