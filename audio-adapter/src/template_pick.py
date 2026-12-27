"""Step 4 candidates (`plans/bl-b174-brain-template-pick/plan.md`).

When steps 1-3 leave a clip unplaced, this module offers a short list of
command templates for the brain's small model to choose from. Each
candidate is one line of text for the model plus the token, the values
step 1 already read, and -- when a value was not heard -- the same
partial payload a step-3 partial carries, so body-layer can ask "say again
<part>" instead of acting on a value nobody said (plan D3/D8, user answer
2).

Two sources, one list: every enabled rule pattern laid over the transcript
(`rule_patterns.align_pattern` with every fixed word allowed to miss), and
the sound templates built from the rules (`command_matcher.rank_sound_candidates`
without its anchor requirement). The two scores are not comparable, so
each source fills up to half the list before the rest is filled by score
(D4).

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Final

from command_matcher import (
    _HOUR,
    SlotValue,
    _boresight_word_heard,
    _sound_templates,
    _sound_words,
    rank_sound_candidates,
)
from rule_patterns import (
    FLAT_TAIL_SLOT_TYPES,
    REPAIR_WORD_FLOOR,
    TARGETING_RULE_IDS,
    Alignment,
    CompiledRule,
    Element,
    LiteralElement,
    OptionalElement,
    SlotElement,
    WordSetElement,
    _is_irsa,
    _literal_ratio,
    _opening_missing,
    _partial_payload,
    align_pattern,
)

# Matching constants: no tuning loader in audio-adapter (root `CLAUDE.md`,
# "Behaviour-affecting constants"). Each changes what Petrovich is offered,
# so each would want the mechanism if this subproject grows one.

#: At most this many lines go to the model (D4). First cut.
MAX_CANDIDATES: Final[int] = 8

#: A rule candidate needs at least this share of its command heard (fixed
#: words by their match ratio, values read counting 1). First cut, set on
#: the December say-again corpus (`implementation.md`).
RULE_FLOOR: Final[float] = 0.34

#: A phrase candidate needs at least this un-anchored sound score. First
#: cut, same corpus.
PHRASE_FLOOR: Final[float] = 0.34

#: A one-word clip needs this sound score for a phrase: un-anchored, a
#: lone word sounds 0.6-0.7 like many two-word phrases ("save" 0.67 like
#: "say again", "hit" 0.61). Set on the sound scale against the noise
#: tests.
ONE_WORD_PHRASE_FLOOR: Final[float] = 0.7

#: Short crew commands a one-word clip offers only at the one-word phrase
#: floor, without changing one-word recovery for other rules (including
#: flight commands).
_SHORT_CREW_RULES: Final = frozenset(
    {
        "radio_check",
        "greeting",
        "stop_talking",
        "silence",
        "observ_on",
        "observ_off",
        "weapons_armed",
        "weapons_safe",
    }
)

#: Clips longer than this are not offered to the model: no command is this
#: long, and alignment cost grows with every word.
MAX_WORDS: Final[int] = 12

#: Handing the aircraft over is never a guess (user answer 3:
#: a lone "you" or "have controls" without I/you is "say again").
EXCLUDED_TOKENS: Final[frozenset[str]] = frozenset(
    {"you_have_controls", "i_have_controls"}
)

#: Words a typed value takes when spoken, for the length window (D4).
_VALUE_WORDS: Final[dict[str, int]] = {
    "angle": 2,
    "heading": 3,
    "oclock": 2,
    "quantity": 2,
    "speed_target": 2,
    "distance": 3,
    "snail_digits": 3,
}

_HOUR_WORDS: Final[dict[int, str]] = {
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
    9: "nine",
    10: "ten",
    11: "eleven",
    12: "twelve",
}


@dataclass(frozen=True)
class PickCandidate:
    """One line the model may choose. `partial` is set when a value was not
    heard; then `slots` holds only what was."""

    line: str
    token: str
    slots: Mapping[str, SlotValue]
    partial: Mapping[str, object] | None
    score: float
    source: str

    def to_wire(self, candidate_id: str) -> dict[str, object]:
        row: dict[str, object] = {
            "id": candidate_id,
            "line": self.line,
            "token": self.token,
            "slots": dict(self.slots),
        }
        if self.partial is not None:
            row["partial"] = dict(self.partial)
        return row


def _in_window(template_words: int, heard_words: int) -> bool:
    return abs(template_words - heard_words) <= max(2, heard_words // 2)


def _expected_words(elements: Sequence[Element]) -> int:
    count = 0
    for element in elements:
        if isinstance(element, SlotElement):
            count += _VALUE_WORDS.get(element.type_name, 1)
        elif isinstance(element, OptionalElement):
            continue
        else:
            count += 1
    return count


def _render_value(element: SlotElement | WordSetElement, value: object) -> str:
    if isinstance(element, WordSetElement):
        if _is_irsa(element) and element.values is not None and value in element.values:
            return element.words[element.values.index(str(value))]
        return str(value)
    if element.type_name == "oclock" and isinstance(value, int):
        return f"{_HOUR_WORDS.get(value, str(value))} o'clock"
    if element.type_name == "distance" and isinstance(value, int):
        return f"{value} metres"
    if isinstance(value, dict):
        return str(value.get("value", value.get("kind", "")))
    return str(value)


def _render(found: Alignment) -> str:
    parts: list[str] = []
    for element in found.elements:
        if isinstance(element, LiteralElement):
            parts.append(element.word)
        elif isinstance(element, (SlotElement, WordSetElement)):
            if (
                isinstance(element, SlotElement)
                and element.type_name in FLAT_TAIL_SLOT_TYPES
                and element.name not in found.missing
            ):
                for key in (
                    "identification",
                    "descriptor",
                    "clock",
                    "relative",
                    "sector",
                    "band",
                    "range_km",
                    "mark_sector",
                    "mark",
                    "weapon",
                    "count",
                    "direction",
                    "referent",
                ):
                    if key in found.slots:
                        value = found.slots[key]
                        parts.append(
                            f"{value} o'clock"
                            if key == "clock"
                            else "it"
                            if key == "referent"
                            else str(value)
                        )
            elif element.name in found.slots:
                parts.append(_render_value(element, found.slots[element.name]))
            else:
                parts.append(f"<{element.name.replace('_', ' ')}>")
    return " ".join(parts)


def _rule_score(found: Alignment) -> float:
    """Share of the command heard: fixed words and word-set values by their
    ratio, typed values read counting 1, anything missed 0."""
    # `found.ratio` is the mean over one entry per fixed word (heard or
    # missed) and one per word-set value heard; a missing word set adds none.
    literals = sum(1 for e in found.elements if isinstance(e, LiteralElement))
    word_sets = [e for e in found.elements if isinstance(e, WordSetElement)]
    sets_heard = sum(1 for e in word_sets if e.name in found.slots)
    typed = [e for e in found.elements if isinstance(e, SlotElement)]
    typed_heard = sum(1 for e in typed if e.name not in found.missing)
    total = literals + len(word_sets) + len(typed)
    if total == 0:
        return 0.0
    return (found.ratio * (literals + sets_heard) + typed_heard) / total


def _rule_candidates(
    rules: Sequence[CompiledRule], words: list[str]
) -> list[PickCandidate]:
    out: list[PickCandidate] = []
    for rule in rules:
        # Clock hours must come from the sound family's hour resolver.
        if (
            rule.id in EXCLUDED_TOKENS
            or rule.id.startswith("scan_clock_")
            or rule.id == "scan_boresight"
        ):
            continue
        best: tuple[float, Alignment] | None = None
        for pattern in rule.patterns:
            if rule.id in TARGETING_RULE_IDS:
                opening = pattern.elements[0]
                if (
                    not isinstance(opening, LiteralElement)
                    or (_literal_ratio(words[0], opening.word) or 0) < REPAIR_WORD_FLOOR
                ):
                    continue
            literals = sum(1 for e in pattern.elements if isinstance(e, LiteralElement))
            found = align_pattern(
                pattern.elements,
                words,
                max_misses=max(literals, 1),
                allow_missing=True,
            )
            if found is None or (rule.id in TARGETING_RULE_IDS and found.missing):
                continue
            if not _in_window(_expected_words(found.elements), len(words)):
                continue
            score = _rule_score(found)
            # A complete literal or closed-word phrase needs the same
            # one-word protection after migration. Keep slot questions
            # available when the pilot has only supplied the command.
            if (
                len(words) == 1
                and rule.id in _SHORT_CREW_RULES
                and (not found.missing or _opening_missing(found))
                and score < ONE_WORD_PHRASE_FLOOR
            ):
                continue
            if best is None or score > best[0]:
                best = (score, found)
        if best is None or best[0] < RULE_FLOOR:
            continue
        score, found = best
        variants = _opening_variants(found)
        for variant in variants:
            slots: dict[str, SlotValue] = {
                k: v
                for k, v in variant.slots.items()
                if isinstance(v, (int, str, dict))
            }
            out.append(
                PickCandidate(
                    line=_render(variant),
                    token=rule.id,
                    slots=slots,
                    partial=_partial_payload(rule, variant)
                    if variant.missing
                    else None,
                    score=score,
                    source="rule",
                )
            )
    return out


def _opening_variants(found: Alignment) -> list[Alignment]:
    """An unheard *opening* word set is the command word itself ("<verb:
    turn|fly> heading ..." heard as "heading one two zero"): offer one line
    per alternative, so the model chooses the command as a whole. Asking
    "say again verb" helps nobody (`rule_patterns._opening_missing`). Any
    other unheard value stays missing and is asked for. An opening typed
    value or IRSA letter is never filled (user answer 2): no candidate."""
    if not (found.missing and _opening_missing(found)):
        return [found]
    first = found.elements[0]
    if not isinstance(first, WordSetElement) or _is_irsa(first):
        return []
    variants: list[Alignment] = []
    for word in first.words:
        missing = tuple(m for m in found.missing if m != first.name)
        variants.append(
            replace(
                found,
                slots={**found.slots, first.name: first.value_of(word)},
                missing=missing,
            )
        )
    return variants


def _phrase_candidates(
    words: list[str], rules: Sequence[CompiledRule]
) -> list[PickCandidate]:
    out: list[PickCandidate] = []
    seen: set[str] = set()
    templates = _sound_templates(rules)
    floor = ONE_WORD_PHRASE_FLOOR if len(words) == 1 else PHRASE_FLOOR
    for ranked in rank_sound_candidates(words, rules, require_anchor=False):
        if ranked.score < floor:
            break
        if not _in_window(len(ranked.template), len(words)):
            continue
        family = templates[ranked.template]
        token = ranked.token
        if token is None:
            # A clock family whose hour was not heard: offered with the hour
            # as the missing part, the same partial step 3b builds.
            token = next(iter(family.values()))
            partial: dict[str, object] | None = {
                "rule": token,
                "holdable": False,
                "missing": ["clock"],
                "held": {},
                "label": "clock",
                "lead": [],
                "garbled": [],
            }
            hour_text = "<hour>"
        else:
            partial = None
            hour = next((h for h, t in family.items() if t == token), None)
            hour_text = _HOUR_WORDS.get(hour, "") if hour is not None else ""
        if token in EXCLUDED_TOKENS or token in seen:
            continue
        # `[[BL-B172]]` D4: "engage boresight" is exact-verb-only and
        # never a guess -- the brain pick must not offer it even when
        # the clip sounds like it (the token itself stays offerable
        # for ordinary engage phrasings).
        if ranked.template == ("engage", "boresight"):
            continue
        seen.add(token)
        line = " ".join(hour_text if w == _HOUR else w for w in ranked.template)
        out.append(
            PickCandidate(
                line=line,
                token=token,
                slots={},
                partial=partial,
                score=ranked.score,
                source="phrase",
            )
        )
    return out


def build_candidates(
    text: str, rules: Sequence[CompiledRule] = ()
) -> tuple[PickCandidate, ...]:
    """Up to `MAX_CANDIDATES`, best first: half from each source, then the
    rest by score. Empty for an empty or over-long clip."""
    words = _sound_words(text)
    if not words or len(words) > MAX_WORDS or _boresight_word_heard(words):
        return ()
    by_rule = sorted(_rule_candidates(rules, words), key=lambda c: -c.score)
    by_phrase = _phrase_candidates(words, tuple(rules))
    half = MAX_CANDIDATES // 2
    chosen = by_rule[:half] + by_phrase[:half]
    rest = sorted(by_rule[half:] + by_phrase[half:], key=lambda c: -c.score)
    chosen += rest[: MAX_CANDIDATES - len(chosen)]
    chosen.sort(key=lambda c: -c.score)
    lines: set[str] = set()
    unique: list[PickCandidate] = []
    for candidate in chosen:
        if candidate.line not in lines:
            lines.add(candidate.line)
            unique.append(candidate)
    return tuple(unique)


def to_wire(candidates: Sequence[PickCandidate]) -> tuple[dict[str, object], ...]:
    """Ids are positional ("c1".. in best-first order), fixed per clip."""
    return tuple(c.to_wire(f"c{k}") for k, c in enumerate(candidates, start=1))
