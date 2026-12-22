"""The words the matcher can expect, for the pronunciation subset.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; Petrovich is a simulated crew member.

`tools/cut_pronunciations.py` cuts `pronunciations.txt` for exactly these;
`test_phonetics.py` fails when one is in neither the subset nor its
`# absent:` line.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from rule_patterns import NAMED_WORD_SETS, _words_in, parse_pattern
from vocabulary import (
    _CLOCK_WORD_TO_HOUR,
    _NUMBER_WORDS_NOT_DIGITS,
    FILLER_WORDS,
    recognised_words,
)


def expected_words(rules: Iterable[Mapping[str, object]]) -> frozenset[str]:
    """Every word of the rules dump (`PUT /rules` body), the routing and
    slot words, filler words, number and clock words and every named word set."""
    words: set[str] = set(recognised_words())
    words |= _NUMBER_WORDS_NOT_DIGITS
    words |= FILLER_WORDS
    words |= set(_CLOCK_WORD_TO_HOUR)
    for named in NAMED_WORD_SETS.values():
        words |= {w for w, _ in named}
    for rule in rules:
        patterns = rule["patterns"]
        assert isinstance(patterns, list)
        for pattern in patterns:
            words |= set(_words_in(parse_pattern(str(pattern))))
    return frozenset(
        part for word in words for part in re.findall(r"[a-z]+", word.lower())
    )
