"""Pattern grammar v1 and the typed slot-type registry for rule files
(`plans/speech-rules/plan.md` D7) -- the adapter-side half of the speech
rules: body-layer loads `*.lua` and pushes `(id, patterns)` pairs here over
`PUT /rules` (D21/D25); this module parses, compiles, matches, and runs
the load-time collision check (D9) over them. Handlers run only in
body-layer -- nothing here ever executes Lua.

**Grammar** (D7): a pattern is a sequence of elements, each either

- a bare literal word the pilot must say,
- `[ ... ]`, an optional group that may itself contain literals and/or
  slots (not nested optionals -- no shipped rule needs that),
- `<name:type>`, a slot of a type in `SLOT_TYPES` below,
- `<name:w1|w2>`, a word-set slot -- a **directive** from a small,
  closed set of alternatives ("left"/"right", a scan direction); the
  resolved value is whichever alternative was actually meant, not
  necessarily the exact word heard (see E12 below).
- `<name:SET>`, a named word set from `NAMED_WORD_SETS` (e.g. `IRSA`, the
  spelling alphabet) -- a word-set slot whose value is mapped ("alpha" ->
  "A") rather than the word itself.

**Matching**: a rule matches a transcript only on **full consumption** --
every element must consume its words and nothing may be left over.
`LiteralElement` and `WordSetElement` both accept the heard word on exact
equality, or (D13 and E12) on a `_WORD_REPAIR_FLOOR`-or-better character
ratio -- the same per-word repair floor the legacy matcher's own
`_phrase_match_ratio` uses, not a second hand-tuned number
(`vocabulary._WORD_REPAIR_FLOOR`, declared there so both matching modules
can import the one value). **Only `SlotElement` never gets this
fallback**: its own typed `consume` either succeeds exactly or the rule
does not match at that position.

**E12 (user direction):** *"fuzziness forgives the words, never the
values"* -- *"Values would be numeric values, unit class/type, landmark
name etc. -- things that can be truly arbitrary instead of like one of
five options."* A unit class ("armor", "truck", "air defence", "AAA",
"tank", ...) **is** a closed, limited list, so it wants the same
fuzzy-plus-near-tie treatment a `WordSetElement` gets. So the real line
is between **closed-set** (a handful of known alternatives -- fuzzy, with
the near-tie guard, since a mis-heard member of a short known list is
still a command worth forgiving) and **open-ended** (a number, a landmark
name; genuinely arbitrary, so there is nothing to fuzzy-match against and
the exact parse stands). That line happens to coincide with the element
class -- `WordSetElement` is the only closed-set element this grammar
has, every shipped `SlotType` (`angle`/`quantity`/`heading`/`oclock`/`distance`/`snail_digits`/
`speed_target`) is open-ended, so every `SlotElement` is exact in
practice -- but it is **not** a per-element-class rule enforced anywhere
in code, and must not be read as one: a closed-set slot type (a unit
class, built as a named `SlotType` rather than spelled out inline like a
direction) would need `_resolve_word_set`'s own fuzzy-plus-near-tie
mechanism wired into its own `consume`, not a second one and not "exact
by default because it's a `SlotElement`." A match's own ratio folds in
each resolved `WordSetElement` position alongside every
`LiteralElement`'s own (both are the same kind of fuzzy word), so a rule's
match ratio is scored over its whole literal-plus-directive phrase, not
each word in isolation -- see `match_pattern_with_ratio`. A
`WordSetElement` position whose best and second-best alternatives land
within `vocabulary.SEPARATION_MIN` of each other resolves to neither:
"left" and "right" must never be silently guessed on a near-tie, so that
position makes the whole match `ambiguous` (E3's "say again"
disposition) rather than picking one.

**`heading` (user direction):** *"treat 'heading' as the unit we mainly
use. It is always a world compass three digit number in degrees
000-360."* So `heading` is exactly 3 digits, 0-359, 360 normalises to 0,
no checksum; there is no `bearing` slot type. `"scan bearing"`/`"report
bearing"` are legacy commands this module has no reader of.

**`heading` is pure digits, not its own anchor word:** the anchor belongs
in the pattern, as a literal, like every other command's own anchor word
(`"<verb:turn|fly> heading <heading_deg:heading>"` in `flight.lua`). A
slot that also consumed the word "heading" would make the rule need
"turn heading **heading** three one five" to match, and `rule_words`
(the whisper prompt bias, D10) only walks a pattern's own
`LiteralElement`/`WordSetElement` words."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from speech_lexicon import LEXICON
from vocabulary import (
    _DIGIT_WORDS,
    _WORD_DIGITS,
    _WORD_REPAIR_FLOOR,
    RADIO_CALLSIGNS,
    SEPARATION_MIN,
    _has_unaccounted_number,
    _parse_choose_group,
    _parse_engage_slots,
    _parse_follow_slots,
    _parse_identification_slots,
    _parse_point_slots,
    _parse_referent_slots,
    _parse_select_slots,
    _parse_step_slots,
    _parse_watch_slots,
    _where_slot_count,
    parse_bearing,
    parse_report_slots,
    resolve_digit_word,
)

__all__ = [
    "KNOWN_MODES",
    "NAMED_WORD_SETS",
    "SLOT_TYPES",
    "Alignment",
    "CachedRulePromptProvider",
    "CompiledPattern",
    "CompiledRule",
    "Element",
    "LiteralElement",
    "OptionalElement",
    "PatternError",
    "RoutingProbe",
    "RoutingProbeResult",
    "RuleRegistry",
    "RuleRejection",
    "SlotElement",
    "SlotType",
    "WordSetElement",
    "align_pattern",
    "compile_rules",
    "continuation_matches",
    "digit_hazards",
    "generate_samples",
    "has_letter_slot",
    "is_holdable",
    "likely_match",
    "match_pattern",
    "match_pattern_with_ratio",
    "match_rule_with_ratio",
    "parse_pattern",
    "partial_match",
    "resolve_irsa",
    "rule_anchor_words",
    "rule_words",
]

logger = logging.getLogger(__name__)


class PatternError(Exception):
    """A pattern string is not valid grammar -- bad brackets, a slot with
    no name, or an unknown slot type."""


@dataclass(frozen=True)
class LiteralElement:
    word: str


_CALLSIGN_SLOT_TYPES = frozenset({"callsign", "mark_recipient"})


@dataclass(frozen=True)
class SlotElement:
    name: str
    type_name: str
    callsign_flights: frozenset[str] = frozenset()

    def consume(
        self, words: list[str], idx: int, stop: frozenset[str]
    ) -> tuple[object, int] | None:
        if self.type_name in _CALLSIGN_SLOT_TYPES:
            return _consume_callsign(
                words,
                idx,
                stop,
                self.callsign_flights,
                allow_flight=self.type_name == "mark_recipient",
            )
        return SLOT_TYPES[self.type_name].consume(words, idx, stop)


@dataclass(frozen=True)
class WordSetElement:
    name: str
    words: tuple[str, ...]
    #: Parallel to `words`: the slot value each word resolves to. `None`
    #: (an inline `<name:w1|w2>` set) means the resolved word is itself
    #: the value; a named set (`NAMED_WORD_SETS`, e.g. `<letter:IRSA>`)
    #: maps each word onto its own value ("alpha" -> "A").
    values: tuple[str, ...] | None = None

    def value_of(self, word: str) -> str:
        if self.values is None:
            return word
        return self.values[self.words.index(word)]


@dataclass(frozen=True)
class OptionalElement:
    elements: tuple[Element, ...]


Element = LiteralElement | SlotElement | WordSetElement | OptionalElement


# ---------------------------------------------------------------------------
# Slot types (D7's table). Each type's `consume` sees the already-
# normalised, filler-stripped, lowercase word list a transcript becomes
# (`vocabulary.normalize_for_match`'s own pipeline -- the same words the
# legacy matcher scores against), and the index of its own first word.
# Returns `(value, next_index)` on a successful parse, `None` if nothing
# at `idx` fits this type -- which means the *rule* did not match, not an
# error. `sample` returns one concrete spoken form, for `generate_samples`
# below.
# ---------------------------------------------------------------------------


FIXED_CALLSIGN_NAME = "dragonfly"
_NAMED_CALLSIGN_TOKEN = re.compile(r"([a-z]+)([0-9]*)")
# The shared normalizer spells these two-digit numeral tokens out.
_NORMALIZED_CALLSIGN_PAIRS = {
    word: digits for digits, word in _DIGIT_WORDS.items() if len(digits) == 2
}


def _consume_callsign(
    words: list[str],
    idx: int,
    stop: frozenset[str],
    flights: frozenset[str] = frozenset(),
    *,
    allow_flight: bool = False,
) -> tuple[str, int] | None:
    if idx >= len(words) or words[idx] in stop:
        return None

    prefix = ""
    digits = ""
    first = words[idx]
    if allow_flight and first == "flight":
        return "flight", idx + 1
    if first in RADIO_CALLSIGNS and first not in _WORD_DIGITS:
        return str(RADIO_CALLSIGNS[first]), idx + 1
    named = _NAMED_CALLSIGN_TOKEN.fullmatch(first)
    if named is not None and first not in _WORD_DIGITS:
        name, attached_digits = named.groups()
        # A configured flight name takes precedence over a digit homophone.
        if resolve_digit_word(first, stop) is None or any(
            flight[:-1] == name for flight in flights
        ):
            prefix, digits = name, attached_digits
            idx += 1

    limit = 2 if prefix else 3
    if len(digits) > limit:
        return None
    while idx < len(words) and words[idx] not in stop:
        word = words[idx]
        part = resolve_digit_word(word, stop)
        if part is None and prefix and not digits:
            part = _NORMALIZED_CALLSIGN_PAIRS.get(word)
        if part is None or not part.isascii():
            break
        digits += part
        if len(digits) > limit:
            return None
        idx += 1

    if not prefix:
        return (digits, idx) if digits and digits != "0" else None
    if prefix == FIXED_CALLSIGN_NAME:
        return (prefix + digits, idx) if digits.startswith("1") else None
    if len(digits) == 2 and prefix + digits[0] in flights:
        return prefix + digits, idx
    return None


def _consume_digit_run(
    words: list[str],
    idx: int,
    min_digits: int,
    max_digits: int,
    stop: frozenset[str] = frozenset(),
) -> tuple[str, int] | None:
    """Consumes consecutive digit tokens starting at `idx` -- a digit
    word ("three"), a whole numeral string ("315"), or a sound-alike
    (`vocabulary.resolve_digit_word`; never a `stop` word) each contribute their own digit
    characters to one concatenated run, mirroring
    `vocabulary._read_digits_after`'s own number-collapse convention
    ("315" = "3 1 5" = "three one five"), but also returning how many
    *words* were consumed (that function only returns the integer).
    `None` if the resulting digit count falls outside
    `[min_digits, max_digits]`, or nothing numeric is at `idx` at all."""
    digits: list[str] = []
    i = idx
    while i < len(words):
        resolved = resolve_digit_word(words[i], stop)
        if resolved is None:
            break
        digits.append(resolved)
        i += 1
    if not digits:
        return None
    digit_str = "".join(digits)
    if not (min_digits <= len(digit_str) <= max_digits):
        return None
    return digit_str, i


#: "3 hundred" as whisper may write it -- the multiplier as a numeral.
_ONE_DIGIT_NUMERALS: frozenset[str] = frozenset("123456789")

#: Teens (10-19), for the composed natural-number grammar (D14).
_TEENS_WORDS: dict[str, int] = {
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}

#: Tens (20-90), for the composed natural-number grammar (D14) -- each
#: optionally followed by a units word ("twenty two").
_TENS_WORDS: dict[str, int] = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}


def _units_value(word: str, stop: frozenset[str]) -> int | None:
    """A single digit 0-9 spoken as a word, a sound-alike, or a one-digit
    numeral -- the multiplier of "X hundred"/"X thousand"."""
    resolved = resolve_digit_word(word, stop)
    if resolved is None or len(resolved) != 1:
        return None
    return int(resolved)


def _consume_small_number_word(
    words: list[str], idx: int, stop: frozenset[str] = frozenset()
) -> tuple[int, int] | None:
    """One grammar unit of the composed natural-number phrase (D14): a
    bare unit (0-9), a teen (10-19), or a tens word optionally followed
    by a non-zero unit ("twenty two"). Used both standalone (a plain
    10-99 word) and as the hundreds group's own multiplier/remainder in
    `_consume_number_word_phrase` below."""
    if idx >= len(words):
        return None
    word = words[idx]
    if word in _TENS_WORDS:
        value = _TENS_WORDS[word]
        next_idx = idx + 1
        if next_idx < len(words):
            unit = _units_value(words[next_idx], stop)
            if unit is not None and unit != 0 and not words[next_idx].isdigit():
                return value + unit, next_idx + 1
        return value, next_idx
    if word in _TEENS_WORDS:
        return _TEENS_WORDS[word], idx + 1
    if not word.isdigit():
        unit = _units_value(word, stop)
        if unit is not None:
            return unit, idx + 1
    return None


def _consume_number_word_phrase(
    words: list[str], idx: int, stop: frozenset[str] = frozenset()
) -> tuple[int, int] | None:
    """A composed English number word/phrase (D14): one small-number
    group (above), optionally extended into the hundreds by a **bare
    units** multiplier (1-9) + the literal "hundred" + an optional
    trailing small-number group ("three hundred twenty", "one hundred
    fifty three"). Only a bare units word multiplies "hundred" --
    "twenty hundred"/"thirteen hundred" are not forms Q10 names.

    **"X thousand" and "X thousand Y hundred"** (user: *"A couple of
    exceptions: "X hundred" "X thousand" "X thousand Y hundred" that are
    usefull for altitude commands."*) -- the only composed forms beside
    the hundreds; digit-by-digit stays the default spoken number. X and Y
    are single units, word, sound-alike or one-digit numeral ("2
    thousand").

    **Terminates at the first complete number, never concatenates two**
    (D14's own design principle): a paired form like "three fifteen"
    parses only as far as "three" (a complete unit, 3) -- "fifteen" is
    a complete number in its own right, not a continuation, so this
    function stops and leaves it for the caller (full-consumption
    matching) to reject as unconsumed, rather than silently combining
    the two into 315 or 15."""
    if idx < len(words) and idx + 1 < len(words) and words[idx + 1] == "thousand":
        thousands = _units_value(words[idx], stop)
        if thousands is not None and thousands != 0:
            value = thousands * 1000
            after = idx + 2
            if after + 1 < len(words) and words[after + 1] == "hundred":
                hundreds = _units_value(words[after], stop)
                if hundreds is not None and hundreds != 0:
                    return value + hundreds * 100, after + 2
            return value, after
    if (
        idx + 1 < len(words)
        and words[idx + 1] == "hundred"
        and words[idx] in _ONE_DIGIT_NUMERALS
    ):
        return int(words[idx]) * 100, idx + 2
    small = _consume_small_number_word(words, idx, stop)
    if small is None:
        return None
    value, next_idx = small
    if 1 <= value <= 9 and next_idx < len(words) and words[next_idx] == "hundred":
        after_hundred = next_idx + 1
        remainder = _consume_small_number_word(words, after_hundred, stop)
        if remainder is not None:
            remainder_value, remainder_idx = remainder
            return value * 100 + remainder_value, remainder_idx
        return value * 100, after_hundred
    return value, next_idx


def _consume_natural_number(
    words: list[str],
    idx: int,
    digit_min: int,
    digit_max: int,
    stop: frozenset[str] = frozenset(),
) -> tuple[int, int] | None:
    """A digit run (`_consume_digit_run`, bounded `[digit_min,
    digit_max]` digits -- the "315" = "3 1 5" = "three one five"
    collapse) or a composed natural-number word/phrase
    (`_consume_number_word_phrase`), whichever actually captures more of
    the utterance. Shared by `angle` and `quantity` (`angle` has the same
    number-word grammar as `quantity`, with its own digit bound and range
    check).

    **The one override**: a digit run that consumed a single word
    immediately followed by "hundred"/"thousand" defers to the word-phrase
    parse instead --
    "three" followed by "hundred" is one number composed across
    "hundred", not "three" cut short by a word the digit grammar does
    not know. Without this override, `_consume_digit_run` would
    (correctly, by its own rules) stop at "three" and hand back `(3, 1
    word)`, leaving "hundred" to break the rest of the pattern."""
    digit_result = _consume_digit_run(words, idx, digit_min, digit_max, stop)
    word_result = _consume_number_word_phrase(words, idx, stop)
    if (
        digit_result is not None
        and digit_result[1] - idx == 1
        and word_result is not None
        and word_result[1] > digit_result[1]
    ):
        return word_result
    if digit_result is not None:
        digit_str, next_idx = digit_result
        return int(digit_str), next_idx
    return word_result


def _consume_pattern_slot(
    element: SlotElement,
    elements: tuple[Element, ...],
    position: int,
    words: list[str],
    idx: int,
) -> tuple[object, int] | None:
    stop = _lead_words(elements, position + 1)
    if element.type_name == "quantity" and "to" in stop:
        remainder = elements[position + 1 :]
        if (
            len(remainder) == 2
            and remainder[0] == LiteralElement("to")
            and isinstance(recipient := remainder[1], SlotElement)
            and recipient.type_name == "mark_recipient"
        ):
            # Prefer the first separator that leaves a complete number and
            # recipient. Earlier occurrences of "to" can be number digits.
            # The quantity grammar consumes at most four number tokens.
            for end in range(idx + 1, min(idx + 5, len(words) - 1)):
                if words[end] != "to":
                    continue
                number = _consume_natural_number(words[:end], idx, 1, 4, stop)
                if number is None or number[1] != end:
                    continue
                address = recipient.consume(words, end + 1, frozenset())
                if address is not None and address[1] == len(words):
                    return number
    return element.consume(words, idx, stop)


def _consume_angle(
    words: list[str], idx: int, stop: frozenset[str] = frozenset()
) -> tuple[object, int] | None:
    """1-3 digits or a composed number word, no anchor word of its own,
    value 1-359 (D7: the bare number in e.g. "turn left <degrees:angle>").
    Number words too -- the user's own example for wanting number words
    at all is this slot ("turn left thirty")."""
    result = _consume_natural_number(words, idx, 1, 3, stop)
    if result is None:
        return None
    value, next_idx = result
    if not (1 <= value <= 359):
        return None
    return value, next_idx


def _consume_quantity(
    words: list[str], idx: int, stop: frozenset[str] = frozenset()
) -> tuple[object, int] | None:
    """`quantity` (D14): a digit run (any count 1-4 digits) or a
    composed natural-number word/phrase -- see `_consume_natural_number`.
    No range check of its own; a command using this slot (e.g. an
    altitude/speed amount) applies whatever range makes sense for it."""
    if "to" in stop and "to" in words[idx + 1 :]:
        # The mark number needs a value before a literal to can separate
        # it from its addressee. In the first position, to can be two.
        words = words[: words.index("to", idx + 1)]
    result = _consume_natural_number(words, idx, 1, 4, stop)
    if result is None:
        return None
    value, next_idx = result
    return value, next_idx


_FORMATION_NAMES: Final = (
    "line abreast",
    "trail",
    "wedge",
    "echelon right",
    "echelon left",
    "finger four",
    "spread four",
    "front right",
    "front left",
    "column",
)


_FORMATION_SPACINGS: Final = ("tight", "normal", "spread")


def _consume_formation(
    words: list[str], idx: int, stop: frozenset[str]
) -> tuple[str, int] | None:
    for size in (2, 1):
        end = idx + size
        phrase = words[idx:end]
        if len(phrase) != size or any(word in stop for word in phrase):
            continue
        name = " ".join(phrase)
        if name in _FORMATION_NAMES:
            if (
                end < len(words)
                and words[end] in _FORMATION_SPACINGS
                and words[end] not in stop
            ):
                return f"{name}:{words[end]}", end + 1
            return name, end
    return None


def _consume_radio_name(
    words: list[str], idx: int, stop: frozenset[str] = frozenset()
) -> tuple[object, int] | None:
    """Read a supported Mi-24P radio name in written or spoken digit form."""
    if idx >= len(words) or words[idx] in stop:
        return None
    heard = words[idx]
    next_idx = idx + 1
    if heard == "r":
        digits = ""
        while next_idx < len(words) and words[next_idx] not in stop:
            word = words[next_idx]
            part = (
                resolve_digit_word(word, stop)
                if word.isalpha() or word.isdecimal()
                else None
            )
            if not part or len(digits) + len(part) > 3:
                break
            digits += part
            next_idx += 1
        heard += digits
    if heard in ("r863", "r828"):
        return "R-" + heard[1:], next_idx
    return None


def _consume_speed_target(
    words: list[str], idx: int, stop: frozenset[str] = frozenset()
) -> tuple[object, int] | None:
    """`speed_target` (D14): a union slot, the literal word "max"
    (`{"kind": "max"}`) or else `quantity`'s own grammar (`{"kind":
    "number", "value": N}`) -- what lets "speed max" and "speed two
    hundred" share one pattern slot. The tagged-table wire convention is
    D7's own."""
    if idx < len(words) and words[idx] == "max":
        return {"kind": "max"}, idx + 1
    quantity_result = _consume_quantity(words, idx, stop)
    if quantity_result is None:
        return None
    value, next_idx = quantity_result
    return {"kind": "number", "value": value}, next_idx


#: Unit words `distance` accepts (`plans/set-mark/plan.md`) -- whatever
#: Whisper emits, full word or shortened. "k"/"klicks" are deliberately
#: excluded (a non-match, "say again"): a wrong unit silently guessed on a
#: real distance is worse than asking again.
_KM_UNIT_WORDS = frozenset({"kilometer", "kilometers", "kilometre", "kilometres", "km"})
_M_UNIT_WORDS = frozenset({"meter", "meters", "metre", "metres", "m"})

#: Behaviour-affecting (the mark-offset distance): caps a single
#: `distance` slot value so a misheard huge digit run cannot carry
#: unbounded arithmetic into the mark-offset geometry before that code's
#: own off-map bounds check runs (`plans/set-mark/plan.md` U27 -- the real
#: backstop is that bounds check, not this ceiling, which exists only to
#: bound the arithmetic ahead of it). An ordinary module constant: the
#: tuning loader exists only in `body-layer`, and `audio-adapter` must
#: stand alone.
MARK_MAX_DISTANCE_M: Final[int] = 1_000_000


def _consume_distance(
    words: list[str], idx: int, stop: frozenset[str] = frozenset()
) -> tuple[object, int] | None:
    """`distance` (`plans/set-mark/plan.md`):
    **spoken digits concatenate positionally into one integer** -- "1 5
    kilometers" is "1" then "5" read as "15", not 1.5 and not 1+5 --
    reusing `_consume_digit_run`'s own concatenation rule exactly as every
    other numeral slot does. A decimal is formed **only** by the literal
    word "point" ("three point five kilometers" = 3.5) immediately
    followed by a second digit run for the fractional part -- never by
    concatenation alone. Always followed by a unit word
    (`_KM_UNIT_WORDS`/`_M_UNIT_WORDS`). Returns an `int` number of metres,
    rounded, or `None` (a non-match, "say again") on no digits at all, a
    "point" with nothing after it, a missing/unknown unit word, or a
    value above `MARK_MAX_DISTANCE_M`.

    **The literal "." form reaches here too**:
    `vocabulary.normalize_for_match` rewrites a genuine `digits.digits`
    run to the word "point" before the rest of its punctuation strip ever
    runs, so a transcript literally containing "3.5" arrives here as "3
    point 5", not the single merged word "35"."""
    inner_stop = stop | _KM_UNIT_WORDS | _M_UNIT_WORDS | {"point"}
    int_result = _consume_digit_run(words, idx, 1, 6, inner_stop)
    if int_result is None:
        return None
    int_digits, i = int_result
    frac_digits: str | None = None
    if i < len(words) and words[i] == "point":
        frac_result = _consume_digit_run(words, i + 1, 1, 3, inner_stop)
        if frac_result is None:
            return None
        frac_digits, i = frac_result
    if i >= len(words):
        return None
    unit = words[i]
    if unit in _KM_UNIT_WORDS:
        multiplier = 1000.0
    elif unit in _M_UNIT_WORDS:
        multiplier = 1.0
    else:
        return None
    i += 1
    value = float(int_digits)
    if frac_digits is not None:
        value += float(f"0.{frac_digits}")
    distance_m = round(value * multiplier)
    if distance_m > MARK_MAX_DISTANCE_M:
        return None
    return int(distance_m), i


#: The words `_consume_snail_digits` reads as the "dash" between two
#: snail digits. "desk" and "task" are whisper's measured mishearings of
#: it (speech log: *"six mark snail bravo victor to desk nine"*, *"set
#: mark snail bravo victor to task nine"*). Only
#: read between two digits, so it cannot take a word from anything else.
_SNAIL_DASH_WORDS: frozenset[str] = frozenset({"dash", "desk", "task"})


def _consume_snail_digits(
    words: list[str], idx: int, stop: frozenset[str] = frozenset()
) -> tuple[object, int] | None:
    """`snail_digits` (`plans/set-mark/plan.md` D8): 1-4 digits,
    each 1-9 ("0" is not a snail digit) -- "five dash one dash six" ->
    `"5-1-6"`.

    **"dash" between digits is optional** (user:
    *"make "dash" optional. So that "set mark bravo victor 2 9" is
    accepted"*): "five one six", "5 1 6" and "five dash one six" all read
    `"5-1-6"`. A recognizer writing the run back as one numeral word
    ("29", "516") is split into its digits the same way, since that is
    the same spoken form in a different representation. A digit
    sound-alike ("to" -> 2) reads as its digit,
    as in every other numeric slot, and "desk"/"task" as "dash"
    (`_SNAIL_DASH_WORDS`) -- both heard in flight: *"six mark
    snail bravo victor to desk nine"*.

    Greedy: stops after 4 digits, or at a 0/non-digit word, or before a
    word whose digits would take the run past 4. A trailing "dash" with
    no digit after it is left unconsumed. A 5th digit, or a 0, is **not**
    flagged here as an error -- it is simply where this slot stops
    consuming, and the pattern's own full-consumption match is what turns
    the unconsumed remainder into "say again" (D8)."""

    def _digits_at(i: int) -> list[str] | None:
        if i >= len(words):
            return None
        resolved = resolve_digit_word(words[i], stop | _SNAIL_DASH_WORDS)
        if resolved is None:
            return None
        chars = list(resolved)
        if any(c == "0" for c in chars):
            return None
        return chars

    digits: list[str] = []
    i = idx
    while len(digits) < 4:
        j = i + 1 if digits and i < len(words) and words[i] in _SNAIL_DASH_WORDS else i
        nxt = _digits_at(j)
        if nxt is None or len(digits) + len(nxt) > 4:
            break
        digits.extend(nxt)
        i = j + 1
    if not digits:
        return None
    return "-".join(digits), i


def _consume_heading(
    words: list[str], idx: int, stop: frozenset[str] = frozenset()
) -> tuple[object, int] | None:
    """Exactly 3 digits, 0-360 inclusive (360 normalises to 0), no
    checksum (module docstring). **Pure digits, no anchor word of its
    own** (module docstring): the anchor "heading" is a `LiteralElement`
    in the pattern itself (`flight.lua`'s own `"<verb:turn|fly> heading
    <heading_deg:heading>"`), not consumed here.

    **Takes only its own first three digits, never more** (user:
    *"there's already code that expects heading to be three digits ...
    use that"*) -- unlike `_consume_digit_run`'s own ordinary greedy-
    then-bounds-check shape (used by `angle`/`quantity`/`distance`'s own
    integer part), this stops as soon as it has three, so a bearing
    immediately followed by a `distance` slot with no separator word
    ("bearing 015 15 km", "bearing 01515 km") leaves the trailing
    digits for that slot rather than folding them into one over-long
    run and failing outright.

    **Splits mid-word when the three digits end inside a longer numeral
    token** ("01515" as one word, or "015"+"15" as two). Exploding every
    digit after the anchor word into its own token in
    `vocabulary.normalize_for_match` instead would change the word
    *count* the legacy phrase-fuzzy matcher scores, and make a bare
    "heading 315" (no verb) wrongly resolve to `scan_bearing_deg` (see
    that function's own comment). This function instead gathers the whole
    contiguous digit run itself (mirroring `_consume_digit_run`'s own
    walk, including digits read by sound), gives back only
    the words its first three *characters* fully cover, and -- if the
    third character falls inside a word with digits left over -- splices
    that word's remaining digit characters back into `words` as their own
    single-character tokens, positioned exactly where the next element
    (typically a `distance` slot) will look for them. A run shorter than
    three characters before a non-digit word (or the end of the
    utterance) is a non-match, exactly as `_consume_digit_run`'s own
    `min_digits` bound would reject it."""
    contributions: list[tuple[int, str]] = []
    i = idx
    while i < len(words):
        resolved = resolve_digit_word(words[i], stop)
        if resolved is None:
            break
        contributions.append((i, resolved))
        i += 1
    total_digits = "".join(chars for _, chars in contributions)
    if len(total_digits) < 3:
        return None
    value = int(total_digits[:3])
    if value > 360:
        return None
    value = 0 if value == 360 else value
    consumed_chars = 0
    next_idx = idx
    for word_idx, chars in contributions:
        if consumed_chars + len(chars) <= 3:
            consumed_chars += len(chars)
            next_idx = word_idx + 1
            if consumed_chars == 3:
                break
        else:
            needed = 3 - consumed_chars
            leftover = list(chars[needed:])
            words[word_idx + 1 : word_idx + 1] = leftover
            next_idx = word_idx + 1
            break
    return value, next_idx


#: 1-12, for `oclock` -- deliberately a small table of its own rather than
#: reusing `vocabulary._RANGE_NUMBER_WORDS` (1-20, a different slot's own
#: range) or `vocabulary._CLOCK_WORD_TO_HOUR` (restricted to the forward
#: hemisphere, a domain restriction that belongs to the *commands* that
#: use a clock position, not to this generic grammar type).
_OCLOCK_WORDS: dict[str, int] = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
}


def _consume_oclock(
    words: list[str], idx: int, stop: frozenset[str] = frozenset()
) -> tuple[object, int] | None:
    """1-12 + "o'clock" (D7). `normalize_for_match` has already folded
    every apostrophe spelling onto `"o'clock"` before this ever runs."""
    if idx >= len(words):
        return None
    word = words[idx]
    hour: int | None = _OCLOCK_WORDS.get(word)
    if hour is None:
        resolved = resolve_digit_word(word, stop | {"o'clock"})
        if resolved is not None and 1 <= int(resolved) <= 12:
            hour = int(resolved)
    if hour is None:
        return None
    next_idx = idx + 1
    if next_idx >= len(words) or words[next_idx] != "o'clock":
        return None
    return hour, next_idx + 1


@dataclass(frozen=True)
class SlotType:
    name: str
    #: `(words, idx, stop)` -- `stop` is the set of words the pattern's
    #: next element could take, never read as a digit.
    consume: Callable[[list[str], int, frozenset[str]], tuple[object, int] | None]
    #: One concrete spoken form, for `generate_samples`'s own collision
    #: probes (D9) -- not required to be the *only* legal form, just one
    #: this type's own `consume` is guaranteed to accept.
    sample: Callable[[], str]


def _consume_bearing(
    words: list[str], idx: int, stop: frozenset[str] = frozenset()
) -> tuple[object, int] | None:
    end = idx
    while end < len(words) and resolve_digit_word(words[end]) is not None:
        end += 1
    value = parse_bearing("bearing " + " ".join(words[idx:end])).degrees
    return (value, end) if value is not None else None


def _consume_filters(
    words: list[str], idx: int, stop: frozenset[str] = frozenset()
) -> tuple[object, int] | None:
    if "bearing" in words[idx:]:
        return None
    slots = parse_report_slots(" ".join(words[idx:]))
    if not slots or len({"relative", "clock", "sector"}.intersection(slots)) > 1:
        return None
    return slots, len(words)


def _consume_targeting_tail(
    parser: Callable[[str], dict[str, int | str] | None],
    *,
    prefix: str = "",
    exclusive_frames: bool = False,
) -> Callable[[list[str], int, frozenset[str]], tuple[object, int] | None]:
    def consume(
        words: list[str], idx: int, stop: frozenset[str]
    ) -> tuple[object, int] | None:
        tail = words[idx:]
        if not tail or "boresight" in tail:
            return None
        parsed = parser(prefix + " ".join(tail))
        if parsed is None:
            return None
        if (
            exclusive_frames
            and len({"relative", "clock", "sector", "mark"}.intersection(parsed)) > 1
        ):
            return None
        return parsed, len(words)

    return consume


def _consume_group_option(
    words: list[str], idx: int, stop: frozenset[str] = frozenset()
) -> tuple[object, int] | None:
    if idx != len(words) - 1:
        return None
    option = _parse_choose_group(["group", words[idx]])
    return (option, idx + 1) if option is not None else None


def _parse_look_slots(text: str) -> dict[str, int | str] | None:
    """`point`'s where/distance slots. Two directions, or a number with no
    unit or "o'clock" ("right forty five" from a dropped "turn"), are a
    detected error, not a look."""
    slots = _parse_point_slots(text)
    if slots is None:
        return None
    if _where_slot_count(slots) > 1 or _has_unaccounted_number(text.split()):
        return None
    return slots


TARGETING_TAIL_SLOTS: dict[str, SlotType] = {
    "follow_filters": SlotType(
        "follow_filters",
        _consume_targeting_tail(_parse_follow_slots),
        lambda: "armor two o'clock",
    ),
    "watch_filters": SlotType(
        "watch_filters", _consume_targeting_tail(_parse_watch_slots), lambda: "it"
    ),
    "target_filters": SlotType(
        "target_filters",
        _consume_targeting_tail(
            _parse_select_slots, prefix="target ", exclusive_frames=True
        ),
        lambda: "armor north",
    ),
    "identification_filters": SlotType(
        "identification_filters",
        _consume_targeting_tail(_parse_identification_slots),
        lambda: "identification armor is enemy",
    ),
    "step_filters": SlotType(
        "step_filters", _consume_targeting_tail(_parse_step_slots), lambda: "two left"
    ),
    "engage_filters": SlotType(
        "engage_filters",
        _consume_targeting_tail(_parse_engage_slots, exclusive_frames=True),
        lambda: "armor north rockets",
    ),
    "point_filters": SlotType(
        "point_filters", _consume_targeting_tail(_parse_look_slots), lambda: "left"
    ),
    "referent_filters": SlotType(
        "referent_filters", _consume_targeting_tail(_parse_referent_slots), lambda: "it"
    ),
}
FLAT_TAIL_SLOT_TYPES = frozenset({"report_filters", *TARGETING_TAIL_SLOTS})


SLOT_TYPES: dict[str, SlotType] = {
    **TARGETING_TAIL_SLOTS,
    "group_option": SlotType("group_option", _consume_group_option, lambda: "two"),
    "bearing": SlotType("bearing", _consume_bearing, lambda: "two zero zero"),
    "report_filters": SlotType(
        "report_filters", _consume_filters, lambda: "armor north"
    ),
    "callsign": SlotType("callsign", _consume_callsign, lambda: "dragonfly one"),
    "mark_recipient": SlotType(
        "mark_recipient",
        lambda words, i, stop: _consume_callsign(words, i, stop, allow_flight=True),
        lambda: "flight",
    ),
    "angle": SlotType("angle", _consume_angle, lambda: "two zero"),
    # This sample value, used only by the collision check's own probe
    # (never the accepted grammar, which takes any 0-359 value), must not
    # coincide with one of `vocabulary.PHRASES["scan_bearing_deg"]`'s own
    # hardcoded example bearings (every 45 degrees from 0) -- "heading
    # three one five" (315) scores a 0.6 collision against the legacy
    # `scan_bearing_deg` command under the word-sequence scorer's repair
    # tolerance. 200 is not in that list. The sample is pure digits: a
    # pattern using this slot supplies its own "heading" literal, which
    # `_sample_elements` renders separately.
    "heading": SlotType("heading", _consume_heading, lambda: "two zero zero"),
    "oclock": SlotType("oclock", _consume_oclock, lambda: "three o'clock"),
    "quantity": SlotType("quantity", _consume_quantity, lambda: "two zero zero"),
    "radio_name": SlotType("radio_name", _consume_radio_name, lambda: "r 863"),
    "formation": SlotType("formation", _consume_formation, lambda: "echelon left"),
    "speed_target": SlotType(
        "speed_target", _consume_speed_target, lambda: "two zero zero"
    ),
    "distance": SlotType("distance", _consume_distance, lambda: "one five km"),
    "snail_digits": SlotType(
        "snail_digits", _consume_snail_digits, lambda: "five dash one dash six"
    ),
}


#: Named closed word sets: `<name:IRSA>` in a pattern is shorthand for a
#: `WordSetElement` over these words whose slot value is the mapped one,
#: not the word heard. Built as a word set rather than a `SlotType` so a
#: named set keeps everything an inline `<name:w1|w2>` set gets -- fuzzy
#: repair with the near-tie guard (E12, module docstring), whisper prompt
#: bias (`rule_words`) and collision-check samples -- through the one
#: existing mechanism, not a second one. Keys are lower case; the lookup
#: is case-insensitive, so `<letter:IRSA>` and `<letter:irsa>` are the
#: same.
NAMED_WORD_SETS: Final[dict[str, tuple[tuple[str, str], ...]]] = {
    # International Radiotelephony Spelling Alphabet -> its letter.
    "irsa": (
        ("alpha", "A"),
        ("bravo", "B"),
        ("charlie", "C"),
        ("delta", "D"),
        ("echo", "E"),
        ("foxtrot", "F"),
        ("golf", "G"),
        ("hotel", "H"),
        ("india", "I"),
        ("juliett", "J"),
        ("kilo", "K"),
        ("lima", "L"),
        ("mike", "M"),
        ("november", "N"),
        ("oscar", "O"),
        ("papa", "P"),
        ("quebec", "Q"),
        ("romeo", "R"),
        ("sierra", "S"),
        ("tango", "T"),
        ("uniform", "U"),
        ("victor", "V"),
        ("whiskey", "W"),
        ("xray", "X"),
        ("yankee", "Y"),
        ("zulu", "Z"),
    ),
}
_IRSA_WORDS: Final[frozenset[str]] = frozenset(w for w, _ in NAMED_WORD_SETS["irsa"])

#: Sound similarity (`speech_lexicon.LEXICON`) a heard word -- or two
#: heard words, whisper splitting one ("x ray", "fox trot") -- needs against
#: one IRSA word, and its lead over the next one ("kebec" 0.80 quebec).
IRSA_SOUND_FLOOR: Final[float] = 0.75
IRSA_SOUND_MARGIN: Final[float] = 0.1


def resolve_irsa(
    words: list[str], idx: int, stop: frozenset[str] = frozenset()
) -> tuple[str, float, int] | None:
    """The IRSA word at `words[idx]` **where a letter is expected**, as
    `(irsa_word, ratio, words_consumed)`, or `None`. User: *"the
    IRSA phonetic alphabet may need similar fuzzy mathcing where it is
    expected, similar to numbers."* Exact (1.0), else the letter word it
    sounds like, from one heard word or two. A digit is never a letter, and
    a `stop` word (the pattern's next word) is never read as one."""
    if idx >= len(words):
        return None
    word = words[idx]
    if word in _IRSA_WORDS:
        return word, 1.0, 1
    if word in stop or resolve_digit_word(word) is not None:
        return None
    best: tuple[str, float, int] | None = None
    one = LEXICON.pick(word, _IRSA_WORDS, IRSA_SOUND_FLOOR, IRSA_SOUND_MARGIN)
    if one is not None:
        best = (one[0], one[1], 1)
    if idx + 1 < len(words) and words[idx + 1] not in stop:
        two = LEXICON.pick(
            words[idx : idx + 2], _IRSA_WORDS, IRSA_SOUND_FLOOR, IRSA_SOUND_MARGIN
        )
        if two is not None and (best is None or two[1] > best[1]):
            best = (two[0], two[1], 2)
    return best


def _is_irsa(element: WordSetElement) -> bool:
    return element.values is not None and frozenset(element.words) == _IRSA_WORDS


# ---------------------------------------------------------------------------
# Parsing a pattern string into `Element`s.
# ---------------------------------------------------------------------------


def _tokenize_pattern(pattern: str) -> list[str]:
    tokens: list[str] = []
    i = 0
    n = len(pattern)
    while i < n:
        c = pattern[i]
        if c.isspace():
            i += 1
            continue
        if c == "[":
            depth = 1
            j = i + 1
            while j < n and depth > 0:
                if pattern[j] == "[":
                    depth += 1
                elif pattern[j] == "]":
                    depth -= 1
                j += 1
            if depth != 0:
                raise PatternError(f"unmatched '[' in pattern: {pattern!r}")
            tokens.append(pattern[i:j])
            i = j
        elif c == "<":
            j = pattern.find(">", i)
            if j == -1:
                raise PatternError(f"unmatched '<' in pattern: {pattern!r}")
            tokens.append(pattern[i : j + 1])
            i = j + 1
        else:
            j = i
            while j < n and not pattern[j].isspace() and pattern[j] not in "[<":
                j += 1
            tokens.append(pattern[i:j])
            i = j
    return tokens


def _parse_element(token: str, callsign_flights: frozenset[str]) -> Element:
    if token.startswith("[") and token.endswith("]"):
        inner_tokens = _tokenize_pattern(token[1:-1])
        if not inner_tokens:
            raise PatternError(f"empty optional group: {token!r}")
        return OptionalElement(
            tuple(_parse_element(t, callsign_flights) for t in inner_tokens)
        )
    if token.startswith("<") and token.endswith(">"):
        inner = token[1:-1]
        if ":" not in inner:
            raise PatternError(f"slot missing ':' in pattern element: {token!r}")
        name, spec = inner.split(":", 1)
        if not name:
            raise PatternError(f"slot missing a name: {token!r}")
        if "|" in spec:
            words = tuple(w for w in spec.split("|") if w)
            if len(words) < 2:
                raise PatternError(f"word-set needs at least two words: {token!r}")
            return WordSetElement(name, words)
        named = NAMED_WORD_SETS.get(spec.lower())
        if named is not None:
            return WordSetElement(
                name,
                tuple(word for word, _ in named),
                tuple(value for _, value in named),
            )
        if spec not in SLOT_TYPES:
            raise PatternError(f"unknown slot type {spec!r} in {token!r}")
        return SlotElement(
            name,
            spec,
            callsign_flights if spec in _CALLSIGN_SLOT_TYPES else frozenset(),
        )
    if not token:
        raise PatternError("empty literal in pattern")
    return LiteralElement(token.lower())


def parse_pattern(
    pattern: str, callsign_flights: frozenset[str] = frozenset()
) -> tuple[Element, ...]:
    """Raises `PatternError` on bad grammar or an unknown slot type (D6:
    the adapter rejects the one rule, not the whole push)."""
    tokens = _tokenize_pattern(pattern)
    if not tokens:
        raise PatternError("pattern has no elements")
    elements = tuple(_parse_element(t, callsign_flights) for t in tokens)
    # This aggregate consumes the entire tail and expands into flat fields.
    # Do not let it overwrite a preceding slot or hide a later literal.
    if any(f":{name}>" in pattern for name in FLAT_TAIL_SLOT_TYPES) and not (
        isinstance(elements[-1], SlotElement)
        and elements[-1].type_name in FLAT_TAIL_SLOT_TYPES
        and all(isinstance(e, LiteralElement) for e in elements[:-1])
    ):
        raise PatternError("compound filters must follow literals and end the pattern")
    return elements


# ---------------------------------------------------------------------------
# Matching.
# ---------------------------------------------------------------------------


def _sound_ratio(heard: str, candidate: str) -> float:
    """`1.0` on an exact hit; otherwise how alike the two sound
    (`speech_lexicon.LEXICON`, `[[AA-B11]]`) -- the one comparison shared
    by `_literal_ratio` (a single candidate, with its own
    `_WORD_REPAIR_FLOOR` gate) and `_resolve_word_set` (the best of
    several candidates, gated once on the winner).

    A heard word that is itself an expected word ("stop") was said as
    heard: it stands for another only on the same sound ("four" for
    "for"), never on a near one ("step"), as in `Lexicon.pick`. Only a
    word outside the expected vocabulary is a mishearing to repair
    ("vest", "candle")."""
    ratio = LEXICON.similarity(heard, candidate)
    if ratio < 1.0 and LEXICON.covers(heard):
        return 0.0
    return ratio


def _is_number_word(word: str) -> bool:
    """A digit word ("six") or numeral ("6")."""
    return word in _WORD_DIGITS or word.isdigit()


def _literal_ratio(heard: str, literal: str) -> float | None:
    """`_sound_ratio`, or `None` if it fails to clear `_WORD_REPAIR_FLOOR`
    (D13) -- the one place a `LiteralElement` tolerates a
    mis-transcribed word."""
    ratio = _sound_ratio(heard, literal)
    if ratio < _WORD_REPAIR_FLOOR:
        return None
    return ratio


def _resolve_word_set(
    heard: str, options: tuple[str, ...]
) -> tuple[str, float, bool] | None:
    """Fuzzy-resolve a `WordSetElement`'s own heard word against its
    closed set of alternatives (E12's revision, module docstring): each
    alternative's own `_sound_ratio` is computed and the best one wins,
    same floor (`_WORD_REPAIR_FLOOR`) a `LiteralElement` uses. Returns
    `None` if nothing clears the floor at all -- the rule does not match
    at this position, same as a `LiteralElement`'s own rejection.

    The third element is `near_tie`: `True` when a *different*
    alternative's own ratio lands within `SEPARATION_MIN` of the winner's
    -- "left" and "right" must never be silently guessed on a coin-flip,
    so the caller must not treat a near-tie resolution as a clean pick
    (it still returns the best word and its ratio, for the caller's own
    bookkeeping/samples, but folds `near_tie` into the overall match's
    `ambiguous` flag rather than committing to either alternative)."""
    # A digit is never fuzzed into a word-set alternative ("five" scores
    # 0.5 against IRSA "mike" and would set the letter M).
    if heard not in options and resolve_digit_word(heard) is not None:
        return None
    scored = sorted(
        ((_sound_ratio(heard, option), option) for option in options),
        key=lambda pair: -pair[0],
    )
    best_ratio, best_word = scored[0]
    if best_ratio < _WORD_REPAIR_FLOOR:
        return None
    near_tie = len(scored) > 1 and (best_ratio - scored[1][0]) < SEPARATION_MIN
    return best_word, best_ratio, near_tie


def _lead_words(elements: tuple[Element, ...], start: int) -> frozenset[str]:
    """Every word the element at `start` could open with -- a literal's
    word, a word-set's alternatives, an optional group's own lead words
    plus whatever follows it (it may be skipped). A numeric slot passes
    these as `stop` so it never reads the next element's word as a digit.
    Empty at the end of the pattern or before a slot."""
    words: set[str] = set()
    for element in elements[start:]:
        if isinstance(element, LiteralElement):
            words.add(element.word)
            return frozenset(words)
        if isinstance(element, WordSetElement):
            words.update(element.words)
            return frozenset(words)
        if isinstance(element, OptionalElement):
            words.update(_lead_words(element.elements, 0))
            continue
        return frozenset(words)
    return frozenset(words)


def _match_elements(
    elements: tuple[Element, ...], words: list[str], idx: int
) -> tuple[dict[str, object], int, list[float], bool] | None:
    """Returns `(slots, next_index, word_ratios, ambiguous)` --
    `word_ratios` is every `LiteralElement`/`WordSetElement` position's
    own match ratio encountered along the way (including inside an
    `OptionalElement`), for `match_pattern_with_ratio` to average (D13,
    E12 -- both are fuzzy "directive" words, scored as one phrase, not
    independently). `ambiguous` is `True` if any `WordSetElement`
    position resolved to a near-tie (E12/E3: a directive word this close
    between two alternatives is "say again," never a silent pick) --
    `False` otherwise, including every pattern with no word-set at all."""
    slots: dict[str, object] = {}
    word_ratios: list[float] = []
    ambiguous = False
    i = idx
    for position, element in enumerate(elements):
        if isinstance(element, LiteralElement):
            if i >= len(words):
                return None
            ratio = _literal_ratio(words[i], element.word)
            # **A command never opens with a number** (user: *"first word
            # is never number -> "six" > "set""*,
            # from the heard "six mark snail ..."). A number word where a
            # pattern's opening literal stands is read as that literal,
            # mis-heard, at the lowest ratio a repair may score -- the
            # rest of the pattern still has to match, and two rules that
            # differ only in their first word come back ambiguous. A
            # pattern that opens with a slot is untouched (no literal),
            # and so is a number *run* ("three zero zero"): that is a
            # number said without its command word, not a mis-heard verb.
            if (
                ratio is None
                and i == 0
                and _is_number_word(words[0])
                and not (len(words) > 1 and _is_number_word(words[1]))
            ):
                ratio = _WORD_REPAIR_FLOOR
            if ratio is None:
                return None
            word_ratios.append(ratio)
            i += 1
        elif isinstance(element, WordSetElement):
            # A **closed-set directive** (module docstring's E12
            # revision): fuzzy like a literal, not an exact-only value --
            # "turn left"/"turn lift" are both the same command, heard
            # slightly differently, not a command plus an opaque token.
            if i >= len(words):
                return None
            if _is_irsa(element):
                irsa = resolve_irsa(words, i, _lead_words(elements, position + 1))
                if irsa is None:
                    return None
                irsa_word, ratio, consumed = irsa
                slots[element.name] = element.value_of(irsa_word)
                word_ratios.append(ratio)
                i += consumed
                continue
            resolved = _resolve_word_set(words[i], element.words)
            if resolved is None:
                return None
            best_word, ratio, near_tie = resolved
            slots[element.name] = element.value_of(best_word)
            word_ratios.append(ratio)
            ambiguous = ambiguous or near_tie
            i += 1
        elif isinstance(element, SlotElement):
            # Exact because every shipped `SlotType` is open-ended (a
            # number -- there is no closed set to fuzzy-match a number
            # against). **Not a per-element-class rule**: a closed-set slot
            # type (a unit class) would need its own `consume` wired to
            # `_resolve_word_set`'s mechanism, not an automatic exemption
            # just for being a `SlotElement` (E12, module docstring). A
            # slot type's own `consume` either succeeds exactly or returns
            # `None`; no ratio is computed.
            result = _consume_pattern_slot(element, elements, position, words, i)
            if result is None:
                return None
            value, i = result
            if element.type_name in FLAT_TAIL_SLOT_TYPES and isinstance(value, dict):
                slots.update(value)
            else:
                slots[element.name] = value
        elif isinstance(element, OptionalElement):
            # Greedy, no backtracking across the rest of the pattern: try
            # matching the optional's own content first, fall back to
            # skipping it entirely on failure. No shipped rule exercises
            # an optional group, so this is a documented limitation for a
            # grammar author, not a gap the tests expose.
            sub = _match_elements(element.elements, words, i)
            if sub is not None:
                sub_slots, i, sub_ratios, sub_ambiguous = sub
                slots.update(sub_slots)
                word_ratios.extend(sub_ratios)
                ambiguous = ambiguous or sub_ambiguous
        else:  # pragma: no cover -- exhaustive by construction
            raise TypeError(f"unknown pattern element {element!r}")
    return slots, i, word_ratios, ambiguous


def match_pattern_with_ratio(
    elements: tuple[Element, ...], words: list[str]
) -> tuple[dict[str, object], float, bool] | None:
    """Full-consumption match from word 0, plus the match's own ratio and
    `ambiguous` flag (D13, E12) -- `None` if any
    element fails or words remain unconsumed at the end. The ratio is the
    mean of every `LiteralElement`/`WordSetElement` position's own
    word-repair ratio (`1.0` for an exact hit) -- the command's own
    literal-plus-directive phrase scored as a whole -- or `1.0` if the
    pattern has neither at all (nothing to be fuzzy about -- e.g. a rule
    whose whole pattern is `<degrees:angle>`). `ambiguous` is `True` only
    when some `WordSetElement` position resolved to a near-tie; the
    caller (`command_matcher._match_rules`) folds this into the same
    `MatchResult.ambiguous` a cross-rule near-tie already sets.

    **Matches against a private copy of `words`, never the caller's own
    list**: `_consume_heading`
    can splice a leftover digit back into its own word list mid-match
    (see its own docstring), and both `match_rule_with_ratio` (several
    patterns, one rule) and `command_matcher._match_rules` (every rule,
    one transcript) call this function repeatedly against the *same*
    `words` list object -- a mutation surviving past the attempt that
    made it would corrupt every later attempt against that list. Copying
    once here, rather than inside `_consume_heading` itself, keeps the
    one-shot-splice trick local to that function without needing every
    other `SlotType.consume` to know about it."""
    local_words = list(words)
    result = _match_elements(elements, local_words, 0)
    if result is None:
        return None
    slots, end, word_ratios, ambiguous = result
    if end != len(local_words):
        return None
    ratio = sum(word_ratios) / len(word_ratios) if word_ratios else 1.0
    return slots, ratio, ambiguous


def match_pattern(
    elements: tuple[Element, ...], words: list[str]
) -> dict[str, object] | None:
    """`match_pattern_with_ratio`, discarding the ratio/ambiguous flag --
    every caller that only needs "did it match" (the collision checks
    below)."""
    result = match_pattern_with_ratio(elements, words)
    return result[0] if result is not None else None


# ---------------------------------------------------------------------------
# Compiled rules, sample generation, the collision check (D9).
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CompiledPattern:
    """One of a rule's own spoken wordings (D21/D24): the raw string plus
    its parsed grammar. A rule with a single string pattern carries
    exactly one of these."""

    pattern: str
    elements: tuple[Element, ...]


#: Petrovich's operating modes a rule may belong to and body-layer may
#: report: `flying` -- he has the controls; `operator` --
#: he sits in the operator seat (the 9K113 is his). Closed: an unknown mode
#: on `PUT /rules` is a 400, on the poll it is ignored.
KNOWN_MODES: Final[frozenset[str]] = frozenset({"flying", "operator"})


@dataclass(frozen=True)
class CompiledRule:
    """`category` (D16) rides along on `PUT /rules`'s per-rule dict and is
    attached here by `server.py`'s `_handle_put_rules` *after*
    `compile_rules` returns -- `compile_rules`'s own matching/
    collision-check logic reads id and patterns only; nothing reads
    category for matching. Defaults to `"always"` only so this module's
    own tests, which build `CompiledRule` directly for matcher/collision
    fixtures, need not supply one.

    `patterns` (D21/D24) is at least one `CompiledPattern` -- a rule's
    own patterns always share this one `category`, there is no
    per-pattern category."""

    id: str
    patterns: tuple[CompiledPattern, ...]
    category: str = "always"
    #: The Petrovich mode this rule's command belongs to (`KNOWN_MODES`),
    #: or `None` for a command that is in mode always. Sent by body-layer
    #: beside `category`; read only by the whisper prompt
    #: fitter, which cuts an out-of-mode rule's words first when over budget.
    mode: str | None = None

    def first_literals(self) -> frozenset[str]:
        """The union of every pattern's own first-literal word (D8,
        D24) -- joins the
        verb-anchor set, only for a pattern whose own *first* element is
        a plain literal. A pattern beginning with a slot/word-set/
        optional contributes no anchor word for that pattern; it is
        still matchable (`match_pattern` needs no anchor), it just never
        widens `VERB_ANCHOR_WORDS` on its own."""
        words: set[str] = set()
        for pattern in self.patterns:
            if pattern.elements and isinstance(pattern.elements[0], LiteralElement):
                words.add(pattern.elements[0].word)
        return frozenset(words)


# Require the declared wording before dispatching migrated targeting
# commands. Recovery can still suggest an explicitly confirmed candidate.
TARGETING_RULE_IDS = frozenset(
    {
        "watch_nearest",
        "watch_nearest_air_defence",
        "follow",
        "select_target",
        "choose_group",
        "set_identification",
        "drop_target",
        "step",
        "engage",
        "disengage",
    }
)
_EXACT_RULE_IDS = TARGETING_RULE_IDS | {"send_wingman_mark"}


def match_rule_with_ratio(
    rule: CompiledRule, words: list[str]
) -> tuple[dict[str, object], float, bool] | None:
    """D22/D24 -- tries every pattern in `rule.patterns`, in declaration
    order, against `words` and returns the best-scoring match (highest
    ratio wins; a tie between two of *this rule's own* patterns breaks
    by declaration order -- the earlier pattern in the Lua table --
    never flagged ambiguous, since it is the same id and the same
    handler either way, so there is nothing for the pilot to
    disambiguate between). `None` if no pattern matches at all.
    `command_matcher._match_rules` calls this (D24)."""
    best: tuple[dict[str, object], float, bool] | None = None
    for pattern in rule.patterns:
        result = match_pattern_with_ratio(pattern.elements, words)
        if result is None or (rule.id in _EXACT_RULE_IDS and result[1] != 1.0):
            continue
        if best is None or result[1] > best[1]:
            best = result
    return best


# ---------------------------------------------------------------------------
# The tolerant aligner: a long command whose *fixed* words were mis-heard
# ("likely template"), or whose shape was heard but a value was not
# ("partial"). Values are never guessed: a slot consumes exactly as in
# `_match_elements`, a word-set resolves with the same fuzzy floor, and a
# word that could be a value is never thrown away.
# `plans/bl-b166-command-repair/plan.md`, "Definitions".
# ---------------------------------------------------------------------------

#: How many fixed words of a long command may be mis-heard beyond repair
#: (substituted, dropped, or one extra word in front of a fixed word) for it
#: still to match as that command. First cut. A matching
#: constant: no tuning loader exists in this subproject.
LIKELY_MAX_LITERAL_MISSES: Final[int] = 1

#: A likely-template match of a long (holdable) rule must still have heard
#: this many fixed words.
LIKELY_MIN_LITERALS_HEARD: Final[int] = 2

#: A short rule's likely match needs one fixed word heard and
#: at least this ratio -- `command_matcher.MATCH_FLOOR`'s value (not
#: importable here, circular), so a short rule clears the bar a short phrase
#: does. Measured over every logged say-again: the wanted
#: repairs ("break right" 0.67, "brake left" 0.60, "you will have controls"
#: 1.0) all sit at or above it, the noise ("you" 0.33, "uh" 0.25, "roll up"
#: 0.50) below. A matching constant: no tuning loader in this subproject.
LIKELY_SHORT_FLOOR: Final[float] = 0.6

#: A repaired command (likely or sound step) acts only if one of the first
#: two heard words sounds at least this much like its command word -- the
#: pattern's leading fixed word (`speech_lexicon.LEXICON`).
#: Otherwise a command missing its command word would act on its other
#: words alone. User bar (2026-12-21): "tank", "range", "change" pass for
#: "scan" (0.53, 0.56, 0.56); "trucks" (0.44) does not. A tie still asks.
LIKELY_COMMAND_WORD_FLOOR: Final[float] = 0.52

#: A rule is "holdable" -- long enough to repair rather than repeat -- when
#: one of its patterns carries this many values (slots or word-sets).
#: Derived from the pattern, never a per-rule flag (U3).
HOLDABLE_MIN_VALUES: Final[int] = 3


@dataclass(frozen=True)
class Alignment:
    """One pattern laid over one transcript. `missing` and `garbled` are
    empty unless the aligner was allowed to leave values out."""

    slots: dict[str, object]
    #: Value-element names left unfilled, in pattern order.
    missing: tuple[str, ...]
    literal_misses: int
    literals_heard: int
    #: Mean ratio over fixed-word and word-set positions, a miss scoring 0.
    ratio: float
    ambiguous: bool
    #: The words skipped where a missing value stood (for the speech log).
    garbled: tuple[str, ...]
    #: The flat element sequence this alignment used (optionals resolved).
    elements: tuple[Element, ...]


def _value_element_count(elements: tuple[Element, ...]) -> int:
    count = 0
    for element in elements:
        if isinstance(element, (SlotElement, WordSetElement)):
            count += 1
        elif isinstance(element, OptionalElement):
            count += _value_element_count(element.elements)
    return count


def is_holdable(rule: CompiledRule) -> bool:
    """A rule long enough that repairing it beats repeating it (U3)."""
    return any(
        _value_element_count(p.elements) >= HOLDABLE_MIN_VALUES for p in rule.patterns
    )


def _expansions(elements: tuple[Element, ...]) -> list[tuple[Element, ...]]:
    """Every flat element sequence an optional group allows (each group
    in or out). Shipped patterns hold at most one group."""
    results: list[tuple[Element, ...]] = [()]
    for element in elements:
        if isinstance(element, OptionalElement):
            inner = _expansions(element.elements)
            results = [r + tail for r in results for tail in [(), *inner]]
        else:
            results = [r + (element,) for r in results]
    return results


def _could_be_value(word: str, elements: tuple[Element, ...]) -> bool:
    """A word the aligner must never discard: a value one of this
    pattern's own elements could take -- a digit by sound where it has a
    slot, an IRSA letter where it has a letter set, or an alternative of
    one of its word-sets. Where nothing takes a number, "line" is just an
    extra word, though it sounds like "nine"."""
    if any(isinstance(e, SlotElement) for e in elements) and (
        resolve_digit_word(word) is not None
    ):
        return True
    if any(isinstance(e, WordSetElement) and _is_irsa(e) for e in elements) and (
        resolve_irsa([word], 0) is not None
    ):
        return True
    callsign = _NAMED_CALLSIGN_TOKEN.fullmatch(word)
    if callsign is not None and any(
        isinstance(e, SlotElement)
        and e.type_name in _CALLSIGN_SLOT_TYPES
        and (
            callsign[1] == FIXED_CALLSIGN_NAME
            or e.type_name == "mark_recipient"
            and word == "flight"
            or any(flight[:-1] == callsign[1] for flight in e.callsign_flights)
        )
        for e in elements
    ):
        return True
    return any(isinstance(e, WordSetElement) and word in e.words for e in elements)


@dataclass
class _Path:
    slots: dict[str, object]
    missing: list[str]
    misses: int
    heard: int
    ratios: list[float]
    ambiguous: bool
    garbled: list[str]
    end: int = 0

    def fork(self) -> _Path:
        return _Path(
            dict(self.slots),
            list(self.missing),
            self.misses,
            self.heard,
            list(self.ratios),
            self.ambiguous,
            list(self.garbled),
        )


def _align_flat(
    elements: tuple[Element, ...],
    words: list[str],
    max_misses: int,
    allow_missing: bool,
    start: int = 0,
    early_end: bool = False,
    min_word_ratio: float = 0.0,
) -> list[_Path]:
    """Every complete alignment of `elements` over all of `words` within
    the miss budget. Bounded backtracking; `words` is copied wherever a
    slot consumer may splice it (`_consume_heading`).

    `start`/`early_end` align a *span* instead (a reply that repeats part
    of a command): begin at element `start`, and finish wherever the words
    run out, recording that element index as `end`."""
    done: list[_Path] = []

    def literal_ratio(e: int, i: int, word: str, literal: str) -> float | None:
        ratio = _literal_ratio(word, literal)
        if (
            ratio is None
            and e == 0
            and i == 0
            and _is_number_word(word)
            and not (len(words) > 1 and _is_number_word(words[1]))
        ):
            return _WORD_REPAIR_FLOOR
        if ratio is not None and ratio < min_word_ratio:
            return None
        return ratio

    def mark_missing(e: int, i: int, ws: list[str], path: _Path) -> None:
        # The value at `e` (and every value up to the next fixed word) was
        # not heard: skip words until that fixed word is heard, or to the end.
        nxt = next(
            (
                k
                for k in range(e, len(elements))
                if isinstance(elements[k], LiteralElement)
            ),
            len(elements),
        )
        names = [
            el.name
            for el in elements[e:nxt]
            if isinstance(el, (SlotElement, WordSetElement))
        ]
        if nxt == len(elements):
            stops = [len(ws)]
        else:
            literal = elements[nxt]
            assert isinstance(literal, LiteralElement)
            stops = [
                j
                for j in range(i, len(ws))
                if _literal_ratio(ws[j], literal.word) is not None
            ]
        for j in stops:
            branch = path.fork()
            branch.missing.extend(names)
            branch.garbled.extend(ws[i:j])
            walk(nxt, j, ws, branch)

    def walk(e: int, i: int, ws: list[str], path: _Path) -> None:
        if e == len(elements) or (early_end and i == len(ws) and e > start):
            if i == len(ws):
                path.end = e
                done.append(path)
            return
        element = elements[e]
        prev_is_value = e > 0 and isinstance(
            elements[e - 1], (SlotElement, WordSetElement)
        )
        if isinstance(element, LiteralElement):
            if i < len(ws):
                ratio = literal_ratio(e, i, ws[i], element.word)
                if ratio is not None:
                    branch = path.fork()
                    branch.ratios.append(ratio)
                    branch.heard += 1
                    walk(e + 1, i + 1, ws, branch)
            if path.misses >= max_misses:
                return
            if i < len(ws) and not _could_be_value(ws[i], elements):
                branch = path.fork()  # substituted
                branch.misses += 1
                branch.ratios.append(0.0)
                walk(e + 1, i + 1, ws, branch)
                if not prev_is_value:
                    branch = path.fork()  # one extra word before it
                    branch.misses += 1
                    walk(e, i + 1, ws, branch)
            branch = path.fork()  # dropped
            branch.misses += 1
            branch.ratios.append(0.0)
            walk(e + 1, i, ws, branch)
            return
        if isinstance(element, WordSetElement) and _is_irsa(element):
            irsa = resolve_irsa(ws, i, _lead_words(elements, e + 1))
            if irsa is not None and irsa[1] >= min_word_ratio:
                irsa_word, ratio, consumed = irsa
                branch = path.fork()
                branch.slots[element.name] = element.value_of(irsa_word)
                branch.ratios.append(ratio)
                walk(e + 1, i + consumed, ws, branch)
            if allow_missing:
                mark_missing(e, i, ws, path)
            return
        if isinstance(element, WordSetElement):
            if i < len(ws):
                resolved = _resolve_word_set(ws[i], element.words)
                if resolved is not None and resolved[1] >= min_word_ratio:
                    best_word, ratio, near_tie = resolved
                    branch = path.fork()
                    branch.slots[element.name] = element.value_of(best_word)
                    branch.ratios.append(ratio)
                    branch.ambiguous = branch.ambiguous or near_tie
                    walk(e + 1, i + 1, ws, branch)
            if allow_missing:
                mark_missing(e, i, ws, path)
            return
        if isinstance(element, SlotElement):
            local = list(ws)
            result = _consume_pattern_slot(element, elements, e, local, i)
            if result is not None:
                value, j = result
                branch = path.fork()
                if element.type_name in FLAT_TAIL_SLOT_TYPES and isinstance(
                    value, dict
                ):
                    branch.slots.update(value)
                else:
                    branch.slots[element.name] = value
                walk(e + 1, j, local, branch)
            if allow_missing:
                mark_missing(e, i, ws, path)
            return
        raise TypeError(f"unexpected element {element!r}")  # pragma: no cover

    walk(start, 0, list(words), _Path({}, [], 0, 0, [], False, []))
    return done


def align_pattern(
    elements: tuple[Element, ...],
    words: list[str],
    *,
    max_misses: int,
    allow_missing: bool,
    min_word_ratio: float = 0.0,
) -> Alignment | None:
    """The best alignment of one pattern (optionals expanded) over all of
    `words`: fewest missing values, then fewest misses, then highest ratio.
    `None` if nothing aligns within the budget."""
    best: tuple[tuple[int, int, float], Alignment] | None = None
    for flat in _expansions(elements):
        for path in _align_flat(
            flat, words, max_misses, allow_missing, min_word_ratio=min_word_ratio
        ):
            ratio = sum(path.ratios) / len(path.ratios) if path.ratios else 1.0
            key = (len(path.missing), path.misses, -ratio)
            if best is None or key < best[0]:
                best = (
                    key,
                    Alignment(
                        slots=path.slots,
                        missing=tuple(path.missing),
                        literal_misses=path.misses,
                        literals_heard=path.heard,
                        ratio=ratio,
                        ambiguous=path.ambiguous,
                        garbled=tuple(path.garbled),
                        elements=flat,
                    ),
                )
    return best[1] if best is not None else None


def likely_match(rule: CompiledRule, words: list[str]) -> Alignment | None:
    """Every value heard, fixed words allowed `LIKELY_MAX_LITERAL_MISSES`
    misses. A holdable rule needs `LIKELY_MIN_LITERALS_HEARD` fixed words
    heard; a short one needs one, and a ratio of at least
    `LIKELY_SHORT_FLOOR` (one miss in a two-word command is half of it,
    so the floor is what keeps noise out)."""
    if rule.id in _EXACT_RULE_IDS:
        return None
    holdable = is_holdable(rule)
    min_heard = LIKELY_MIN_LITERALS_HEARD if holdable else 1
    min_ratio = 0.0 if holdable else LIKELY_SHORT_FLOOR
    best: Alignment | None = None
    for pattern in rule.patterns:
        # A one-word command is that word alone: with a miss allowed it
        # would act on any sentence holding a sound-alike ("be careful"
        # as "cancel", a `FREE_SPEECH_GUARD` sentence).
        if len(pattern.elements) == 1 and isinstance(
            pattern.elements[0], LiteralElement
        ):
            continue
        found = align_pattern(
            pattern.elements,
            words,
            max_misses=LIKELY_MAX_LITERAL_MISSES,
            allow_missing=False,
        )
        if found is None or found.literals_heard < min_heard or found.ratio < min_ratio:
            continue
        if best is None or found.ratio > best.ratio:
            best = found
    return best


def command_word_heard(command_word: str, words: Sequence[str]) -> bool:
    """`LIKELY_COMMAND_WORD_FLOOR`: `command_word` sounds like one of the
    first two words heard (one may be an extra word in front)."""
    return any(
        LEXICON.similarity(word, command_word) >= LIKELY_COMMAND_WORD_FLOOR
        for word in words[:2]
    )


def leading_word_heard(elements: tuple[Element, ...], words: Sequence[str]) -> bool:
    """`command_word_heard` for a pattern; one opening with a value has no
    command word to check."""
    if not elements or not isinstance(elements[0], LiteralElement):
        return True
    return command_word_heard(elements[0].word, words)


#: In a partial or a reply span, every fixed word and word-set value must
#: be heard at least this clearly. The shared 0.5 repair floor let
#: "charlie" pass for "altitude" and "bearing" for IRSA "tango"
#: (measured) -- loose enough to set a wrong letter from a reply.
#: First cut.
REPAIR_WORD_FLOOR: Final[float] = 0.75

#: At most this many garbled words travel on a partial (speech-log use).
PARTIAL_GARBLED_MAX_WORDS: Final[int] = 8


def _lead_item(element: Element, slots: Mapping[str, object]) -> dict[str, str] | None:
    """One readback item: a fixed word as said, or a held value tagged with
    how body-layer should speak it."""
    if isinstance(element, LiteralElement):
        return {"kind": "word", "text": element.word}
    if isinstance(element, WordSetElement):
        value = slots.get(element.name)
        if not isinstance(value, str):
            return None
        return {"kind": "letter" if _is_irsa(element) else "word", "text": value}
    if isinstance(element, SlotElement):
        value = slots.get(element.name)
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            if element.type_name == "distance":
                return {"kind": "metres", "text": str(value)}
            return {"kind": "number", "text": str(value)}
        if isinstance(value, str):
            if element.type_name in _CALLSIGN_SLOT_TYPES and not value.isdecimal():
                return {"kind": "word", "text": value}
            return {"kind": "digits", "text": value}
    return None


def _repair_label(
    elements: tuple[Element, ...],
    first_missing: int,
    missing: tuple[str, ...],
    slots: Mapping[str, object],
) -> str:
    """What Petrovich names in "say again <label>": the fixed word (or a
    plain word-set's heard word) right before the first missing value;
    else "rest" when everything missing is the pattern's tail; else the
    value's own name."""
    if first_missing > 0:
        before = elements[first_missing - 1]
        if isinstance(before, LiteralElement):
            return before.word
        held = slots.get(before.name) if isinstance(before, WordSetElement) else None
        if (
            isinstance(before, WordSetElement)
            and before.values is None
            and isinstance(held, str)
        ):
            return held
    value_names = [
        e.name for e in elements if isinstance(e, (SlotElement, WordSetElement))
    ]
    if value_names[len(value_names) - len(missing) :] == list(missing):
        return "rest"
    target = elements[first_missing]
    assert isinstance(target, (SlotElement, WordSetElement))
    return target.name.replace("_", " ")


def _partial_payload(rule: CompiledRule, found: Alignment) -> dict[str, object]:
    elements = found.elements
    first_missing = next(
        k
        for k, e in enumerate(elements)
        if isinstance(e, (SlotElement, WordSetElement)) and e.name in found.missing
    )
    label = _repair_label(elements, first_missing, found.missing, found.slots)
    lead: list[dict[str, str]] = []
    for element in elements[1:first_missing]:
        item = _lead_item(element, found.slots)
        if item is not None:
            lead.append(item)
    if lead and lead[-1] == {"kind": "word", "text": label}:
        lead.pop()
    held = {
        name: value
        for name, value in found.slots.items()
        if isinstance(value, (int, str, dict))
    }
    return {
        "rule": rule.id,
        "holdable": is_holdable(rule),
        "missing": list(found.missing),
        "held": held,
        "label": label,
        "lead": lead,
        "garbled": list(found.garbled[:PARTIAL_GARBLED_MAX_WORDS]),
    }


def _opening_missing(found: Alignment) -> bool:
    """The command's own first element was not heard -- not a command
    whose shape was clear ("say again verb" helps nobody)."""
    first = found.elements[0]
    return isinstance(first, (SlotElement, WordSetElement)) and (
        first.name in found.missing
    )


def partial_match(
    rules: tuple[CompiledRule, ...], words: list[str]
) -> dict[str, object] | None:
    """The one rule whose every fixed word was heard but at least
    one value was not -- with what was kept, what is missing, and how to
    ask for it. `None` if no rule fits, or two rules fit about equally
    ("set mark <garbage>" -- never pick)."""
    found: list[tuple[CompiledRule, Alignment]] = []
    for rule in rules:
        best: Alignment | None = None
        for pattern in rule.patterns:
            candidate = align_pattern(
                pattern.elements,
                words,
                max_misses=0,
                allow_missing=True,
                min_word_ratio=REPAIR_WORD_FLOOR,
            )
            if (
                candidate is None
                or not candidate.missing
                or candidate.literals_heard == 0
                or _opening_missing(candidate)
            ):
                continue
            if best is None or (len(candidate.missing), -candidate.ratio) < (
                len(best.missing),
                -best.ratio,
            ):
                best = candidate
        if best is not None:
            found.append((rule, best))
    if not found:
        return None

    # Rank by how much of the command was heard -- fixed words *and* kept
    # values: "turn heading banana" heard "turn" (a value of `turn_heading`)
    # and "heading", so it is that rule, not `turn <left|right>`, which
    # heard "turn" alone.
    def heard(found_alignment: Alignment) -> int:
        return found_alignment.literals_heard + len(found_alignment.slots)

    found.sort(key=lambda pair: (len(pair[1].missing), -heard(pair[1]), pair[0].id))
    rule, best = found[0]
    if len(found) > 1:
        other = found[1][1]
        if len(other.missing) == len(best.missing) and heard(other) == heard(best):
            return None
    return _partial_payload(rule, best)


def continuation_matches(
    rules: tuple[CompiledRule, ...], words: list[str]
) -> list[dict[str, object]]:
    """Every way the transcript could be a *span* of a holdable
    rule -- a reply repeating part of a long command ("five three one",
    "bearing three one five", "snail charlie uniform five three one").
    Strict: no fixed word mis-heard, no value missing. `covers` names the
    values the span carries; body-layer keeps only spans covering what it
    asked for. Deduplicated."""
    out: list[dict[str, object]] = []
    seen: set[tuple[str, str]] = set()
    if not words:
        return out
    for rule in rules:
        if not is_holdable(rule):
            continue
        for pattern in rule.patterns:
            for flat in _expansions(pattern.elements):
                for start in range(len(flat)):
                    for path in _align_flat(
                        flat,
                        words,
                        0,
                        False,
                        start=start,
                        early_end=True,
                        min_word_ratio=REPAIR_WORD_FLOOR,
                    ):
                        covers = [
                            e.name
                            for e in flat[start : path.end]
                            if isinstance(e, (SlotElement, WordSetElement))
                        ]
                        if not covers:
                            continue
                        slots = {
                            name: value
                            for name, value in path.slots.items()
                            if isinstance(value, (int, str, dict))
                        }
                        key = (rule.id, repr(sorted(slots.items())) + repr(covers))
                        if key in seen:
                            continue
                        seen.add(key)
                        out.append(
                            {
                                "rule": rule.id,
                                "slots": slots,
                                "covers": covers,
                                "ratio": (
                                    sum(path.ratios) / len(path.ratios)
                                    if path.ratios
                                    else 1.0
                                ),
                            }
                        )
    return out


@dataclass(frozen=True)
class RuleRejection:
    id: str
    reason: str


def _sample_elements(elements: tuple[Element, ...], include_optionals: bool) -> str:
    words: list[str] = []
    for element in elements:
        if isinstance(element, LiteralElement):
            words.append(element.word)
        elif isinstance(element, WordSetElement):
            words.append(element.words[0])
        elif isinstance(element, SlotElement):
            words.append(SLOT_TYPES[element.type_name].sample())
        elif isinstance(element, OptionalElement) and include_optionals:
            words.append(_sample_elements(element.elements, include_optionals))
    return " ".join(w for w in words if w)


def _pattern_samples(elements: tuple[Element, ...]) -> set[str]:
    """One pattern's own "included"/"excluded" extremes -- the per-
    pattern half of `generate_samples` (D24: "generate_samples ... each
    run per-pattern and union the result across rule.patterns")."""
    return {
        _sample_elements(elements, include_optionals=True),
        _sample_elements(elements, include_optionals=False),
    }


def generate_samples(rule: CompiledRule) -> list[str]:
    """One or two concrete utterances **per pattern** this rule can
    produce, unioned across every pattern (D21/D24) -- every optional
    group included, and every optional group excluded (D9's own "one per
    optional branch", collapsed to these two extremes rather than the
    full combinatorial cross product: no shipped pattern has more than
    the implicit "included/excluded" choice to make)."""
    samples: set[str] = set()
    for pattern in rule.patterns:
        samples |= _pattern_samples(pattern.elements)
    return sorted(s for s in samples if s)


#: A small, fixed set of ordinary short words -- the same "fixed list,
#: not generated" posture `vocabulary.FREE_SPEECH_GUARD` already has --
#: used to probe whether a *mis-transcribed* variant of a rule's own
#: literal or word-set word could collide with a different rule or an
#: existing legacy phrase (the D9 collision check with D13's fuzz,
#: covering word-sets too per E12, `_perturbed_sample` below). Deliberately generic rather than hand-picked near-misses of
#: any one rule's own wording: a later rule's literal/word-set vocabulary
#: is unknown in advance, and this list only needs to contain *some* word
#: landing in `[_WORD_REPAIR_FLOOR, 1.0)` against whichever word is being
#: probed -- `_perturbed_sample` skips a position with no hit at all
#: (`_perturbed_sample`'s own docstring). Carries both of
#: `turn_heading_relative`'s own word-set alternatives' near-misses
#: ("lift" for "left", "light"/"write"/"night" for "right").
_COLLISION_PROBE_WORDS: tuple[str, ...] = (
    "scam",
    "turn",
    "burn",
    "learn",
    "term",
    "right",
    "light",
    "write",
    "night",
    "left",
    "lift",
    "list",
    "set",
    "sit",
    "say",
    "stay",
    "span",
    "watch",
    "what",
    "wash",
    "report",
    "repeat",
    "support",
    "engage",
    "engaged",
    "mark",
    "mart",
    "dark",
    "speed",
    "speak",
    "heading",
    "level",
    "lever",
    "climb",
    "clime",
)


def _best_probe_word(literal: str) -> str | None:
    """The first `_COLLISION_PROBE_WORDS` entry scoring in
    `[_WORD_REPAIR_FLOOR, 1.0)` against `literal` -- `None` if none does."""
    for candidate in _COLLISION_PROBE_WORDS:
        if candidate == literal:
            continue
        ratio = LEXICON.similarity(candidate, literal)
        if _WORD_REPAIR_FLOOR <= ratio < 1.0:
            return candidate
    return None


def _sample_words_with_fuzzable_flags(
    elements: tuple[Element, ...], include_optionals: bool
) -> list[tuple[str, bool]]:
    """Like `_sample_elements`, but keeping each produced word tagged
    with whether it came from a `LiteralElement` or a `WordSetElement`
    -- only those positions are candidates for `_perturbed_sample`'s
    substitution, since E12's revision (module docstring) made both
    fuzzy; a slot's own sample word is never perturbed (it is an exact
    value, with nothing to probe a near-miss collision against)."""
    result: list[tuple[str, bool]] = []
    for element in elements:
        if isinstance(element, LiteralElement):
            result.append((element.word, True))
        elif isinstance(element, WordSetElement):
            result.append((element.words[0], True))
        elif isinstance(element, SlotElement):
            result.append((SLOT_TYPES[element.type_name].sample(), False))
        elif isinstance(element, OptionalElement) and include_optionals:
            result.extend(
                _sample_words_with_fuzzable_flags(element.elements, include_optionals)
            )
    return result


def _perturbed_sample(elements: tuple[Element, ...]) -> str | None:
    """One sample for one pattern's own `elements` (D9/D13's "one
    perturbed sample", covering `WordSetElement` positions too per E12 --
    a mis-heard directive word is part of the fuzzable surface a
    collision can hide in, the same as a mis-heard literal; per-pattern
    per D24, so a rule with several patterns gets a chance at a perturbed
    probe from each one) with exactly one literal-or-word-set
    word replaced by a near-miss probe word -- tries each such position
    in turn and stops at the first one with a usable probe word (a
    position without one is skipped; the next one, if any, still gets a
    chance). `None` if this pattern has no literal or word-set element
    at all, or none of them has a usable probe word."""
    parts = _sample_words_with_fuzzable_flags(elements, include_optionals=True)
    for i, (word, fuzzable) in enumerate(parts):
        if not fuzzable:
            continue
        probe = _best_probe_word(word)
        if probe is None:
            continue
        perturbed_words = [w for w, _ in parts]
        perturbed_words[i] = probe
        return " ".join(w for w in perturbed_words if w)
    return None


def rule_anchor_words(rules: tuple[CompiledRule, ...]) -> frozenset[str]:
    """Every active rule's own `first_literals()` (D8, D24) -- `()` gives
    the empty set, so `VERB_ANCHOR_WORDS | rule_anchor_words(())` is
    exactly `VERB_ANCHOR_WORDS`, the "no rules pushed" no-op.

    **Lives here, not in `command_matcher.py`**, because it is a pure
    function of `CompiledRule` alone (D15) -- next to `CompiledRule`,
    `RuleRegistry.swap` below computes it once, at the `PUT /rules` swap
    point, rather than `command_matcher.match_transcript` rebuilding it
    from `rules` on every transcript."""
    words: set[str] = set()
    for rule in rules:
        words |= rule.first_literals()
    return frozenset(words)


@dataclass(frozen=True)
class RoutingProbeResult:
    """What the routing-word matcher says about one collision-check probe
    sentence -- `command_matcher`'s own `MatchResult` narrowed to the
    three fields D9 needs, so this module never imports `command_matcher`
    (which imports *this* module for its own D8 rule-matching branch --
    importing it back here would be a real import cycle, not a style
    preference). `routing_probe`, injected by the caller, is what actually
    runs the matcher without rules. `match_ratio` (see
    `_collides_with_routing`'s own docstring) is that
    matcher's own confidence in `token`, needed to compare against the
    probed rule's own ratio on the same sample."""

    token: str | None
    verb_anchored: bool
    match_ratio: float


RoutingProbe = Callable[[str], RoutingProbeResult]


def _samples_with_perturbation(rule: CompiledRule) -> list[str]:
    """`generate_samples(rule)` plus (D13, D24) one perturbed sample per
    pattern that has a usable one -- see `_perturbed_sample`'s own
    docstring."""
    samples = set(generate_samples(rule))
    if rule.id in TARGETING_RULE_IDS:
        return sorted(samples)
    for pattern in rule.patterns:
        perturbed = _perturbed_sample(pattern.elements)
        if perturbed is not None:
            samples.add(perturbed)
    return sorted(samples)


def _own_ratio(rule: CompiledRule, sample: str) -> float:
    """`rule`'s own best `match_pattern_with_ratio` score across every
    one of its patterns (D22/D24: "the max of each pattern's own ratio")
    against one of its *own* generated/perturbed samples -- always `1.0`
    for a clean sample (every literal/word-set element matches its own
    canonical word exactly) and always `< 1.0` for a perturbed one
    (`_best_probe_word` only ever returns a candidate scoring below `1.0`
    against the original word). `0.0` if no pattern matches the sample at
    all -- not expected to happen given the floor the probe and the
    rule's own fuzz share, the conservative direction: anything else
    scoring at all then outranks it."""
    result = match_rule_with_ratio(rule, sample.split())
    return result[1] if result is not None else 0.0


def _is_genuine_collision(
    rule_id: str,
    sample: str,
    own_ratio: float,
    other_id: str,
    other_ratio: float,
    *,
    confident_loss_disables: bool = True,
) -> bool:
    """The D9 collision criterion. User's decision: **"two rules claiming
    the same wording: both disabled"** (`plans/speech-rules/plan.md` U10)
    -- the same wording, not merely similar wording ("any hit disables
    both" also disables rules whose *own* wording is never genuinely at
    risk, `plans/speech-rules/implementation.md`'s "five real wording
    collisions").

    True when `sample` (one of `rule_id`'s own generated/perturbed
    samples) is a genuine collision against `other_id`, in either of two
    cases:

    - an **exact tie** (`own_ratio == other_ratio == 1.0`) -- the clean,
      unperturbed sample parses with zero fuzziness on *both* sides, so
      this exact wording is claimed, every time it is spoken, by two
      different commands. This is the literal case U10 names, and it can
      only arise on a clean sample (a perturbed one, by construction,
      never scores `1.0` against its own generating rule).
    - `other_ratio` beats `own_ratio` by at least `SEPARATION_MIN` --
      a mis-hearing of `rule_id`'s wording (only a perturbed sample can
      score this way: a clean one is always `1.0` for its own rule) would
      make Petrovich confidently act on `other_id` instead. **Only when
      `confident_loss_disables`** -- the rule x rule pass. Disabling
      either rule there removes the near-homophone pair an author wrote.
      The rule x legacy pass passes `False` (user-approved): a legacy
      command cannot be disabled, so it wins that mis-hearing whether or
      not the rule exists, and disabling the rule only loses a working
      command -- measured on `cbtm_align` ("align" probed as "light" ->
      legacy `point`) and `cbtm_break` ("break turn left" as "repeat turn
      left" -> legacy `report`), which would be silently inactive in
      flight.

    A **fuzzy near-tie** (the gap is under `SEPARATION_MIN` and neither
    side is a clean `1.0`) is logged at `INFO` and returns `False`: this
    is exactly the gap `command_matcher.match_transcript`/`_match_rules`
    already turns into a confirm question at runtime (E3), never a
    silent wrong pick -- a rare mis-hearing, not a deterministic clash on
    every utterance, so there is nothing left for load time to guard
    against. `own_ratio` winning outright (clear of `SEPARATION_MIN`) is
    `False` too, with no log -- the sample resolving to its own rule is
    never a collision."""
    if own_ratio >= 1.0 and other_ratio >= 1.0:
        return True
    gap = other_ratio - own_ratio
    if gap >= SEPARATION_MIN:
        return confident_loss_disables
    if gap > -SEPARATION_MIN:
        logger.info(
            "collision probe near-tie, not disabled (runtime confirm "
            "band): rule=%s sample=%r own_ratio=%.3f other=%s "
            "other_ratio=%.3f",
            rule_id,
            sample,
            own_ratio,
            other_id,
            other_ratio,
        )
    return False


def _rules_collide(
    rule_a: CompiledRule,
    samples_a: list[str],
    rule_b: CompiledRule,
    samples_b: list[str],
) -> bool:
    """`samples_a`/`samples_b` are each rule's own precomputed
    `_samples_with_perturbation` result -- passed in rather than
    recomputed here: `compile_rules`'s rule x rule pass calls this once
    per pair, `C(n,2)` times, so recomputing a pure per-rule value on
    every call would rebuild it `~2(n-1)` times instead of once (measured
    66-107x slower at 100-200 rules,
    `plans/speech-rules/performance-stage3-4.md`). D24:
    the other rule's own side is checked with `match_rule_with_ratio`,
    not `match_pattern_with_ratio` against one pattern -- a rule-against-
    rule probe must try every one of the *other* rule's own patterns
    too; the self-comparison the module docstring's own D23 describes
    never arises here because `compile_rules`'s rule x rule pass only
    ever calls this with two distinct ids."""
    for sample in samples_a:
        other = match_rule_with_ratio(rule_b, sample.split())
        if other is None:
            continue
        own_ratio = _own_ratio(rule_a, sample)
        if _is_genuine_collision(rule_a.id, sample, own_ratio, rule_b.id, other[1]):
            return True
    for sample in samples_b:
        other = match_rule_with_ratio(rule_a, sample.split())
        if other is None:
            continue
        own_ratio = _own_ratio(rule_b, sample)
        if _is_genuine_collision(rule_b.id, sample, own_ratio, rule_a.id, other[1]):
            return True
    return False


def _collides_with_routing(
    rule: CompiledRule, samples: list[str], routing_probe: RoutingProbe
) -> bool:
    """A hit counts only when the legacy probe resolves to a **different**
    token than `rule`'s own id -- without this,
    every HVRT bare-word rule (`hvrt_translate_left`/`hvrt_hold`/...)
    always "collides" with itself: `command_matcher.match_transcript`'s
    own `_HVRT_BARE_WORD_TOKENS` shortcut resolves a bare "left"/"hold"/
    etc. to that exact same token id regardless of whether any rule is
    pushed at all, so `routing_probe` reports a non-`None` token for every
    one of these samples even when there is no genuine ambiguity -- the
    legacy pipeline and the rule agree on what the command *is*, which is
    the opposite of a collision.

    A probe resolving to some *other* token is not automatically a
    collision (see `_is_genuine_collision`'s own docstring) -- it is one
    only when that resolution exactly ties `rule`'s own ratio on the same
    sample (`confident_loss_disables` is `False` here).

    `samples` is `rule`'s own precomputed `_samples_with_perturbation`
    result, passed in rather than recomputed here (same as
    `_rules_collide` -- this pass is already O(n), one call per rule,
    so the precomputation saves nothing here beyond letting `compile_
    rules` compute every rule's samples in one place)."""
    for sample in samples:
        probe = routing_probe(sample)
        if probe.token is None or probe.token == rule.id:
            continue
        own_ratio = _own_ratio(rule, sample)
        if _is_genuine_collision(
            rule.id,
            sample,
            own_ratio,
            probe.token,
            probe.match_ratio,
            confident_loss_disables=False,
        ):
            return True
    return False


def _collides_with_free_speech(
    rule: CompiledRule, free_speech_guard: tuple[str, ...]
) -> bool:
    """D24 -- a hit on *any* of this rule's own patterns disables it;
    the free-speech guard sentences are checked against every pattern,
    not just the first."""
    for sentence in free_speech_guard:
        words = sentence.split()
        if match_rule_with_ratio(rule, words) is not None:
            return True
    return False


def _words_in(elements: tuple[Element, ...], letters: bool = True) -> list[str]:
    words: list[str] = []
    for element in elements:
        if isinstance(element, LiteralElement):
            words.append(element.word)
        elif isinstance(element, WordSetElement):
            if letters or not _is_irsa(element):
                words.extend(element.words)
        elif isinstance(element, SlotElement) and element.type_name == "formation":
            words.extend(word for name in _FORMATION_NAMES for word in name.split())
            words.extend(_FORMATION_SPACINGS)
        elif (
            isinstance(element, SlotElement)
            and element.type_name in _CALLSIGN_SLOT_TYPES
        ):
            words.extend(
                sorted(
                    {flight[:-1] for flight in element.callsign_flights}
                    | {FIXED_CALLSIGN_NAME}
                )
            )
            if element.type_name == "mark_recipient":
                words.append("flight")
        elif isinstance(element, OptionalElement):
            words.extend(_words_in(element.elements, letters))
    return words


def _has_letters(elements: tuple[Element, ...]) -> bool:
    for element in elements:
        if isinstance(element, WordSetElement) and _is_irsa(element):
            return True
        if isinstance(element, OptionalElement) and _has_letters(element.elements):
            return True
    return False


def has_letter_slot(rule: CompiledRule) -> bool:
    """Any of `rule`'s patterns has an IRSA word set (such
    a rule always gets the second whisper pass, prompted with the alphabet)."""
    return any(_has_letters(pattern.elements) for pattern in rule.patterns)


def rule_words(rule: CompiledRule, letters: bool = True) -> list[str]:
    """Every literal/word-set word this rule's pattern can produce --
    what `server.py` adds to the whisper prompt bias (D10) alongside the
    existing vocabulary. Callsign slots also contribute their briefing
    names and the fixed flight name. Formation slots contribute their
    bounded set of names. Other slots' own *value* words are never included,
    by deliberate decision (`plans/speech-rules/review-stage3a.md`
    Required Fix 1, and the user's direction overriding its suggested
    per-slot-type vocabulary list): `angle`/`quantity`/`speed_target`'s
    D14 composed number words ("thirty", "hundred", ...) reach neither
    `vocabulary.py`'s static tables nor this prompt bias -- spelling every
    number-word permutation into the prompt is impractical. Whisper is
    expected to write numbers as numerals, but that is only measured for
    a single digit word (`research/2026-09-19-whisper-contract-and-grammar-
    probe.md`: "three o'clock" decodes to `"3 o'clock"` on both benched
    models); composed numbers ("thirty", "three hundred twenty") are
    unmeasured. Either form is safe: the numeral-token path through
    `_consume_digit_run` (`word.isdigit()`) parses whatever whisper hands
    back -- `test_whole_number` (`tests/test_rule_patterns.py`) pins this
    for a bare "45". So D14's word grammar stays a parser-level fallback,
    intentionally unbiased. A slot's anchor word ("heading") is a literal
    in the pattern (module docstring), picked up by `_words_in` like any
    other literal. D24: every one of `rule`'s own patterns, unioned
    (concatenated, duplicates kept, same as a single pattern's own
    word-set alternatives could repeat) -- a rule with several patterns
    biases the prompt with every one's own words, not just its first.

    `letters=False` leaves IRSA word sets out: the first whisper pass
    carries no spelling alphabet; a rule with letters gets its own second
    pass for them."""
    words: list[str] = []
    for pattern in rule.patterns:
        words.extend(_words_in(pattern.elements, letters))
    return words


@dataclass
class RuleRegistry:
    """The adapter's own mutable holder for its currently-accepted rule
    set -- shared between `server.py`'s `PUT /rules` handler (writes it
    on every successful push) and the whisper prompt provider (reads it
    on every `/transcribe` call, D10). `rules` is swapped in with one
    assignment on each push (D8: "The compiled rule table is an
    immutable object swapped in with one assignment"), never mutated in
    place -- `ThreadingHTTPServer` can run `PUT /rules` and `/transcribe`
    concurrently, and a reader must always see either the old tuple or
    the new one, never a partially-built one.

    `anchor_words` (D15) is `rule_anchor_words(rules)`,
    computed once by `swap` below rather than by every caller that
    reads `rules` -- `command_matcher.match_transcript`'s own hot path
    passes it straight through instead of rebuilding it per transcript."""

    rules: tuple[CompiledRule, ...] = ()
    version: str | None = None
    anchor_words: frozenset[str] = frozenset()
    #: Petrovich's current modes (`KNOWN_MODES`), as body-layer's last
    #: transcript poll reported them. Replaced whole,
    #: never mutated, for the same reason as `rules`.
    modes: frozenset[str] = frozenset()

    def swap(self, rules: tuple[CompiledRule, ...], version: str) -> None:
        """The one state transition `PUT /rules` performs (D8/D15):
        sets `rules`/`version` and recomputes `anchor_words` here, once,
        so it is never stale relative to `rules` and never recomputed
        anywhere else."""
        self.rules = rules
        self.version = version
        self.anchor_words = rule_anchor_words(rules)


def compile_rules(
    raw: list[tuple[str, tuple[str, ...]]],
    routing_probe: RoutingProbe,
    free_speech_guard: tuple[str, ...],
    callsign_flights: frozenset[str] = frozenset(),
) -> tuple[list[CompiledRule], list[RuleRejection]]:
    """Parses every `(id, patterns)` pair (`patterns` widened from a
    single string D21/D25), then runs the three collision checks in
    order (D9): rule x rule, rule x routing word, the free-speech guard. A hit
    in any of the three disables every rule it names -- checked against
    the still-standing candidate set as each pass narrows it, so a rule
    already disabled by an earlier pass is not re-reported in a later
    one.

    `routing_probe`/`free_speech_guard` are injected (not imported) --
    see `RoutingProbeResult`'s own docstring for why.

    A duplicate id within `raw` is rejected defensively here too, even
    though body-layer's own loader should already have deduped it
    (D6) -- costs nothing, and this module must never silently pick one
    of two same-named rules.

    **A bad pattern anywhere in one rule's own list rejects the whole
    rule** (D24) -- the same per-rule granularity D6 already uses for
    every other load-time failure; there is no "half a rule loaded"
    state. The rejection names which pattern (by index) was bad."""
    seen_ids: set[str] = set()
    duplicate_ids: set[str] = set()
    for rule_id, _ in raw:
        if rule_id in seen_ids:
            duplicate_ids.add(rule_id)
        seen_ids.add(rule_id)

    accepted: dict[str, CompiledRule] = {}
    rejected: list[RuleRejection] = []
    for rule_id, patterns in raw:
        if rule_id in duplicate_ids:
            rejected.append(RuleRejection(rule_id, "duplicate rule id"))
            continue
        compiled_patterns: list[CompiledPattern] = []
        bad_pattern = False
        for i, pattern in enumerate(patterns):
            try:
                elements = parse_pattern(pattern, callsign_flights)
            except PatternError as exc:
                rejected.append(
                    RuleRejection(rule_id, f"bad grammar in pattern {i}: {exc}")
                )
                bad_pattern = True
                break
            compiled_patterns.append(CompiledPattern(pattern, elements))
        if bad_pattern:
            continue
        accepted[rule_id] = CompiledRule(id=rule_id, patterns=tuple(compiled_patterns))

    # Each accepted rule's own perturbed-sample set is a pure function of
    # that rule alone, computed once here rather than inside the O(n^2)
    # rule x rule pass below -- otherwise it is rebuilt ~2(n-1) times per
    # rule across that pass's C(n,2) pairs, measured 66-107x slower at
    # 100-200 rules (`plans/speech-rules/performance-stage3-4.md`).
    samples_by_id: dict[str, list[str]] = {
        rid: _samples_with_perturbation(r) for rid, r in accepted.items()
    }

    disabled: set[str] = set()
    ids = sorted(accepted)
    for i, id_a in enumerate(ids):
        if id_a in disabled:
            continue
        for id_b in ids[i + 1 :]:
            if id_b in disabled:
                continue
            if _rules_collide(
                accepted[id_a],
                samples_by_id[id_a],
                accepted[id_b],
                samples_by_id[id_b],
            ):
                disabled.add(id_a)
                disabled.add(id_b)

    for rule_id in ids:
        if rule_id in disabled:
            continue
        if _collides_with_routing(
            accepted[rule_id], samples_by_id[rule_id], routing_probe
        ):
            disabled.add(rule_id)

    for rule_id in ids:
        if rule_id in disabled:
            continue
        if _collides_with_free_speech(accepted[rule_id], free_speech_guard):
            disabled.add(rule_id)

    for rule_id in disabled:
        rejected.append(
            RuleRejection(
                rule_id,
                "collides with another rule, an existing command, or free speech",
            )
        )
        del accepted[rule_id]

    return [accepted[rid] for rid in sorted(accepted)], rejected


def _slot_followers(
    elements: tuple[Element, ...], tail: frozenset[str]
) -> list[tuple[str, frozenset[str]]]:
    """Every `SlotElement` in `elements` (optional groups included) with
    the words that may follow it -- `tail` being what may follow the whole
    sequence."""
    found: list[tuple[str, frozenset[str]]] = []
    for position, element in enumerate(elements):
        after = _lead_words(elements, position + 1)
        if all(isinstance(e, OptionalElement) for e in elements[position + 1 :]):
            after = after | tail
        if isinstance(element, SlotElement):
            found.append((element.name, after))
        elif isinstance(element, OptionalElement):
            found.extend(_slot_followers(element.elements, after))
    return found


def digit_hazards(rules: tuple[CompiledRule, ...] | list[CompiledRule]) -> list[str]:
    """Words a rule lets follow a numeric slot that would themselves be
    read as a digit -- the "warn me if we're about to create command
    structures that cause problems when fuzzy matching" check (user). At
    match time such a word is kept out of
    the digit run (`stop`), but the pilot's own speech is ambiguous there. One line per hazard, for the
    `PUT /rules` response."""
    hazards: list[str] = []
    for rule in rules:
        for pattern in rule.patterns:
            # The required destination disambiguates the spoken mark
            # number from the literal separator in these complete patterns.
            if (
                pattern.pattern
                == "send mark <index:quantity> to <recipient:mark_recipient>"
            ):
                continue
            for slot_name, followers in _slot_followers(pattern.elements, frozenset()):
                for word in sorted(followers):
                    digit = resolve_digit_word(word)
                    if digit is not None:
                        hazards.append(
                            f"{rule.id}: '{word}' after <{slot_name}> "
                            f"sounds like the digit {digit}"
                        )
    return hazards


class CachedRulePromptProvider:
    """A whisper-prompt provider (`server.py`'s `stt_engine` prompt
    callable) that only rebuilds the prompt when `registry.version`
    actually changes (D15) -- the static legacy-vocabulary
    word list the prompt walks never changes at runtime, and the active
    rule set only changes when a `PUT /rules` swaps `registry.rules`
    (via `RuleRegistry.swap`), so rebuilding on every `/transcribe` call
    (one per utterance) bought nothing.

    `build_prompt` is injected -- `whisper_prompt.RulePromptFitter` (the
    prompt fitted inside whisper's 224-token budget) when a
    whisper model is configured, plain `vocabulary.to_prompt` otherwise;
    this class owns only the caching, so it is testable with a plain
    call-count spy rather than needing a live server.

    Keyed by `(version, modes)`: a handover changes which
    rule words may be cut when over budget. Version and modes are read
    before the rules, so a push landing mid-build is rebuilt on the next
    call rather than cached under the new key."""

    def __init__(
        self,
        registry: RuleRegistry,
        build_prompt: Callable[[tuple[CompiledRule, ...], frozenset[str]], str],
    ) -> None:
        self._registry = registry
        self._build_prompt = build_prompt
        self._initialized = False
        self._cached_key: tuple[str | None, frozenset[str]] = (None, frozenset())
        self._cached_prompt = ""

    def __call__(self) -> str:
        key = (self._registry.version, self._registry.modes)
        if not self._initialized or key != self._cached_key:
            self._cached_prompt = self._build_prompt(self._registry.rules, key[1])
            self._cached_key = key
            self._initialized = True
        return self._cached_prompt
