"""The targeted second whisper pass (`[[BL-B175]]` C, `plans/bl-b175-whisper-vocabulary/plan.md`
Stage 3).

The first pass is prompted with the whole vocabulary minus the spelling alphabet. When its result
names a command whose letters or numbers are what matter, the same clip is decoded again with a
short prompt: that command's own fixed words plus only the alphabet or digit words its values are
spoken in. Three triggers, read off pass 1's `MatchResult`:

- **T1 `letters`** -- a rule with a letter slot matched. Letters always get the second pass.
- **T2 `missing`** -- a partial match whose missing value is a letter or a number slot.
- **T3 `pick`** -- nothing resolved, and the best step-4 candidate is a rule with a letter slot
  (the fixed words broke, so the letters likely did too).

Pass 2 is used only when it matches **the same rule completely** (`choose`); otherwise pass 1's
result goes out unchanged, so a second pass can cost latency but never a worse command.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal

import vocabulary
from command_matcher import MatchResult
from rule_patterns import (
    NAMED_WORD_SETS,
    CompiledRule,
    Element,
    OptionalElement,
    SlotElement,
    WordSetElement,
    _is_irsa,
    has_letter_slot,
    rule_words,
)

Trigger = Literal["letters", "missing", "pick"]
SlotKind = Literal["letter", "number"]

#: The words a number slot is spoken in. Composed number words ("thirty")
#: stay out, as in the first pass (user, 2026-11-17, `rule_words` docstring).
_DIGIT_WORDS: Final[tuple[str, ...]] = (
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    # Radio "nine", primed like the first pass does (user, 2026-12-17, `vocabulary.RADIO_DIGIT_WORDS`).
    "niner",
)

#: `snail_digits` values are spoken with "dash" between groups ("five dash one dash six").
_SNAIL_DIGITS: Final[str] = "snail_digits"


@dataclass(frozen=True)
class SecondPass:
    """Why pass 2 runs (`trigger`), for which rule, and which kind of value it is after."""

    trigger: Trigger
    rule: CompiledRule
    kind: SlotKind


def _slot_kinds(elements: Sequence[Element]) -> dict[str, SlotKind | None]:
    """Each value element's name -> `letter` (an IRSA word set), `number` (a typed slot) or
    `None` (an inline word set such as `<d:left|right>`, which pass 2 cannot help)."""
    kinds: dict[str, SlotKind | None] = {}
    for element in elements:
        if isinstance(element, SlotElement):
            kinds[element.name] = "number"
        elif isinstance(element, WordSetElement):
            kinds[element.name] = "letter" if _is_irsa(element) else None
        elif isinstance(element, OptionalElement):
            kinds.update(_slot_kinds(element.elements))
    return kinds


def _missing_kind(rule: CompiledRule, missing: Sequence[object]) -> SlotKind | None:
    kinds: dict[str, SlotKind | None] = {}
    for pattern in rule.patterns:
        kinds.update(_slot_kinds(pattern.elements))
    found = {kinds.get(name) for name in missing if isinstance(name, str)}
    if "letter" in found:
        return "letter"
    if "number" in found:
        return "number"
    return None


def plan_second_pass(
    first: MatchResult, rules: Sequence[CompiledRule]
) -> SecondPass | None:
    """Whether pass 1's result calls for a targeted pass 2, and for what. `None` for a
    clip addressed to Petrovich by name (the brain's), a legacy phrase token, a bare word, a
    complete match without letters, or a tie."""
    if first.addressed or first.ambiguous:
        return None
    by_id = {rule.id: rule for rule in rules}
    if first.token is not None:
        rule = by_id.get(first.token)
        if rule is not None and has_letter_slot(rule):
            return SecondPass("letters", rule, "letter")
        return None
    if first.partial is not None:
        rule = by_id.get(str(first.partial.get("rule")))
        missing = first.partial.get("missing")
        if rule is None or not isinstance(missing, list):
            return None
        kind = _missing_kind(rule, missing)
        return SecondPass("missing", rule, kind) if kind is not None else None
    if first.pick_candidates:
        rule = by_id.get(str(first.pick_candidates[0].get("token")))
        if rule is not None and has_letter_slot(rule):
            return SecondPass("pick", rule, "letter")
    return None


def targeted_prompt(rule: CompiledRule) -> str:
    """The framing sentence, `rule`'s own fixed words, then the words its values are spoken
    in: the spelling alphabet for a letter slot, digit words for a number slot (both, for a rule
    with both). Nothing else, so whisper is primed for this one command's values."""
    kinds: dict[str, SlotKind | None] = {}
    snail = False
    for pattern in rule.patterns:
        kinds.update(_slot_kinds(pattern.elements))
        snail = snail or _uses_type(pattern.elements, _SNAIL_DIGITS)
    words = list(dict.fromkeys(rule_words(rule, letters=False)))
    if "letter" in kinds.values():
        words += [w for w, _ in NAMED_WORD_SETS["irsa"]]
    if "number" in kinds.values():
        words += list(_DIGIT_WORDS)
        if snail:
            words.append("dash")
    words = list(dict.fromkeys(words))
    shown = [vocabulary._PROMPT_DISPLAY_FORMS.get(w, w) for w in words]
    return f"{vocabulary._PROMPT_FRAMING} {' '.join(shown)}."


def _uses_type(elements: Sequence[Element], type_name: str) -> bool:
    for element in elements:
        if isinstance(element, SlotElement) and element.type_name == type_name:
            return True
        if isinstance(element, OptionalElement) and _uses_type(
            element.elements, type_name
        ):
            return True
    return False


def choose(
    first: MatchResult, second: MatchResult, plan: SecondPass
) -> tuple[MatchResult, bool]:
    """Pass 2's result when it matched `plan.rule` completely and unambiguously, else pass 1's.
    The bool says whether pass 2 was used."""
    if second.token == plan.rule.id and not second.ambiguous and second.partial is None:
        return second, True
    return first, False
