"""The transcript -> candidate-token matcher (`plans/inbound-speech/plan.md`
Decision 4 REVISED -- "the matcher moves to the adapter").

**Why this lives here, not in body-layer.** The vocabulary churns and its
normalisation rules are recogniser-specific (whisper writes "180" for a
spoken "one eight zero", loops short phrases, hears "report" as "record").
Both are facts about `vocabulary.py`/whisper, not about Petrovich's belief
state, so they stay on this side of the seam. `audio-adapter` owns
everything mechanical -- normalise, anchor a verb, fuzzy-match a phrase,
check separation -- and hands body-layer a resolved `{token, match_ratio}`
(plus the extra fields this module adds, see `MatchResult`'s docstring) so
body can decide what to do about it without ever seeing a phrase table.

**The verb anchor fires first, but it is a cheap early-out, not the
primary defence -- and it is deliberately permissive because of that.**
If the first normalised word does not resemble a known command verb,
`match_transcript` stops immediately -- `verb_anchored=False`, no phrase
scoring happens at all -- which is a real saving, but `VERB_ANCHOR_WORDS`
is unavoidably full of ordinary English words this vocabulary's own verbs
happen to be (`look`, `watch`, `report`, `scan`, `say`, `stop`, `cancel`,
`full`), so an anchored verb is common, not rare: `"look at that"`,
`"watch out"`, `"report says otherwise"` all anchor. **The phrase-sequence
score below (`_phrase_match_ratio`) is the real defence** -- it is what
actually rejects those three, because none of them resembles a *word
sequence* this vocabulary knows, even though their first word does. See
that function's docstring for why scoring word sequences rather than
character streams is what makes ordinary sentences fail to score well,
without any hand-tuned floor.

**The two floors (`VERB_FLOOR`, `MATCH_FLOOR`) guard mistakes of very
different cost, and are set accordingly -- read them as a pair, not two
independent knobs.** A false anchor (a word that should not have passed)
costs one extra phrase-scoring pass that almost always rejects it anyway.
A false *rejection* at the anchor is worse and irreversible: it discards
the transcript before phrase scoring -- the actual defence -- ever runs,
so a command the player really spoke silently falls through as free
speech instead of executing. That asymmetry is why `VERB_FLOOR` admits
near misses by sound ("skin bearing 315", a real transcript for "scan
bearing three one five": "skin" sounds 0.90 like "scan"). See
`VERB_FLOOR`'s own comment for the full reasoning and `test_command_matcher.py` for the regression tests pinning
both directions (real mishearings admitted, the adversarial false
positives still rejected end to end).

**`VERB_ANCHOR_WORDS` is derived from `vocabulary.PHRASES`, not
hand-copied.** `_derive_verb_anchor_words` takes the first word of *every*
phrasing of *every* token, so a phrasing added to `PHRASES` is anchorable
without a second edit here. That derivation is a strict superset of
Decision 4 REVISED's prose verb set (`{scan, look, report, watch, cancel,
stop, say, repeat}` plus the wake word and `nevermind`) -- it also picks
up `full` ("full scan"), `what` ("what do you see"), `hey` ("hey
petrovich"), `never` and `disregard` ("never mind" / "disregard").
Keeping the extras is deliberate: excluding `never` would silently break
`"never mind"` -- the alternate spelling that exists because `base.en`
splits a spoken "nevermind" into two words
(`research/2026-09-19-whisper-contract-and-grammar-probe.md`'s wake-word
addendum) -- and the identical argument applies to `hey petrovich`.

**Numeric bearings are parsed before phrase-table lookup, not looked up in
it.** `vocabulary.PHRASES["scan_bearing_deg"]`/`["report_bearing_deg"]`
hold only the *sampled* corpus bearings (12 of 72 legal values, `vocabulary
.py`'s own "Slots, not enumerated phrases" note) -- fuzzy-matching an
arbitrary bearing against that short sample would silently reject most
legal bearings nobody happened to record. `vocabulary.parse_bearing`'s
three-way outcome is threaded straight through: a legal bearing resolves
immediately at `match_ratio=1.0` (the verb already anchored; the digits
either check out or they don't -- there is no "how close" for a bearing);
a *heard*-but-illegal one (not a multiple of five) is a **detected**
recognition error and is deliberately returned as `verb_anchored=True,
token=None` rather than falling through to phrase matching, so the caller
always treats it as "say again", never as an ordinary non-command
transcript and never as a coincidental fuzzy hit on an unrelated phrase.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import pairwise
from typing import Final, Literal

from rule_patterns import (
    FIXED_CALLSIGN_NAME,
    TARGETING_RULE_IDS,
    CompiledRule,
    Element,
    LiteralElement,
    _consume_callsign,
    _expansions,
    command_word_heard,
    continuation_matches,
    leading_word_heard,
    likely_match,
    match_rule_with_ratio,
    partial_match,
    rule_anchor_words,
)
from speech_lexicon import LEXICON
from vocabulary import (
    _CLOCK_WORD_TO_HOUR,
    _NUMBER_WORDS_NOT_DIGITS,
    _WORD_REPAIR_FLOOR,
    DIGIT_SOUND_FLOOR,
    FILLER_WORDS,
    IDENTIFICATION_NOUNS,
    PHRASES,
    RADIO_CALLSIGNS,
    RELATIVE_WORDS,
    SECTOR_WORDS,
    SEPARATION_MIN,
    TOKENS,
    _parse_engage_slots,
    _parse_select_slots,
    _where_slot_count,
    normalize_for_match,
    normalized_phrase_index,
    parse_bearing,
    parse_clock,
    parse_referent,
    parse_report_slots,
    parse_weapon,
    report_verbs,
    resolve_digit_word,
)

#: The floor `_phrase_match_ratio`'s word-sequence score must clear for a
#: phrase to be a candidate at all. This is the cutoff the Stage 1 bench used,
#: and that bench run produced 99.2% top-1
#: accuracy with zero unsafe errors on `small.en` + `--prompt`
#: (`research/2026-09-19-corpus-bench-results.md`). **The bench's own
#: matcher scored whole character strings**, not word sequences, so this
#: figure's provenance is "the cutoff that worked," not "the cutoff
#: measured against this exact scoring function"; it still separates real
#: mishearings from free speech in the cases checked -- see
#: `test_command_matcher.py`'s fixtures.
MATCH_FLOOR: float = 0.6

#: `_WORD_REPAIR_FLOOR` -- the per-word character-ratio floor a heard word
#: not already an exact match must clear to be credited against a
#: remaining phrase word in `_phrase_match_ratio`'s repair pass -- lives in
#: `vocabulary.py` (imported above): `rule_patterns.py` needs the identical
#: floor, and `vocabulary.py` is the one place both modules can import it
#: from without a circular import.

#: In the sound step a garbled stretch earns its sound similarity toward a
#: template's score from here up ("stop what" for "stop watch" 0.67;
#: "scan north" for "scan south" 0.55 earns nothing). Below
#: `_WORD_REPAIR_FLOOR` because that step also needs an anchor
#: (`SOUND_ANCHOR_FLOOR`): one word alone never gets there on credit
#: ("lift" sounds 0.66 like "repeat"). A stretch at or above the anchor
#: floor sounds as the template words do and counts for all the words it
#: spans ("this record" for "disregard" 0.88). The phrase-table step has
#: no anchor, so it keeps `_WORD_REPAIR_FLOOR`.
SOUND_CREDIT_FLOOR: Final[float] = 0.65

#: The verb-anchor floor (Decision 4 Layer 2 step 2): how close by sound a
#: word must be to a command word to let the transcript on to phrase
#: scoring. Lower than a match floor on purpose: a false anchor costs one
#: phrase-scoring pass that still rejects it, a false rejection silently
#: drops a spoken command to free speech. Near misses anchor and ask
#: ("skin"/"scan" 0.90, "tank"/"target" 0.60, "change"/"cancel" 0.62);
#: set on the bench: commands anchored 404/416, free-speech sentences
#: 27/29 (they still reach phrase scoring, which rejects them).
VERB_FLOOR: float = 0.6

#: How close a transcript's opening word must be to `"petrovich"` to count
#: as the wake word. Whisper's own spellings of the name in
#: this repo's probes and logs are `petrovich` and `petrovitch` (0.947);
#: 0.8 also admits `petrowich` (0.889) and `petrovic` (0.941) while
#: leaving out `petro` (0.714), `petrol` (0.667) and `pedro` (0.571).
#: Errs toward waking, as `vocabulary.ROUTING_TOKENS` says it should: a
#: false wake costs a command some brain latency, a missed one sends free
#: speech to the matcher. Not measured against the user's own voice --
#: no clip of the name in his accent exists yet.
WAKE_FLOOR: float = 0.8

_WAKE_WORD = "petrovich"
_WAKE_GREETING = "hey"

#: `SEPARATION_MIN` -- the minimum ratio gap between the best and
#: second-best *distinct* candidates (Decision 4 Layer 2 step 4, "the
#: separation check") before they are treated as genuinely
#: distinguishable rather than ambiguous -- lives in `vocabulary.py`
#: (imported above) for the same reason `_WORD_REPAIR_FLOOR` does (see
#: that comment, two entries up). Not measured for either use -- the
#: bench recorded no case where two different tokens' ratios landed
#: within a hair of each other on the real corpus, so there is no
#: distribution to set this from; picked as a small fraction of
#: `MATCH_FLOOR`'s own scale, revisit once live use produces real
#: near-tie cases.


#: Every `FILLER_WORDS` member that reads as a digit by sound ("to") --
#: passed as `strip_filler`'s own `preserve` for the rule-matching word
#: list in `match_transcript`, so a rule's numeric slot still sees "to" to
#: read as "two" rather than losing it to filler-stripping before
#: `_consume_digit_run` ever runs. Derived from the sound comparison.
_RULE_FILLER_PRESERVE: frozenset[str] = frozenset(
    w for w in FILLER_WORDS if resolve_digit_word(w) is not None
)


def strip_filler(normalized: str, preserve: frozenset[str] = frozenset()) -> str:
    """Drop `FILLER_WORDS`, unless that would empty the transcript.

    Worth stating why this helps as much as it does: `_phrase_match_ratio`
    divides by the **longer** word count, so every filler word a player
    says actively depresses the score of the command they meant. Removing
    them recovers ratio without touching `MATCH_FLOOR` -- "um scan the
    left" goes from 0.500, a rejection, to 1.000, an exact hit, and
    "cancel the task" from 0.500 to 1.000, purely by not counting words
    nobody needs to say.

    The guard against emptying matters for one real case: a transmission
    of nothing but "okay" would otherwise normalise to the empty string
    and take a different path through the matcher than an unmatched word
    does. Leaving it intact keeps it an ordinary no-match.

    `preserve` keeps a named word that would otherwise
    be dropped -- the one real conflict is `"to"`: it is both this
    module's own filler word (the comment above, "scan to the right")
    and it sounds like the digit two. Stripping it before a rule's own digit-run parsing
    ever runs would silently defeat the bench-measured homophone ("heading
    **to** seven zero" -> 270) -- `match_transcript`'s own call for the
    rule-matching word list passes `preserve=_RULE_FILLER_PRESERVE`
    (every digit homophone that is also a filler word) for exactly this
    reason, while every other caller's default empty set strips it,
    including the pinned `"scan to the right"` legacy case."""
    kept = [
        word
        for word in normalized.split()
        if word not in FILLER_WORDS or word in preserve
    ]
    return " ".join(kept) if kept else normalized


def _derive_verb_anchor_words() -> frozenset[str]:
    """Every normalised first word across every phrasing of every token.
    See this module's docstring for why this is derived rather than a
    literal tuple, and why the result is intentionally a superset of
    Decision 4 REVISED's own prose list."""
    words: set[str] = set()
    for token in TOKENS:
        for phrase in PHRASES[token]:
            normalized = normalize_for_match(phrase)
            if normalized:
                words.add(normalized.split()[0])
    return frozenset(words)


#: Computed once at import time (not per call) -- this project's own
#: established lesson about recomputing a pure function of a static table
#: on every hot-path call (`world-model`'s `coordinates.py` Transformer
#: cost). `vocabulary.py`'s tables do not change at runtime.
VERB_ANCHOR_WORDS: frozenset[str] = _derive_verb_anchor_words()

#: Same rationale as `VERB_ANCHOR_WORDS` -- `normalized_phrase_index()` is
#: a pure function of `vocabulary.PHRASES`, rebuilding it on every
#: `match_transcript` call would repeat the same dict-build (and raise
#: for the same collision check) every time for no benefit.
_PHRASE_INDEX: dict[str, str] = normalized_phrase_index()

#: `_PHRASE_INDEX`'s keys, pre-split into word tuples once -- what
#: `_phrase_match_ratio` actually compares against. Splitting is cheap,
#: but there is no reason to redo it on every phrase for every incoming
#: transcript when the phrase table itself is static.
_PHRASE_WORDS: dict[str, tuple[str, ...]] = {
    phrase: tuple(phrase.split())
    for phrase in _PHRASE_INDEX
    if "boresight" not in phrase.split()
}

#: The two tokens that take a numeric-bearing slot (`vocabulary.py`'s
#: "Slots, not enumerated phrases" section) -- `bearing_token ->
#: canonical verb`, used to pick which family a heard "bearing" belongs to
#: by fuzzy verb match rather than exact equality, since `verb` here is
#: already a possibly-misheard first word.
_BEARING_TOKEN_VERBS: dict[str, str] = {
    "scan_bearing_deg": "scan",
    "report_bearing_deg": "report",
}


#: The slotted `report` token's two verbs (`vocabulary.report_verbs`),
#: fuzzy-matched because `verb` here is
#: already a possibly-misheard first word.
_REPORT_VERBS: tuple[str, ...] = report_verbs()


#: `select_target`'s legal verbs (`plans/attack-run/plan.md` Decision
#: 14, "`set|select target <what> <where>`"), fuzzy-matched for the same
#: reason `_REPORT_VERBS` are: `verb` here is already a
#: possibly-misheard first word.
#:
#: **`"target"` itself** -- the user's own verb in his worked examples
#: ("target that/it"), not only this phrase's *noun*, as in "select
#: target". It does not sound like either other verb (0.44 "set", 0.62
#: "select", 0.47 "engage"), so it is listed.
#: Checked ahead of `_ENGAGE_VERBS` in `match_transcript`'s own branch
#: order: this command's position is what makes "target" resolve to
#: *selecting*, matching the user's own worked example ("target that" is
#: the thing just described, not yet attacked).
_SELECT_TARGET_VERBS: tuple[str, ...] = ("select", "set", "target")


#: `engage`'s own verb (Decision 15), fuzzy-matched for the same reason.
#: **The spec's `attack`/`attack-run` synonym is deliberately not
#: admitted** -- see `vocabulary.PHRASES["engage"]`'s own comment for why
#: (a measured verb-anchor collision with a pinned adversarial test).
_ENGAGE_VERBS: tuple[str, ...] = ("engage",)

#: the boresight slot word and `scan`'s verb. The slot
#: is recognised only on the exact normalised word.
#: `_boresight_word_heard` only detects a
#: boresight attempt fuzzy enough to be refused rather than fall
#: through to a bare `engage`.
_BORESIGHT_WORD = "boresight"
_SCAN_VERB = "scan"


def _boresight_word_heard(words: list[str]) -> bool:
    """True when the transcript audibly attempts "boresight": the exact
    word, split as "bore sight"/"bore site", or a word within 0.75
    sequence ratio of it. Detection only -- recognition (the slot, the
    engage) still requires the exact word."""
    if _BORESIGHT_WORD in words:
        return True
    # A truncated or split "bore" must not leave a bare engage or a
    # direction such as "right" for the ordinary slot parser.
    if (
        "bore" in words
        and _verb_anchor_ratio(words[0], frozenset(_ENGAGE_VERBS)) >= VERB_FLOOR
    ):
        return True
    for first, second in pairwise(words):
        if first == "bore" and second in ("sight", "site"):
            return True
    # Length-guarded: bounds the comparison's work on hostile/absurd
    # transcript words; a word this far from "boresight"'s length is not it.
    return any(
        6 <= len(word) <= 15 and LEXICON.similarity(word, _BORESIGHT_WORD) >= 0.75
        for word in words
    )


#: The flight-goal commands (`turn_heading`/`set_speed`/`speed_step`/
#: `set_altitude`/`altitude_step`) are matched by the rule engine
#: (`config/rules/flight.lua`), not a slotted branch here.

#: HVRT's own bare single-word commands -> token, checked as an **exact,
#: whole-transcript** match before any fuzzy step, so a bare direction word
#: never fuzzes onto another command ("right" ~ "sight" is 0.82 by sound). Only a
#: one-word transcript reaches it ("the tanks are on the right" does not).
#: Alternate bare-word spellings of one of `_HVRT_BARE_WORD_TOKENS`'s own
#: exact keys (user: *"'alright' is not a word we use -> map to
#: 'right'"*). Keyed by the *whole* transcript's own word tuple, not a
#: per-word fold: a global normalisation fold (in
#: `vocabulary.normalize_for_match`) would turn the whole transcript into
#: one beginning with "right", exposing this shortcut's own documented
#: "right"~"sight" 0.82 collision (comment above) to every sentence
#: *starting* with "alright"/"all right" ("alright then let's go" ->
#: `point`, measured). Scoping the alias to the exact bare-word transcript
#: keeps the fix to what the bench found, without widening the
#: collision's reach.
_BARE_WORD_ALIASES: dict[tuple[str, ...], str] = {
    ("alright",): "right",
    ("all", "right"): "right",
}

_HVRT_BARE_WORD_TOKENS: dict[str, str] = {
    "left": "hvrt_translate_left",
    "right": "hvrt_translate_right",
    "forward": "hvrt_translate_forward",
    "back": "hvrt_translate_back",
    "hold": "hvrt_hold",
    "up": "hvrt_step_up",
    "down": "hvrt_step_down",
}

#: One slot's resolved value -- a plain scalar, or the `{"kind": ...,
#: ...}` tagged table a union slot type (`speed_target`, and D7's planned
#: `direction`/`origin`) resolves to. `rule_patterns._consume_speed_target`'s
#: own docstring is where this tagged shape is declared; this alias is
#: this module's own copy of "what a slot value may be" so
#: `MatchResult.slots`/`_match_rules`'s own filter admit it rather than
#: silently dropping it.
SlotValue = int | str | dict[str, object]


@dataclass(frozen=True)
class MatchResult:
    """What `match_transcript` hands the caller (body-layer, via the
    transcript queue) about one transcript.

    `verb_anchored` and `ambiguous` are not part of Decision 4 REVISED's
    two-field `{token, match_ratio}` seam-table shorthand, but that
    shorthand collapses three behaviourally distinct outcomes -- "not a
    command attempt at all" (fall through to the existing typed-text
    path), "a command attempt that resolved to nothing" (say again), and
    "two different commands, equally plausible" (ask, never guess) -- onto
    the same `token=None`. A caller cannot tell those apart from `token`/
    `match_ratio` alone without a fragile convention over `match_ratio`'s
    magnitude, so this module carries the two flags explicitly:

    - `verb_anchored=False` -> not a command attempt (`token` is always
      `None`, `match_ratio` always `0.0`). The caller's job, not this
      module's: fall through to whatever handles ordinary typed/free
      speech.
    - `verb_anchored=True, ambiguous=True` -> `token` names the
      *best* candidate (needed so the caller can describe it in a confirm
      question) but the separation check failed; never treat this as a
      silent pick.
    - `verb_anchored=True, token=None, ambiguous=False` -> a command was
      clearly attempted (a verb anchored) and nothing else resolved
      (no phrase cleared `MATCH_FLOOR`, or a heard bearing was not a
      multiple of five) -- always "say again", never a fallthrough.
    - `verb_anchored=True, token=<X>, ambiguous=False` -> a genuine single
      candidate; the caller combines `match_ratio` with its own STT
      confidence to choose act/confirm/say-again.

    `slots` (`plans/watch-reporting/plan.md` Decision 2b-i) holds every
    value parsed for a token rather than enumerated as a phrase, in one
    dict: e.g. `"bearing_degrees"` for `scan_bearing_deg`/
    `report_bearing_deg`, `"descriptor"`/`"clock"`/`"range_km"` for
    `follow`. `None` (the default) means no slots were parsed -- the
    common case."""

    token: str | None
    match_ratio: float
    verb_anchored: bool
    ambiguous: bool = False
    #: `Mapping`, not `dict` -- covariant in the value type, so every
    #: existing `_parse_*_slots` branch's own `dict[str, int | str]`
    #: construction (every slot but `speed_target`'s) needs no change to
    #: satisfy this field's widened `SlotValue` (mypy's own suggestion:
    #: `dict` is invariant).
    slots: Mapping[str, SlotValue] | None = None
    #: `plans/brain-tool-calls/plan.md` D4's wire note -- set from the same
    #: `opens_with_wake_word` check that already forces `verb_anchored=
    #: False` below, so body-layer can route a wake-prefixed utterance to
    #: the brain even though it carries no command token. `False` for
    #: every other outcome, including the "not a command attempt, no wake
    #: word" case -- those two are both `verb_anchored=False` but only one
    #: of them is addressed.
    addressed: bool = False
    #: `rule_patterns.partial_match`: a command whose fixed words were all
    #: heard but a value was not (what was kept, what is missing, how to ask
    #: for it). Only when nothing resolved.
    partial: Mapping[str, object] | None = None
    #: `rule_patterns.continuation_matches`: every way this
    #: transcript could be part of a long command, for body-layer to merge
    #: into a command it is holding. Only when no rule matched as heard.
    continuations: tuple[Mapping[str, object], ...] = ()
    #: Which step of the repair order produced `token`: `"exact"` (a rule or phrase as heard, step 2), `"likely"` (a
    #: rule with one fixed word mis-heard, step 3a) or `"sound"` (a phrase by
    #: sound, step 3b). `None` when nothing resolved. For the speech log
    #: only, so it takes no part in equality.
    match_step: str | None = field(default=None, compare=False)
    #: On an `ambiguous` step-3 result, the
    #: commands that tied, each `{"token", "slots", "word"}` where `word` is
    #: what tells it from the others ("scan" / "report"), so body-layer can
    #: ask "which one?" instead of a yes/no confirm. Empty for ties on the
    #: exact path, which keep the yes/no confirm.
    alternatives: tuple[Mapping[str, object], ...] = ()
    #: Step 4 -- when nothing resolved, no partial and no tie:
    #: the template lines offered to the brain's small model, each
    #: `{"id", "line", "token", "slots"[, "partial"]}` (`template_pick`).
    #: Empty otherwise. For body-layer to post, so no part of equality.
    pick_candidates: tuple[Mapping[str, object], ...] = field(default=(), compare=False)
    radio_addressee: int | Literal["flight"] | None = None


def opens_with_wake_word(words: list[str]) -> bool:
    """Whether a normalised, filler-stripped transcript begins with
    `"petrovich"` or `"hey petrovich"` -- the tier discriminator
    (`vocabulary.ROUTING_TOKENS`). Only the opening counts (user:
    *"Petrovich later in the sentence does not trigger that."*)"""
    if words and words[0] == _WAKE_GREETING:
        words = words[1:]
    return bool(words) and LEXICON.similarity(words[0], _WAKE_WORD) >= WAKE_FLOOR


def _verb_anchor_ratio(
    verb: str, anchor_words: frozenset[str] = VERB_ANCHOR_WORDS
) -> float:
    """Best fuzzy ratio between `verb` and any word in `anchor_words`
    (`VERB_ANCHOR_WORDS` by default). `0.0` if the set is somehow empty
    (never true in practice; guards the `max()` call rather than
    asserting). `anchor_words` is overridable (D8: "`VERB_
    ANCHOR_WORDS` becomes legacy union active rules") so `match_
    transcript`'s own gate can widen it per call without mutating the
    module-level constant every other caller still reads unchanged."""
    return max(
        (LEXICON.similarity(verb, candidate) for candidate in anchor_words),
        default=0.0,
    )


def _match_rules(
    rules: tuple[CompiledRule, ...], words: list[str]
) -> MatchResult | None:
    """Tries every active rule's own pattern(s) against `words` (full-
    consumption match, `rule_patterns.match_rule_with_ratio` -- D24: a
    rule may carry more than one pattern, and this tries every one of
    them, picking the best), returning `None` if none matches.

    **D13**: a match's own `match_ratio` is the mean of each
    literal/word-set position's own word-repair ratio (`rule_patterns.py`'s
    own literal and word-set fuzz). The best-scoring match wins; a
    *second* match within `SEPARATION_MIN` of the best is
    `ambiguous=True` (the same disposition two legacy phrases at a
    near-tie get, D13's "Ratio and the tie-break"). **A second,
    independent source of `ambiguous=True`**: the winning match's own
    `WordSetElement` resolution can itself be a near-tie (two
    alternatives, e.g. "left"/"right", too close to call) with no second
    *rule* competing at all -- `match_pattern_with_ratio`'s own third
    return value carries that, and it is folded in here rather than
    discarded, so a single-rule, single-candidate transcript can still
    come back ambiguous. Ties on ratio break by rule id (sorted), for
    determinism -- without sorting the whole `rules` tuple up front (D15:
    no per-transcript sort)."""
    matches: list[tuple[CompiledRule, dict[str, object], float, bool]] = []
    for rule in rules:
        result = match_rule_with_ratio(rule, words)
        if result is not None:
            slots, ratio, word_set_ambiguous = result
            matches.append((rule, slots, ratio, word_set_ambiguous))
    step = "exact"
    likely_elements: dict[str, tuple[Element, ...]] = {}
    if not matches:
        step = "likely"
        # No rule matched as heard, so try each rule as its *likely*
        # template -- fixed words may be mis-heard, values may not (long
        # and short rules alike). The same tie-break below applies.
        for rule in rules:
            likely = likely_match(rule, words)
            if likely is not None:
                matches.append((rule, likely.slots, likely.ratio, likely.ambiguous))
                likely_elements[rule.id] = likely.elements
    if not matches:
        return None
    matches.sort(key=lambda m: (-m[2], m[0].id))
    rule, slots, ratio, ambiguous = matches[0]
    alternatives: tuple[Mapping[str, object], ...] = ()
    if len(matches) > 1:
        second_ratio = matches[1][2]
        if (ratio - second_ratio) < SEPARATION_MIN:
            ambiguous = True
            if step == "likely":
                alternatives = _rule_alternatives(
                    [(m[0], m[1]) for m in matches if ratio - m[2] < SEPARATION_MIN]
                )
    if (
        step == "likely"
        and not ambiguous
        and not leading_word_heard(likely_elements[rule.id], words)
    ):
        return None
    # `isinstance(value, (int, str, dict))` -- a union slot's own tagged
    # table (`speed_target`'s `{"kind": ..., ...}`, `SlotValue`'s own
    # comment) must pass, not be silently dropped: every `SLOT_TYPES`
    # consume function only ever returns `int`/`str`/a flat `dict`, so
    # this is exactly the real value set.
    typed_slots: dict[str, SlotValue] = {
        name: value
        for name, value in slots.items()
        if isinstance(value, (int, str, dict))
    }
    return MatchResult(
        token=rule.id,
        match_ratio=ratio,
        verb_anchored=True,
        ambiguous=ambiguous,
        slots=typed_slots or None,
        match_step=step,
        alternatives=alternatives,
    )


def _rule_literals(rule: CompiledRule) -> list[str]:
    """Every fixed word of a rule's first pattern, in order."""
    return [
        element.word
        for element in rule.patterns[0].elements
        if isinstance(element, LiteralElement)
    ]


def _distinguishing_words(word_lists: Sequence[Sequence[str]]) -> list[str] | None:
    """For each candidate, its first word no other candidate has -- what
    the pilot would say to pick it. `None` if any candidate has none."""
    picked: list[str] = []
    for index, words in enumerate(word_lists):
        others = {w for j, other in enumerate(word_lists) if j != index for w in other}
        word = next((w for w in words if w not in others), None)
        if word is None:
            return None
        picked.append(word)
    return picked


def _rule_alternatives(
    tied: list[tuple[CompiledRule, dict[str, object]]],
) -> tuple[Mapping[str, object], ...]:
    """`MatchResult.alternatives` for likely-matched rules that tied."""
    words = _distinguishing_words([_rule_literals(rule) for rule, _ in tied])
    if words is None:
        return ()
    return tuple(
        {
            "token": rule.id,
            "slots": {
                k: v for k, v in slots.items() if isinstance(v, (int, str, dict))
            },
            "word": word,
        }
        for (rule, slots), word in zip(tied, words, strict=True)
    )


def _bearing_verb_token(verb: str) -> str | None:
    """Which bearing-slot family `verb` belongs to (`scan_bearing_deg` /
    `report_bearing_deg`), by fuzzy match against `_BEARING_TOKEN_VERBS`'
    canonical verbs, or `None` if it fits neither well enough (e.g. "watch
    bearing 090" -- no `watch`-verb bearing slot exists in this
    vocabulary)."""
    best_token: str | None = None
    best_ratio = 0.0
    for token, canonical in _BEARING_TOKEN_VERBS.items():
        ratio = LEXICON.similarity(verb, canonical)
        if ratio > best_ratio:
            best_ratio = ratio
            best_token = token
    if best_ratio < VERB_FLOOR:
        return None
    return best_token


def _phrase_match_ratio(
    heard_words: tuple[str, ...], phrase_words: tuple[str, ...]
) -> float:
    """Score `heard_words` against one known `phrase_words`, as a
    **word-sequence** measure rather than a character-stream one:
    `difflib.SequenceMatcher` over the two *normalised strings*, i.e.
    character by character, scores prefix/character overlap between
    arbitrary sentences and a 2-3 word phrase table with no notion of
    word count at all. `match_transcript("look at that")` scores 0.727
    against `scan_ahead` ("look ahead") that way and clears
    `MATCH_FLOOR`, which is a false command execution, not spurious noise: `"look"`, `"watch"`,
    `"report"`, `"scan"`, `"say"`, `"stop"`, `"cancel"` and `"full"` are
    all both real verbs in this vocabulary and ordinary English words a
    pilot would say without meaning to command anything.

    Commands are word sequences; scoring them as one is what makes an
    unrelated sentence fail to resemble a 2-3 word phrase, without any
    hand-tuned floor beyond `_WORD_REPAIR_FLOOR` below. The algorithm
    (verified against a real false-positive/real-mishearing fixture set
    -- see `test_command_matcher.py`):

    1. `difflib.SequenceMatcher` over the two **word lists** -- each
       word `heard_words`/`phrase_words` share in the same relative
       order (an "equal" opcode) scores `1.0`.
    2. Within each remaining `"replace"` opcode of *equal length* on both
       sides, each heard word is credited by its own sound similarity
       to the phrase word at the same position, but only if it clears
       `_WORD_REPAIR_FLOOR` -- a positional repair
       ("watch" heard as "wach"), not a search across every remaining
       phrase word for whichever one happens to look similar (that
       broader search lets long irrelevant sentences inflate their score
       via coincidental short-word overlaps).
       Unequal-length `"replace"` blocks, and every `"insert"`/`"delete"`
       opcode, contribute nothing: there is no well-defined "same
       position" to repair when the two sides padded differently, and
       extra or missing words are exactly what should count against a
       match, not be quietly reconciled away.
    3. Total score divided by `max(len(heard_words), len(phrase_words))`
       -- so a short phrase buried in a long sentence, or a long
       ramble scored against a short phrase, is penalised by the extra
       words either side carries, not just credited for what happened
       to line up.
    """
    matcher = difflib.SequenceMatcher(None, heard_words, phrase_words)
    score = 0.0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            score += i2 - i1
        elif tag == "replace" and (i2 - i1) == (j2 - j1):
            for offset in range(i2 - i1):
                word_ratio = LEXICON.similarity(
                    heard_words[i1 + offset], phrase_words[j1 + offset]
                )
                if word_ratio >= _WORD_REPAIR_FLOOR:
                    score += word_ratio
    return score / max(len(heard_words), len(phrase_words))


# ---------------------------------------------------------------------------
# Step 3b -- a phrase-table command by sound, for a short command STT
# garbled past the word-sequence score ("and develop a clock" for "scan
# twelve o'clock"). Runs only when nothing else resolved and no rule
# partial was found. Numbers are never read from the sound of the whole
# phrase (user: *"all digits and digit matching from digit specific ...
# logic"*): the scored words are the non-number ones, and the only value
# it guesses is a clock hour, by sound (U1).
# `plans/bl-b171-short-fuzzy/plan.md`.
# ---------------------------------------------------------------------------

#: A phrase must score at least this by sound to act. Set against every
#: logged say-again (corpus test): keeps "you can", "lock it", "kind of
#: life" out. A
#: matching constant: no tuning loader in this subproject.
SOUND_PHRASE_FLOOR: Final[float] = 0.6

#: A garbled stretch sounding at least this much like the template's words
#: anchors a sound match as an exactly heard word does ("scans out" for
#: "scan south" 0.96; "you can" for "full scan" 0.58 does not).
SOUND_ANCHOR_FLOOR: Final[float] = 0.85

#: A guessed clock hour must sound at least this much like its name, as a
#: digit must (unrelated words reach 0.5-0.75 by sound: "blorp" 0.61
#: four), and lead the next-closest hour by the margin; otherwise "say
#: again clock".
HOUR_GUESS_FLOOR: Final[float] = DIGIT_SOUND_FLOOR
HOUR_GUESS_MARGIN: Final[float] = 0.1

#: Families whose numbers are values read by step 1 (U3): never by sound.
_HOUR = "<hour>"
_OCLOCK = "o'clock"

#: Every clock hour by name, for guessing a garbled hour by sound (U1).
_HOUR_NAMES: dict[int, str] = {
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


def _is_number(word: str) -> bool:
    return (
        word.isdigit()
        or word in _NUMBER_WORDS_NOT_DIGITS
        or resolve_digit_word(word) is not None
    )


SoundTemplates = dict[tuple[str, ...], dict[int | None, str]]


def _add_template(templates: SoundTemplates, words: list[str], token: str) -> None:
    """A clock hour before "o'clock" becomes `_HOUR` (one template per
    family, hour -> token); a wording with any other number word is left
    out (step 1 owns numbers)."""
    hour: int | None = None
    if _OCLOCK in words:
        k = words.index(_OCLOCK)
        if k > 0 and words[k - 1] in _CLOCK_WORD_TO_HOUR:
            hour = _CLOCK_WORD_TO_HOUR[words[k - 1]]
            words = [*words[: k - 1], _HOUR, *words[k:]]
    if any(_is_number(w) for w in words if w != _HOUR):
        return
    templates.setdefault(tuple(words), {}).setdefault(hour, token)


def _build_sound_templates(rules: Sequence[CompiledRule]) -> SoundTemplates:
    """The routing phrases and every all-fixed-word wording of an installed
    rule (optionals expanded). A wording with a value is never one: a sound
    match would act on the bare token. Targeting rules are exact-only."""
    templates: SoundTemplates = {}
    for phrase, phrase_words in _PHRASE_WORDS.items():
        _add_template(templates, list(phrase_words), _PHRASE_INDEX[phrase])
    for rule in rules:
        if rule.id in TARGETING_RULE_IDS:
            continue
        for pattern in rule.patterns:
            for flat in _expansions(pattern.elements):
                if flat and all(isinstance(e, LiteralElement) for e in flat):
                    words = [e.word for e in flat if isinstance(e, LiteralElement)]
                    _add_template(templates, words, rule.id)
    return templates


_sound_templates_cache: tuple[Sequence[CompiledRule], SoundTemplates] | None = None


def _sound_templates(rules: Sequence[CompiledRule]) -> SoundTemplates:
    """Built once per installed rule set: the server replaces the whole
    rules tuple on `PUT /rules`, so identity is the version."""
    global _sound_templates_cache
    if _sound_templates_cache is None or _sound_templates_cache[0] is not rules:
        _sound_templates_cache = (rules, _build_sound_templates(rules))
    return _sound_templates_cache[1]


def _sound_words(text: str) -> list[str]:
    """Normalised, filler-stripped words with "a clock"/"clock" folded onto
    "o'clock" -- STT writes the "o'" as the article "a" ("develop a clock")."""
    folded: list[str] = []
    for word in normalize_for_match(text).split():
        if word == "clock":
            if folded and folded[-1] in ("a", "o", "oh", "of"):
                folded.pop()
            word = _OCLOCK
        folded.append(word)
    return strip_filler(" ".join(folded)).split()


def _sound_score(
    heard: Sequence[str], template: Sequence[str], require_anchor: bool = True
) -> float:
    """Word-aligned: equal words count 1; any other aligned stretch counts its
    sound similarity per template word when >= `SOUND_CREDIT_FLOOR`. Zero
    unless a non-number word was heard exactly or nearly so
    (`SOUND_ANCHOR_FLOOR`: "scans out" for "scan south") -- what keeps "fly
    heading seven zero" from scoring as a scan and "you can" from "full
    scan" (0.58). A stretch at the anchor floor counts for every word it
    spans ("this record" is "disregard"); the score divides by every word
    so credited, so it never passes 1 and an exactly heard phrase ranks
    first. Step 4 (template pick) drops the anchor
    (`require_anchor=False`): there the score only ranks what the model is
    offered, and the model decides."""
    matcher = difflib.SequenceMatcher(None, list(heard), list(template), autojunk=False)
    score = 0.0
    credited = 0
    anchored = False
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            score += i2 - i1
            credited += i2 - i1
            anchored = anchored or any(
                w != _HOUR and not _is_number(w) for w in heard[i1:i2]
            )
        elif i2 > i1 and j2 > j1:
            ratio = LEXICON.similarity(heard[i1:i2], template[j1:j2])
            if ratio >= SOUND_ANCHOR_FLOOR:
                score += ratio * max(i2 - i1, j2 - j1)
                credited += max(i2 - i1, j2 - j1)
            elif ratio >= SOUND_CREDIT_FLOOR:
                score += ratio * (j2 - j1)
                credited += j2 - j1
            anchored = anchored or (
                ratio >= SOUND_ANCHOR_FLOOR
                and any(w != _HOUR and not _is_number(w) for w in template[j1:j2])
            )
    if require_anchor and not anchored:
        return 0.0
    return score / max(len(heard), len(template), credited)


def _resolve_hour(word: str | None, hours: Sequence[int]) -> int | None:
    """Step 1 first (a clock word, or a digit by sound), then U1's guess:
    the hour whose name sounds closest, if it leads clearly."""
    if word is None:
        return None
    if word in _CLOCK_WORD_TO_HOUR:
        hour = _CLOCK_WORD_TO_HOUR[word]
        return hour if hour in hours else None
    digit = resolve_digit_word(word)
    if digit is not None:
        return int(digit) if int(digit) in hours else None
    names = {_HOUR_NAMES[h]: h for h in hours}
    picked = LEXICON.pick(word, names, HOUR_GUESS_FLOOR, HOUR_GUESS_MARGIN)
    return None if picked is None else names[picked[0]]


@dataclass(frozen=True)
class SoundCandidate:
    """One phrase-table template scored by sound -- the ranking
    step 4 (template pick) takes its candidate templates from."""

    template: tuple[str, ...]
    score: float
    #: The token, or `None` when the template's hour could not be read.
    token: str | None


def rank_sound_candidates(
    words: Sequence[str],
    rules: Sequence[CompiledRule],
    require_anchor: bool = True,
) -> list[SoundCandidate]:
    """Every template, best first, with its score over `words`."""
    ranked: list[SoundCandidate] = []
    oclock_at = words.index(_OCLOCK) if _OCLOCK in words else None
    for template, by_hour in _sound_templates(rules).items():
        if _HOUR in template:
            if oclock_at is None:
                continue
            hour_word = words[oclock_at - 1] if oclock_at > 0 else None
            heard = (
                list(words[: oclock_at - 1]) + [_HOUR] + list(words[oclock_at:])
                if hour_word is not None
                else list(words[:oclock_at]) + [_HOUR] + list(words[oclock_at:])
            )
            hours = sorted(h for h in by_hour if h is not None)
            hour = _resolve_hour(hour_word, hours)
            token = by_hour[hour] if hour is not None else None
            score = _sound_score(heard, template, require_anchor)
        else:
            token = by_hour[None]
            score = _sound_score(words, template, require_anchor)
        ranked.append(SoundCandidate(template, score, token))
    ranked.sort(key=lambda c: (-c.score, c.template))
    return ranked


def _sound_phrase_match(text: str, rules: Sequence[CompiledRule]) -> MatchResult | None:
    """Step 3b. `None` when nothing clears `SOUND_PHRASE_FLOOR`. A rival
    with a *different first word* within `SEPARATION_MIN` makes the result
    ambiguous with `alternatives` (U2); a same-first-word rival never
    blocks. A clear command whose hour cannot be read becomes a short
    partial -- "say again clock"."""
    words = _sound_words(text)
    if not words:
        return None
    ranked = rank_sound_candidates(words, rules)
    if not ranked or ranked[0].score < SOUND_PHRASE_FLOOR:
        return None
    best = ranked[0]
    # A rival is a different command said with a different first word:
    # "scan eleven" never blocks "scan twelve" (U1), and synonyms ("follow"
    # / "watch nearest air defence", one token) are not a choice.
    rival = next(
        (
            c
            for c in ranked[1:]
            if c.template[0] != best.template[0]
            and (c.token is None or c.token != best.token)
        ),
        None,
    )
    if best.token is None:
        if rival is not None and best.score - rival.score < SEPARATION_MIN:
            return None
        return MatchResult(
            token=None,
            match_ratio=0.0,
            verb_anchored=True,
            partial={
                "rule": next(iter(_sound_templates(rules)[best.template].values())),
                "holdable": False,
                "missing": ["clock"],
                "held": {},
                "label": "clock",
                "lead": [],
                "garbled": [],
            },
        )
    if rival is not None and best.score - rival.score < SEPARATION_MIN:
        if rival.token is None:
            return None
        words_each = _distinguishing_words([best.template, rival.template])
        if words_each is None:
            return None
        return MatchResult(
            token=best.token,
            match_ratio=best.score,
            verb_anchored=True,
            ambiguous=True,
            match_step="sound",
            alternatives=tuple(
                {"token": c.token, "slots": {}, "word": w}
                for c, w in zip((best, rival), words_each, strict=True)
            ),
        )
    if not command_word_heard(best.template[0], words):
        return None
    return MatchResult(
        token=best.token,
        match_ratio=best.score,
        verb_anchored=True,
        match_step="sound",
    )


def _match_boresight(words: list[str], rules: tuple[CompiledRule, ...]) -> MatchResult:
    """Consume the entire command before repair, sound or template fallback."""
    verb, *tail = words
    slots: dict[str, int | str] = {"boresight": True}
    token = None
    if verb == "engage":
        weapon = parse_weapon(" ".join(tail))
        if tail == [_BORESIGHT_WORD]:
            token = "engage"
        elif weapon and tail in (
            [_BORESIGHT_WORD, weapon],
            [_BORESIGHT_WORD, "with", weapon],
        ):
            token = "engage"
            slots["weapon"] = weapon
    elif tail in ([_BORESIGHT_WORD], ["target", _BORESIGHT_WORD]):
        # A fuzzy engage must never become a selection or scan.
        scan = LEXICON.similarity(verb, _SCAN_VERB)
        select_verbs = ("target",) if len(tail) == 1 else ("select", "set")
        select = _verb_anchor_ratio(verb, frozenset(select_verbs))
        engage = LEXICON.similarity(verb, "engage")
        if scan >= VERB_FLOOR and scan > max(select, engage) and len(tail) == 1:
            if _exact_rule_id(rules, ["scan", "boresight"], "scan_boresight".__eq__):
                token = "scan_boresight"
        elif (
            select >= VERB_FLOOR
            and select > max(scan, engage)
            and (verb not in _SELECT_TARGET_VERBS or verb in select_verbs)
        ):
            token = "select_target"
    if token in {"select_target", "engage"}:
        canonical = words
        if token == "select_target" and verb not in _SELECT_TARGET_VERBS:
            canonical = ["target" if len(tail) == 1 else "set", *tail]
        if not any(
            rule.id == token
            and (result := match_rule_with_ratio(rule, canonical))
            and result[1] == 1.0
            for rule in rules
        ):
            token = None
    if token is None:
        return MatchResult(
            token=None,
            match_ratio=0.0,
            verb_anchored=_verb_anchor_ratio(
                verb, VERB_ANCHOR_WORDS | rule_anchor_words(rules)
            )
            >= VERB_FLOOR,
        )
    return MatchResult(
        token=token,
        match_ratio=1.0,
        verb_anchored=True,
        slots=slots,
        match_step="exact",
    )


def _direction_match(
    text: str, words: list[str], rules: tuple[CompiledRule, ...]
) -> MatchResult | None:
    """Keep disabled commands and detected errors out of all recovery paths."""
    if not words or opens_with_wake_word(words):
        return None
    clean = words[:-1] if words[-1] == "petrovich" else words
    rejected = MatchResult(token=None, match_ratio=0.0, verb_anchored=True)
    verb = words[0]
    # The slot parsers keep only the first value per frame. Reject
    # competing scan directions before repair can discard either one.
    if verb == "scan":
        heard = set(clean)
        if (
            len(heard.intersection(SECTOR_WORDS)) > 1
            or len(heard.intersection(RELATIVE_WORDS)) > 1
            or (
                heard.intersection({"o'clock", "clock"})
                and len(heard.intersection(_CLOCK_WORD_TO_HOUR)) > 1
            )
        ):
            return rejected
    if (
        len(clean) > 1
        and clean[1] == "bearing"
        and (token := _bearing_verb_token(verb))
    ):
        # Parse before filler stripping: "to" in a digit run can mean two.
        degrees = parse_bearing(text).degrees
        if degrees is None or parse_report_slots(text):
            return rejected
        tail = clean[2:]
        if tail and tail[-1] in ("degree", "degrees"):
            tail = tail[:-1]
        if any(resolve_digit_word(word) is None for word in tail):
            return rejected
        clean = [_BEARING_TOKEN_VERBS[token], "bearing", str(degrees)]
    elif (
        verb == "scan"
        and len(clean) >= 2
        and clean[1] in _CLOCK_WORD_TO_HOUR
        and clean[2:] in ([], ["clock"], ["a", "clock"])
    ):
        clean = [*clean[:2], "o'clock"]
    elif (
        verb in ("scan", *_REPORT_VERBS)
        and (
            ("bearing" in clean)
            or ({"o'clock", "clock"}.intersection(clean) and parse_clock(text) is None)
            or (len(clean) > 1 and _is_number(clean[1]) and parse_clock(text) is None)
        )
        or verb in ("scan", *_REPORT_VERBS)
        and _where_slot_count(parse_report_slots(text) or {}) > 1
    ):
        return rejected
    elif not _direction_phrase(clean, rules):
        return None
    result = _match_rules(rules, clean) if rules else None
    return result if result and result.match_ratio == 1 else rejected


def _targeting_match(
    text: str, words: list[str], rules: tuple[CompiledRule, ...]
) -> MatchResult | None:
    """Resolve known targeting phrases only against installed patterns."""
    if not words or opens_with_wake_word(words):
        return None
    clean = words[:-1] if words[-1] == "petrovich" else words
    # The watch phrase historically treats a trailing "contact" as filler.
    if clean in (["watch", "nearest", "contact"], ["follow", "nearest", "contact"]):
        clean = clean[:-1]
    verb = clean[0]
    token = _exact_rule_id(rules, clean, TARGETING_RULE_IDS.__contains__)
    if token is None:
        if verb == "follow" or (verb == "watch" and parse_referent(text)):
            token = "follow"
        elif verb in _SELECT_TARGET_VERBS and "target" in clean:
            token = "select_target"
        elif verb == "set" and any(w in IDENTIFICATION_NOUNS for w in clean[1:]):
            token = "set_identification"
        elif verb in ("group", "step", "engage"):
            token = {"group": "choose_group", "step": "step", "engage": "engage"}[verb]
    if token is None:
        return None
    rejected = MatchResult(token=None, match_ratio=0.0, verb_anchored=True)
    if clean == ["engage", "target"] and words[-1] == "petrovich":
        return rejected
    parsed = (
        _parse_select_slots(text)
        if token == "select_target"
        else _parse_engage_slots(text)
        if token == "engage"
        else None
    )
    if parsed and _where_slot_count(parsed) + ("mark" in parsed) > 1:
        return rejected
    candidates = tuple(rule for rule in rules if rule.id == token)
    # Some qualifiers contain ordinary filler words, such as "triple A".
    # Try the original tail before using the filler-stripped wording.
    raw = normalize_for_match(text).split()
    if raw[-1] == "petrovich":
        raw = raw[:-1]
    result = _match_rules(candidates, raw)
    if result is None and raw != clean:
        result = _match_rules(candidates, clean)
    return result or rejected


def match_transcript(
    text: str,
    rules: tuple[CompiledRule, ...] | None = None,
    anchor_words: frozenset[str] | None = None,
) -> MatchResult:
    """`_with_repair_fields`, then the phrase-by-sound pass when nothing
    resolved, no rule partial was found, and the clip is not addressed to
    Petrovich by name; when that finds nothing either, the step-4
    template-pick candidates."""
    words = strip_filler(normalize_for_match(text)).split()
    if _boresight_word_heard(words) and not opens_with_wake_word(words):
        return _match_boresight(words, rules or ())
    direct = _direction_match(text, words, rules or ())
    if direct is None:
        direct = _targeting_match(text, words, rules or ())
    if direct is not None:
        return direct
    result = _with_repair_fields(text, rules, anchor_words)
    if (
        result.addressed
        or result.token is not None
        or result.ambiguous
        or result.partial is not None
    ):
        return result
    if _direction_phrase(words, rules or ()):
        return result
    sound = _sound_phrase_match(text, rules or ())
    if sound is not None:
        return replace(sound, continuations=result.continuations)
    # Imported here: `template_pick` builds on this module's sound ranking.
    from template_pick import build_candidates, to_wire

    return replace(result, pick_candidates=to_wire(build_candidates(text, rules or ())))


def _radio_address_word(word: str) -> bool:
    return (
        word in ("flight", "zero")
        or word in RADIO_CALLSIGNS
        or word in _NUMBER_WORDS_NOT_DIGITS
        or word.isdecimal()
    )


def _literal_radio_number(text: str) -> bool:
    """Keep punctuation from turning a signed or fractional address into a callsign."""
    for word in text.split():
        normalized = normalize_for_match(word)
        if normalized in FILLER_WORDS and normalized not in _RULE_FILLER_PRESERVE:
            continue
        prefix = word[:-1] if word[-1] in ",.:!?" else word
        if any(char.isnumeric() for char in prefix):
            return prefix.isdecimal()
        return bool(normalized)  # A spoken number, or stray punctuation before one.
    return False


def _literal_channel_value(text: str, *, named_radio: bool) -> bool:
    """Keep punctuation from joining, signing or changing a preset number."""
    raw = text.casefold()
    channel = re.search(r"\bchannel\b", raw)
    if channel is None:
        return False
    after_channel = raw[channel.end() :]
    radio = re.search(r"\br(?=\W|\d)", after_channel)
    if named_radio != (radio is not None):
        return False
    value = after_channel if radio is None else after_channel[: radio.start()]
    # Clauses can be separated by speech punctuation. Require unsigned
    # words or decimal numerals within the channel value itself.
    match = re.fullmatch(
        r"\s*(?:[,:.!?]+\s+)?([^\W_]+(?:\s+[^\W_]+)*)[\s,:.!?]*",
        value,
    )
    return match is not None and all(
        word.isdecimal() or not any(char.isnumeric() for char in word)
        for word in match[1].split()
    )


def _dragonfly_address(
    text: str, words: list[str]
) -> tuple[int | Literal["flight"], list[str]] | None:
    address = _consume_callsign(words, 0, frozenset())
    if address is None:
        return None
    callsign, end = address
    # Match the raw tokens too, since normalization removes punctuation
    # that could turn an invalid address into a valid one.
    raw_prefix = text.split(maxsplit=end)[:end]
    if len(raw_prefix) != end:
        return None
    raw_prefix[-1] = raw_prefix[-1].rstrip(",.:!?")
    if not all(re.fullmatch(r"[A-Za-z0-9]+", word) for word in raw_prefix):
        return None
    if normalize_for_match(" ".join(raw_prefix)).split() != words[:end]:
        return None

    suffix = callsign.removeprefix(FIXED_CALLSIGN_NAME + "1")
    if not suffix:
        return "flight", words[end:]
    if suffix == "0":
        return None
    return int(suffix), words[end:]


def match_radio_transcript(text: str, rules: tuple[CompiledRule, ...]) -> MatchResult:
    """Read the flight address, then match the radio rules as heard or
    as their likely template (`_match_rules`). Recognize the bare repeat
    request directly. None of the intercom's
    routing, legacy commands, sound phrases or template picks apply -- those
    are Petrovich's, and a radio call is for the wingmen. Nothing matched is
    a plain miss: body-layer drops it."""
    if text.lstrip().casefold().startswith(FIXED_CALLSIGN_NAME):
        text = re.sub(r"([,.:!?])(?=[A-Za-z])", r"\1 ", text)
    normalized = normalize_for_match(text)
    if normalized.split() == ["say", "again"]:
        return MatchResult("radio_say_again", 1.0, True)
    words = strip_filler(normalized, preserve=_RULE_FILLER_PRESERVE).split()
    miss = MatchResult(token=None, match_ratio=0.0, verb_anchored=False)
    if not words:
        return miss
    first, *tail = words
    addressee: int | Literal["flight"] | None = None
    if first.startswith(FIXED_CALLSIGN_NAME):
        resolved = _dragonfly_address(text, words)
        if resolved is None:
            return miss
        addressee, tail = resolved
    elif first == "flight":
        addressee = "flight"
        if not tail:
            return MatchResult("radio_check_in", 1.0, True, radio_addressee=addressee)
    elif first in RADIO_CALLSIGNS:
        addressee = RADIO_CALLSIGNS[first]
    elif first.isdecimal():
        if len(first) > 2 or not 1 <= int(first) <= 16:
            return miss
        addressee = int(first)
    elif _radio_address_word(first):
        return miss
    elif first.isalpha() and (digit := resolve_digit_word(first)) is not None:
        if digit == "0":
            return miss
        addressee = int(digit)
    if (
        isinstance(addressee, int)
        and not first.startswith(FIXED_CALLSIGN_NAME)
        and not _literal_radio_number(text)
    ):
        return miss
    if addressee is not None and tail and _radio_address_word(tail[0]):
        return miss
    if addressee is not None and tail == ["say", "again"]:
        if isinstance(addressee, int):
            return MatchResult("radio_say_again", 1.0, True, radio_addressee=addressee)
        return miss
    command = tail if addressee is not None else words
    match = _match_rules(rules, command) if rules and command else None
    if match is not None:
        if match.token == "wingman_bingo_ack" and tuple(command) not in (
            ("copy",),
            ("roger",),
            ("copy", "bingo", "fuel"),
            ("roger", "bingo", "fuel"),
        ):
            return miss
        # A hover order must never be repaired into a circle order.
        if match.token == "wingman_hold_position" and (
            match.match_step != "exact" or match.match_ratio != 1.0
        ):
            return miss
        if match.token == "wingman_radio_channel":
            named_radio = bool(match.slots and "radio" in match.slots)
            if not named_radio and (
                match.match_step != "exact" or match.match_ratio != 1.0
            ):
                return miss
            if not _literal_channel_value(text, named_radio=named_radio):
                return miss
        return replace(match, radio_addressee=addressee)
    return miss


def _with_repair_fields(
    text: str,
    rules: tuple[CompiledRule, ...] | None = None,
    anchor_words: frozenset[str] | None = None,
) -> MatchResult:
    """`_match_transcript_core` plus the repair fields: a
    `partial` when nothing resolved, and `continuations` whenever no rule
    matched exactly as heard (a reply to "say again <part>" may also read
    as some legacy command; body-layer decides which it is)."""
    result = _match_transcript_core(text, rules, anchor_words)
    if result.token is not None and result.match_step is None:
        result = replace(result, match_step="exact")
    if not rules or result.addressed:
        return result
    words = strip_filler(
        normalize_for_match(text), preserve=_RULE_FILLER_PRESERVE
    ).split()
    if not words or any(match_rule_with_ratio(rule, words) for rule in rules):
        return result
    continuations = tuple(continuation_matches(rules, words))
    partial = partial_match(rules, words) if result.token is None else None
    if partial is None and not continuations:
        return result
    return replace(
        result,
        partial=partial,
        continuations=continuations,
        verb_anchored=result.verb_anchored or partial is not None,
    )


def _match_transcript_core(
    text: str,
    rules: tuple[CompiledRule, ...] | None = None,
    anchor_words: frozenset[str] | None = None,
) -> MatchResult:
    """Normalise -> wake word / HVRT bare word -> (rule match | routing
    word match) -> separation check. See module and
    `MatchResult` docstrings for the full outcome shape.

    `rules` (D1/D8) is the adapter's currently-accepted, immutable rule
    set -- `None`/`()` (no rules, and `server.py`'s own state before the
    first successful `PUT /rules`) matches the routing words alone.

    `anchor_words` (D15) is the caller's own precomputed
    `rule_patterns.rule_anchor_words(rules)` -- `server.py` computes this
    once, at the same `PUT /rules` swap point that sets `rules` itself
    (`rule_patterns.RuleRegistry.swap`), rather than this function
    rebuilding it from `rules` on every transcript. `None` (and every test
    that passes a bare `rules` tuple) falls back to computing it here.

    **D13's tie-break**: a rule and a routing phrase (say again, never
    mind, the wake word) can both resolve the same transcript (the rule
    engine's literal fuzz and `_phrase_match_ratio` overlap). When both
    resolve, the higher-ratio one wins outright unless the two ratios are
    within `SEPARATION_MIN`, in which case the result is
    `ambiguous=True`."""
    normalized = strip_filler(normalize_for_match(text))
    words = normalized.split()
    if not words:
        return MatchResult(token=None, match_ratio=0.0, verb_anchored=False)

    # The wake word is checked before any verb anchoring. User: *"'[hey,
    # ]Petrovich' at start is intentionally the keyword that means free
    # text for the brain."* So "Petrovich, scan left" goes to the brain
    # too, not to `scan_left`; without the name, the same words are a
    # command. Returned as "not a command attempt", which body-layer routes
    # to the brain.
    if opens_with_wake_word(words):
        return MatchResult(
            token=None, match_ratio=0.0, verb_anchored=False, addressed=True
        )

    # HVRT's own bare single-word commands -- checked before any fuzzy
    # branch, including the verb-anchor early-out just below
    # (`_HVRT_BARE_WORD_TOKENS`).
    # `_BARE_WORD_ALIASES` (D4) resolves an "alright"/"all right"
    # whole-transcript spelling onto its own canonical key first; a
    # plain `len(words) == 1` transcript falls back to its own one word.
    bare_word = _BARE_WORD_ALIASES.get(tuple(words))
    if bare_word is None and len(words) == 1:
        bare_word = words[0]
    if bare_word is not None and bare_word in _HVRT_BARE_WORD_TOKENS:
        return MatchResult(
            token=_HVRT_BARE_WORD_TOKENS[bare_word],
            match_ratio=1.0,
            verb_anchored=True,
        )

    active_rules: tuple[CompiledRule, ...] = rules if rules is not None else ()

    # Rule matching (D8) -- after the wake word and HVRT bare words,
    # before every legacy slotted branch (and before the generic anchor
    # gate just below, so a rule whose own first literal is not already
    # a legacy verb -- e.g. "turn" -- is not cut off before it is ever
    # tried). Not an early return (D13): the legacy pipeline below still
    # runs so the two can be compared.
    #
    # **Its own word list, not the shared `words` above**:
    # `strip_filler`'s `preserve=_RULE_FILLER_PRESERVE` keeps "to" (the
    # one digit homophone that doubles as a filler word) so a rule's
    # numeric slot can still fuzzy-resolve it to "two" ("heading **to**
    # seven zero" -> 270, bench-measured). The legacy pipeline keeps the ordinary
    # fully-stripped `words` unchanged for phrases such as "scan to the north".
    rule_words = (
        strip_filler(normalize_for_match(text), preserve=_RULE_FILLER_PRESERVE).split()
        if active_rules
        else words
    )
    rule_match = _match_rules(active_rules, rule_words) if active_rules else None

    widened_anchor_words = (
        VERB_ANCHOR_WORDS
        | (
            anchor_words
            if anchor_words is not None
            else rule_anchor_words(active_rules)
        )
        if active_rules
        else VERB_ANCHOR_WORDS
    )
    # A trailing address ("scan left, Petrovich") is not part of the command.
    if active_rules and len(rule_words) > 1 and rule_words[-1] == "petrovich":
        addressed = _match_rules(active_rules, rule_words[:-1])
        if addressed is not None and addressed.match_ratio == 1:
            return addressed
    routing_match = _match_routing(text, words, widened_anchor_words)

    if rule_match is None:
        return routing_match
    if routing_match.token is None:
        # Nothing in the legacy pipeline resolved (including "never even
        # verb-anchored") -- the rule stands on its own.
        return rule_match
    best, second = (
        (rule_match, routing_match)
        if rule_match.match_ratio >= routing_match.match_ratio
        else (routing_match, rule_match)
    )
    if (best.match_ratio - second.match_ratio) < SEPARATION_MIN:
        return replace(best, ambiguous=True)
    return best


def _is_direction_rule(rule_id: str) -> bool:
    return rule_id.startswith(("scan_", "report_")) or rule_id == "report"


def _exact_rule_id(
    rules: Sequence[CompiledRule], words: list[str], wanted: Callable[[str], bool]
) -> str | None:
    """The first rule `wanted` admits that `words` match exactly."""
    for rule in rules:
        if wanted(rule.id):
            found = match_rule_with_ratio(rule, words)
            if found is not None and found[1] == 1:
                return rule.id
    return None


def _direction_phrase(words: list[str], rules: Sequence[CompiledRule]) -> bool:
    """A scan or report said in full: an installed direction rule's exact
    wording, a report with its filters, or a bearing."""
    if not words:
        return False
    if words[-1] == "petrovich":
        words = words[:-1]
    if not words:
        return False
    text = " ".join(words)
    return (
        _exact_rule_id(rules, words, _is_direction_rule) is not None
        or (words[0] in _REPORT_VERBS and parse_report_slots(text) is not None)
        or (words[0] in {"scan", "report"} and "bearing" in words)
    )


def _match_routing(
    text: str, words: list[str], anchor_words: frozenset[str]
) -> MatchResult:
    """The routing words (`vocabulary.PHRASES`): verb anchor -> (bearing
    slot | phrase match) -> separation check. `match_transcript` runs it
    unconditionally and compares its outcome against a rule match (D13)."""
    verb = words[0]
    if _verb_anchor_ratio(verb, anchor_words) < VERB_FLOOR:
        # Cheap early-out (Decision 4 Layer 2 step 2) -- not the primary
        # defence, see module docstring. Nothing downstream is
        # scored at all.
        return MatchResult(token=None, match_ratio=0.0, verb_anchored=False)

    if "bearing" in words and parse_bearing(text).heard is not None:
        return MatchResult(token=None, match_ratio=0.0, verb_anchored=True)

    heard_words = tuple(words)
    best_phrase: str | None = None
    best_ratio = 0.0
    second_phrase: str | None = None
    second_ratio = 0.0
    for phrase, phrase_words in _PHRASE_WORDS.items():
        ratio = _phrase_match_ratio(heard_words, phrase_words)
        if ratio > best_ratio:
            second_phrase, second_ratio = best_phrase, best_ratio
            best_phrase, best_ratio = phrase, ratio
        elif ratio > second_ratio:
            second_phrase, second_ratio = phrase, ratio

    if best_phrase is None or best_ratio < MATCH_FLOOR:
        return MatchResult(token=None, match_ratio=0.0, verb_anchored=True)

    best_token = _PHRASE_INDEX[best_phrase]

    if second_phrase is not None:
        second_token = _PHRASE_INDEX[second_phrase]
        if second_token != best_token and (best_ratio - second_ratio) < SEPARATION_MIN:
            return MatchResult(
                token=best_token,
                match_ratio=best_ratio,
                verb_anchored=True,
                ambiguous=True,
            )

    return MatchResult(token=best_token, match_ratio=best_ratio, verb_anchored=True)
