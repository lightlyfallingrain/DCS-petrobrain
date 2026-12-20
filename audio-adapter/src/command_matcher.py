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
speech instead of executing. That asymmetry is why `VERB_FLOOR` (0.5) sits
below `MATCH_FLOOR` (0.6) rather than reusing it: `"skin bearing 315"`, a
real transcript from the user's own recorded corpus (a mishearing of
"scan bearing three one five"), fails to anchor at all at 0.6
(`ratio("skin", "scan")` = 0.5) -- a spoken command discarded, not merely
a noisier "say again". See `VERB_FLOOR`'s own comment for the full
reasoning and `test_command_matcher.py` for the regression tests pinning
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
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from itertools import pairwise
from typing import Final

from rule_patterns import (
    _DIGIT_WORD_HOMOPHONES,
    CompiledRule,
    LiteralElement,
    continuation_matches,
    likely_match,
    match_rule_with_ratio,
    partial_match,
    rule_anchor_words,
)
from vocabulary import (
    _CLOCK_WORD_TO_HOUR,
    _NUMBER_WORDS_NOT_DIGITS,
    _RANGE_NUMBER_WORDS,
    _RANGE_UNIT_WORDS,
    _WORD_REPAIR_FLOOR,
    BAND_WORDS,
    DESCRIPTOR_WORDS,
    IDENTIFICATION_NOUNS,
    PHRASES,
    REFERENT_WORDS,
    RELATIVE_WORDS,
    SECTOR_WORDS,
    SEPARATION_MIN,
    TOKENS,
    consonant_skeleton,
    descriptor_spoken_words,
    normalize_for_match,
    normalized_phrase_index,
    parse_band,
    parse_bearing,
    parse_clock,
    parse_descriptor,
    parse_identification,
    parse_mark_origin,
    parse_range_km,
    parse_referent,
    parse_relative_word,
    parse_sector_word,
    parse_step_count,
    parse_step_direction,
    parse_time_of_day,
    parse_weapon,
    report_verbs,
    resolve_digit_word,
    sound_key,
)

#: `point`'s own verbs (`plans/9k113-scan-procedure/plan-stage2.md`,
#: "Vocabulary design") -- `"look"`/`"sight"`, fuzzy-matched for the same
#: reason every other slotted token's verb is: `verb` here is already a
#: possibly-misheard first word. `"what"` is handled separately (`_WHAT_
#: VERB` below) rather than added here, since it is not one of `look`/
#: `sight`'s own synonyms -- it anchors `"what is at <where>"` and must
#: fall through unchanged to `"what do you see"` (`report_all`) when no
#: `where` slot fires, which a shared verb list would not distinguish.
_POINT_VERBS: tuple[str, ...] = ("look", "sight")

#: `"what [is at] <where>"`'s own anchor word -- deliberately not folded
#: into `_POINT_VERBS` (that tuple's own comment). Ordered after every
#: other slotted branch so `"what do you see"`'s own zero-slot fall-
#: through to the phrase table (where it already resolves to `report_all`)
#: is reached exactly as it was before this branch existed.
_WHAT_VERB = "what"

#: The floor `_phrase_match_ratio`'s word-sequence score must clear for a
#: phrase to be a candidate at all. This is the figure `tools/stt_bench.py`'s
#: own `_MATCH_CUTOFF` uses, and that bench run produced 99.2% top-1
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

#: The verb-anchor ratio floor (Decision 4 Layer 2 step 2). **Deliberately
#: lower than `MATCH_FLOOR`, and that gap is the point, not an oversight.**
#: The two floors guard different mistakes, and they are not the same size
#: of mistake: a false anchor (a word that should not have passed) costs
#: exactly one extra phrase-scoring pass that `_phrase_match_ratio` will
#: almost certainly still reject -- `"the"` anchors against `"hey"` at
#: 0.667 and gets scored anyway, but `"the tanks are on the ridge"` scores
#: 0.083 against its best phrase-table candidate, nowhere near
#: `MATCH_FLOOR`. A false *rejection* here is worse and irreversible: it
#: silently discards a transcript before phrase scoring ever runs, so a
#: command the player actually spoke falls through as free speech instead
#: of executing, with no downstream stage able to recover it. Given that
#: asymmetry, the anchor should err toward letting things through and let
#: the phrase score -- the real defence, see module docstring -- do the
#: rejecting.
#:
#: Set to 0.5 from real corpus evidence, not the bench cutoff:
#: `"skin bearing 315"` is an actual whisper transcript from the user's
#: own recorded corpus (a mishearing of "scan bearing three one five"),
#: and at `MATCH_FLOOR` (0.6) `ratio("skin", "scan")` = 0.5 fails to
#: anchor at all -- a real spoken command silently discarded to free
#: speech. 0.5 admits it (and `"walk ahead"`, a mishearing of "look
#: ahead"/"scan ahead", `ratio("walk","look")` = 0.5) while still
#: rejecting the false-positive fixtures end to end -- see
#: `test_command_matcher.py`'s regression tests for both directions.
VERB_FLOOR: float = 0.5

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


#: Words dropped before matching: hesitation sounds, articles, and the two
#: prepositions this vocabulary's phrasings never contain. **Deliberately
#: short.** Measured against both real phrasings and the adversarial set
#: that catches false executions, a wider list -- adding
#: "of", "on", "in", "this", "that" -- produced *identical* gains on every
#: phrasing worth matching while raising every adversarial score, because
#: those words carry meaning here: "scan the ridge on the left" is
#: description, and only the wider list pulled it up to a `scan_left`
#: match. So the extra words bought nothing and spent margin.
#:
#: This is a matching decision, not a normalisation one, which is why it
#: lives here rather than in `vocabulary.normalize_for_match` -- see that
#: function's own docstring, which says so explicitly and stays
#: conservative on purpose so the bench and the matcher can disagree.
FILLER_WORDS: frozenset[str] = frozenset(
    {
        # hesitation
        "um",
        "uh",
        "ah",
        "er",
        "erm",
        "hmm",
        # politeness and discourse padding
        "okay",
        "ok",
        "well",
        "please",
        "just",
        # articles -- no phrasing contains one
        "the",
        "a",
        "an",
        # the one preposition players insert freely ("scan to the right")
        "to",
    }
)


#: Every `rule_patterns._DIGIT_WORD_HOMOPHONES` entry that is also a
#: `FILLER_WORDS` member (exactly `{"to"}`) -- passed as `strip_filler`'s
#: own `preserve` for the rule-matching word list in `match_transcript`, so
#: a rule's numeric slot still sees "to" to fuzzy-resolve as "two" rather
#: than losing it to filler-stripping before `_consume_digit_run` ever
#: runs. Derived, not hand-copied, so a homophone addition that collides
#: with a filler word is caught here automatically rather than silently
#: going dead.
_RULE_FILLER_PRESERVE: frozenset[str] = frozenset(_DIGIT_WORD_HOMOPHONES) & FILLER_WORDS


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
    and `rule_patterns._DIGIT_WORD_HOMOPHONES`' only entry that overlaps
    `FILLER_WORDS`. Stripping it before a rule's own digit-run parsing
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

#: `follow`'s own canonical verb, for the same fuzzy-match reasoning
#: `_bearing_verb_token` uses -- `verb` is already a possibly-misheard
#: first word, so an exact `"follow"` equality check would reject the
#: mishearings the whole point of `VERB_FLOOR` is to admit.
_FOLLOW_VERB = "follow"

#: The slotted `report` token's two verbs (`vocabulary.report_verbs`),
#: fuzzy-matched for the same reason `_FOLLOW_VERB` is: `verb` here is
#: already a possibly-misheard first word.
_REPORT_VERBS: tuple[str, ...] = report_verbs()

#: The three slots that all answer *where* (`plans/crew-query-path/plan.md`
#: Decision A). A transcript carrying two of them is a recognition
#: failure, not a conjunction -- see `_where_slot_count`.
_WHERE_SLOT_NAMES: tuple[str, ...] = ("clock", "sector", "relative")

#: `select_target`'s legal verbs (`plans/attack-run/plan.md` Decision
#: 14, "`set|select target <what> <where>`"), fuzzy-matched for the same
#: reason `_FOLLOW_VERB`/`_REPORT_VERBS` are: `verb` here is already a
#: possibly-misheard first word.
#:
#: **`"target"` itself** -- the user's own verb in his worked examples
#: ("target that/it"), not only this phrase's *noun*, as in "select
#: target". It anchors on its own (`_verb_anchor_ratio("target")` ==
#: `VERB_FLOOR` exactly, not below it) but does not fuzzy-match either
#: other verb well enough to reach this branch -- `ratio("target", "set")`
#: == 0.444, `ratio("target", "select")` == 0.167, both under
#: `VERB_FLOOR`. Checked ahead of `_ENGAGE_VERBS` in `match_transcript`'s
#: own branch order, which matters: `ratio("target", "engage")` ==
#: `VERB_FLOOR` exactly too, so without that ordering "target it" would be
#: genuinely ambiguous between selecting and engaging -- this command's
#: position (before `engage`'s) is what makes "target" resolve to
#: *selecting*, matching the user's own worked example ("target that" is
#: the thing just described, not yet attacked).
_SELECT_TARGET_VERBS: tuple[str, ...] = ("select", "set", "target")

#: `set identification`'s verb, fuzzy-matched like the
#: others; the branch also needs an `IDENTIFICATION_NOUNS` word, which is
#: what keeps "set target ..." and "set speed ..." out of it.
_SET_IDENTIFICATION_VERB = "set"

#: `step`'s own verb (`plans/attack-run/plan.md` Decision 6), fuzzy-
#: matched for the same reason every other slotted token's verb is.
_STEP_VERB = "step"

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
    # Length-guarded: a word shorter
    # than 6 or longer than 15 chars cannot reach 0.75 against the
    # 9-char target, so skipping it is exact-preserving -- and it
    # bounds difflib work on hostile/absurd transcript words.
    return any(
        6 <= len(word) <= 15
        and difflib.SequenceMatcher(None, word, _BORESIGHT_WORD).ratio() >= 0.75
        for word in words
    )


#: `greeting`'s own verb, fuzzy-matched for the same reason
#: every other slotted token's verb is -- `verb` here is already a
#: possibly-misheard first word.
_GREETING_VERB = "good"

#: The flight-goal commands (`turn_heading`/`set_speed`/`speed_step`/
#: `set_altitude`/`altitude_step`) are matched by the rule engine
#: (`config/rules/flight.lua`), not a slotted branch here.

#: HVRT's own bare single-word commands -> token, checked as an **exact,
#: whole-transcript** match before any fuzzy verb-anchor branch runs --
#: not folded into the ordinary phrase table/verb-anchor pipeline like
#: every other token, because a real, measured collision exists there:
#: `difflib.SequenceMatcher(None, "right", "sight").ratio() == 0.8`, well
#: above `VERB_FLOOR`, so a bare "right" fuzzy-anchors onto `_POINT_
#: VERBS` and `_parse_point_slots` then resolves it as `point`'s own
#: `relative` slot (`RELATIVE_WORDS` already contains "left"/"right")
#: before the generic phrase table -- where this module's own
#: `hvrt_translate_right` entry lives -- is ever reached. Checking these
#: seven words first, as an exact match, sidesteps that fuzzy collision
#: entirely rather than attempting to narrow `_POINT_VERBS`' own
#: tolerance (which risks regressing its calibrated "look"/"sight"
#: matching for an unrelated reason). A transcript longer than one word
#: (e.g. "the tanks are on the right") never reaches this check at all --
#: `len(words) == 1` guards it -- so `point`'s own fuzzy behaviour for
#: an actual sentence is unchanged.
#: Alternate bare-word spellings of one of `_HVRT_BARE_WORD_TOKENS`'s own
#: exact keys (user: *"'alright' is not a word we use -> map to
#: 'right'"*). Keyed by the *whole* transcript's own word tuple, not a
#: per-word fold: a global normalisation fold (in
#: `vocabulary.normalize_for_match`) would turn the whole transcript into
#: one beginning with "right", exposing this shortcut's own documented
#: "right"~"sight" 0.8 collision (comment above) to every sentence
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


def opens_with_wake_word(words: list[str]) -> bool:
    """Whether a normalised, filler-stripped transcript begins with
    `"petrovich"` or `"hey petrovich"` -- the tier discriminator
    (`vocabulary.ROUTING_TOKENS`). Only the opening counts (user:
    *"Petrovich later in the sentence does not trigger that."*)"""
    if words and words[0] == _WAKE_GREETING:
        words = words[1:]
    return (
        bool(words)
        and difflib.SequenceMatcher(None, words[0], _WAKE_WORD).ratio() >= WAKE_FLOOR
    )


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
        (
            difflib.SequenceMatcher(None, verb, candidate).ratio()
            for candidate in anchor_words
        ),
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
    if not matches:
        step = "likely"
        # No rule matched as heard, so try each rule as its *likely*
        # template -- fixed words may be mis-heard, values may not (long
        # and short rules alike). The same tie-break below applies.
        for rule in rules:
            likely = likely_match(rule, words)
            if likely is not None:
                matches.append((rule, likely.slots, likely.ratio, likely.ambiguous))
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
        ratio = difflib.SequenceMatcher(None, verb, canonical).ratio()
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
       sides, each heard word is credited by its own pairwise character
       ratio against the phrase word at the same position, but only if
       that ratio clears `_WORD_REPAIR_FLOOR` -- a positional repair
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
                word_ratio = difflib.SequenceMatcher(
                    None, heard_words[i1 + offset], phrase_words[j1 + offset]
                ).ratio()
                if word_ratio >= _WORD_REPAIR_FLOOR:
                    score += word_ratio
    return score / max(len(heard_words), len(phrase_words))


def _parse_follow_slots(text: str) -> dict[str, int | str] | None:
    """`follow`'s three optional slots, all parsed against the *raw*
    `text` (each parser normalises its own copy) rather than the
    filler-stripped `heard_words` `match_transcript` already computed --
    `strip_filler` drops nothing any of the three parsers look for, so
    this is just avoiding a second normalisation pass, not a behaviour
    difference. Returns `None` when none of the three resolves -- Decision
    2b-iii: "at least one must be present," never an empty slot dict.

    **The `referent` slot** ("follow it"/"follow that [group]") is a
    fourth, additive slot on this same dict -- a bare referent with no
    other slot still makes this non-`None`, which is what lets "follow
    it"/"follow that" reach body-layer at all: both anchor on `follow`
    and fail the phrase table, which would resolve them to `"say_again"`
    (`plans/that-it-referent/plan.md`'s "Facts")."""
    slots: dict[str, int | str] = {}
    descriptor = parse_descriptor(text)
    if descriptor is not None:
        slots["descriptor"] = descriptor
    clock = parse_clock(text)
    if clock is not None:
        slots["clock"] = clock
    range_km = parse_range_km(text)
    if range_km is not None:
        slots["range_km"] = range_km
    if parse_referent(text):
        slots["referent"] = True
    return slots if slots else None


def _parse_report_slots(text: str) -> dict[str, int | str] | None:
    """The slotted crew query's five optional slots (`plans/
    crew-query-path/plan.md` Decision A), parsed against the *raw* `text`
    exactly as `_parse_follow_slots` above does and for the same reason.

    `descriptor` and `clock` reuse `vocabulary.parse_descriptor`/
    `parse_clock` **verbatim** -- the same two parsers `follow` uses, which
    is what makes `"report group near"` and `"report armor north"` work
    without any new recognition surface. `sector`/`relative`/`band` have
    their own three parsers.

    Returns `None` when nothing resolves, so a zero-slot `"report"`/
    `"describe"` falls through to the ordinary phrase table and lands on
    `report_all`. Mutual exclusion between the three
    *where* slots is the caller's (`match_transcript`'s) decision, not
    this parser's: it is a policy about what to do with a detected
    recognition error, and the same split `parse_bearing`'s three-way
    outcome already follows."""
    slots: dict[str, int | str] = {}
    descriptor = parse_descriptor(text)
    if descriptor is not None:
        slots["descriptor"] = descriptor
    clock = parse_clock(text)
    if clock is not None:
        slots["clock"] = clock
    sector = parse_sector_word(text)
    if sector is not None:
        slots["sector"] = sector
    relative = parse_relative_word(text)
    if relative is not None:
        slots["relative"] = relative
    band = parse_band(text)
    if band is not None:
        slots["band"] = band
    return slots if slots else None


def _parse_select_slots(text: str) -> dict[str, int | str] | None:
    """`select|set target <what> <where>`'s five slots (`plans/attack-run/
    plan.md` Decision 14) -- the identical five-slot schema `_parse_report_
    slots` parses, reused verbatim rather than shared via a helper: the
    two commands' slot shapes happen to coincide, but nothing ties them
    together, and body-layer's own `_parse_
    target_slots` makes the same independence call for the same reason.

    **Requires the literal word `"target"` to appear at all.** `"select"`/
    `"set"` are common English verbs on their own (`"set the throttle to
    idle"` anchors against `"set"` at ratio 1.0, same as any other real
    verb-anchor word) -- `"target"` is what the phrase actually commits to
    saying, and its absence is the cheap, sufficient signal that this is
    not this command at all, before any slot is even looked at.

    **The `referent` slot** ("target it"/"target that") is a
    sixth, additive slot -- the literal "target" check above already
    requires the verb-anchored word, so "target it"/"target that" still
    passes it and becomes a non-empty slot dict even with no descriptor/
    clock/sector/relative/band at all."""
    words = normalize_for_match(text).split()
    if "target" not in words:
        return None
    slots: dict[str, int | str] = {}
    descriptor = parse_descriptor(text)
    if descriptor is not None:
        slots["descriptor"] = descriptor
    clock = parse_clock(text)
    if clock is not None:
        slots["clock"] = clock
    sector = parse_sector_word(text)
    if sector is not None:
        slots["sector"] = sector
    relative = parse_relative_word(text)
    if relative is not None:
        slots["relative"] = relative
    band = parse_band(text)
    if band is not None:
        slots["band"] = band
    if parse_referent(text):
        slots["referent"] = True
    # "<compass> of|from mark N" is the mark's frame, not
    # ownship's -- the compass word is not also a plain `sector`.
    mark_origin = parse_mark_origin(text)
    if mark_origin is not None:
        mark_sector, mark_index = mark_origin
        slots["mark_sector"] = mark_sector
        slots["mark"] = mark_index
        slots.pop("sector", None)
    range_km = parse_range_km(text)
    if range_km is not None:
        slots["range_km"] = range_km
    unheard = _select_unheard(text, slots)
    if unheard is not None:
        slots["unheard"] = unheard
    return slots if slots else None


#: Words a target command may contain that are not themselves a slot
#: value: the verbs, glue around a mark, filler.
_SELECT_GLUE_WORDS: frozenset[str] = frozenset(
    {
        "select",
        "set",
        "target",
        "of",
        "from",
        "mark",
        "o'clock",
        "at",
        "on",
        "in",
    }
)


def _select_unheard(text: str, slots: Mapping[str, object]) -> str | None:
    """Which part of a target command was mis-heard (so it can be asked
    for), from the words no slot accounts for. `"where"` when no
    where-part was parsed, else `"class"` when no class was (user: *"More
    likely case is class, not type"*), else `None` -- the command is
    complete and a stray word is ignored. The first word is the verb,
    whatever whisper made of it."""
    accounted = (
        _SELECT_GLUE_WORDS
        | FILLER_WORDS
        | set(DESCRIPTOR_WORDS)
        | set(descriptor_spoken_words())
        | set(SECTOR_WORDS)
        | set(RELATIVE_WORDS)
        | set(BAND_WORDS)
        | set(REFERENT_WORDS)
        | set(_RANGE_UNIT_WORDS)
        | set(_RANGE_NUMBER_WORDS)
        | {"ten", "eleven", "twelve"}
    )
    words = normalize_for_match(text).split()[1:]
    leftover = [
        w for w in words if w not in accounted and resolve_digit_word(w) is None
    ]
    if not leftover or "referent" in slots:
        # "target that" is complete on its own: the referent is the where.
        return None
    where = any(
        name in slots
        for name in (
            "clock",
            "sector",
            "relative",
            "band",
            "mark",
            "range_km",
        )
    )
    if not where:
        return "where"
    if "descriptor" not in slots and "referent" not in slots:
        return "class"
    return None


#: "group <N>", the answer to the target question.
_CHOOSE_GROUP_VERB = "group"


def _parse_choose_group(words: list[str]) -> int | None:
    """`group <N>` -> N (1-9), read by sound, or `None`."""
    if len(words) < 2 or words[0] != _CHOOSE_GROUP_VERB:
        return None
    digits = ""
    for word in words[1:3]:
        resolved = resolve_digit_word(word)
        if resolved is None:
            return None
        digits += resolved
    if len(digits) != 1 or digits == "0":
        return None
    return int(digits)


def _parse_identification_slots(text: str) -> dict[str, int | str] | None:
    """`set identification <what> <where> is friendly|enemy|neutral`.
    `None` when no identification noun is heard (not
    this command -- fall through); otherwise a dict that carries the
    `identification` verdict only when exactly one was heard, so the
    body-layer handler can answer "say again" for a missing verdict
    rather than the phrase table guessing another token. What/where are
    `follow`'s own slots (`descriptor`/`clock`/`referent`)."""
    words = normalize_for_match(text).split()
    if not any(noun in words for noun in IDENTIFICATION_NOUNS):
        return None
    slots: dict[str, int | str] = {}
    identification = parse_identification(text)
    if identification is not None:
        slots["identification"] = identification
    descriptor = parse_descriptor(text)
    if descriptor is not None:
        slots["descriptor"] = descriptor
    clock = parse_clock(text)
    if clock is not None:
        slots["clock"] = clock
    if parse_referent(text):
        slots["referent"] = True
    return slots


def _parse_step_slots(text: str) -> dict[str, int | str] | None:
    """`step [<count>] left/right/near/far`'s two slots (`plans/
    attack-run/plan.md` Decision 6). `None` when no direction is heard --
    unlike `_parse_select_slots`'s "requires a literal word" cheap check,
    `step` has no such single committing word (its four direction words
    already carry the whole command), so the direction slot's own
    presence is the signal.

    `count` defaults to nothing here, not `1` -- `_handle_step` on the
    body-layer side is what applies the spec's own `"[count]"` optional-
    bracket default, so a missing count slot and an explicit `"step 1
    left"` are indistinguishable at this layer, which is the right
    behaviour: there is nothing to disambiguate."""
    direction = parse_step_direction(text)
    if direction is None:
        return None
    slots: dict[str, int | str] = {"direction": direction}
    count = parse_step_count(text)
    if count is not None:
        slots["count"] = count
    return slots


def _parse_engage_slots(text: str) -> dict[str, int | str] | None:
    """`engage [<what> <where>] [weapon]`'s six slots (`plans/attack-run/
    plan.md` Decision 15) -- the identical five what/where slots
    `_parse_select_slots` parses, plus `weapon` (`vocabulary.
    parse_weapon`). Unlike `_parse_select_slots`, there is no cheap
    "requires a literal word" check: `engage`/`attack` are `engage`'s own
    verbs (checked by the caller before this is reached), and a bare
    `engage`/`engage target` with no slots at all is a legal, common
    command (resume the already-selected run) -- so this returns `None`
    only when **nothing** resolves, which `match_transcript`'s own
    caller then reads as "fall through to the ordinary phrase table,"
    where the bare forms are recorded phrasings.

    **The `referent` slot** ("engage it"/"engage that") is a
    seventh, additive slot -- a heard referent alone is enough to make
    this non-`None`, intercepting the slotted branch instead of falling
    through to "resume the run" (body-layer's own decision: a heard
    referent is itself a positive signal the player means a specific
    contact)."""
    slots: dict[str, int | str] = {}
    descriptor = parse_descriptor(text)
    if descriptor is not None:
        slots["descriptor"] = descriptor
    clock = parse_clock(text)
    if clock is not None:
        slots["clock"] = clock
    sector = parse_sector_word(text)
    if sector is not None:
        slots["sector"] = sector
    relative = parse_relative_word(text)
    if relative is not None:
        slots["relative"] = relative
    band = parse_band(text)
    if band is not None:
        slots["band"] = band
    weapon = parse_weapon(text)
    if weapon is not None:
        slots["weapon"] = weapon
    if parse_referent(text):
        slots["referent"] = True
    return slots if slots else None


def _parse_greeting_slots(text: str) -> dict[str, int | str] | None:
    """`good <morning|day|evening|night> petrovich`'s one slot, parsed
    against the *raw* `text` exactly as every other
    slotted token's parser here is. `None` when no `TIME_OF_DAY_WORDS`
    member is heard -- a bare "good" (no greeting word at all) then falls
    through to the ordinary phrase table, exactly like a bare `"follow"`/
    `"engage"` does, and resolves to nothing there either."""
    time_of_day = parse_time_of_day(text)
    if time_of_day is None:
        return None
    return {"time_of_day": time_of_day}


def _parse_point_slots(text: str) -> dict[str, int | str] | None:
    """`look|sight [<o'clock>|<compass>|<relative>] [<n> km]` / `what is
    [at] <where>`'s four slots (`plans/9k113-scan-procedure/plan-stage2.md`,
    "Vocabulary design") -- the same four `where`/`distance_km` slot
    parsers `follow`/`report`/`select_target`/`engage` already use,
    reused verbatim for the identical combinatorial reason. `None` when
    none of the four resolves -- a bare `"look"`/`"sight"` with no slot at
    all falls through to the ordinary phrase table, the same shape every
    other slotted token's unresolved form takes."""
    slots: dict[str, int | str] = {}
    relative = parse_relative_word(text)
    if relative is not None:
        slots["relative"] = relative
    clock = parse_clock(text)
    if clock is not None:
        slots["clock"] = clock
    sector = parse_sector_word(text)
    if sector is not None:
        slots["sector"] = sector
    distance_km = parse_range_km(text)
    if distance_km is not None:
        slots["distance_km"] = distance_km
    return slots if slots else None


#: The referent verbs -- `where_is_it`'s "where" and `mark_target`'s
#: "mark", fuzzy-matched for the same reason every other slotted token's
#: verb is: `verb` here is already a possibly-misheard first word. Both
#: are already anchorable (`VERB_ANCHOR_WORDS` is derived from `PHRASES`,
#: and "where is it"/"mark target" are recorded phrasings starting with
#: each).
_WHERE_IS_IT_VERB = "where"
_MARK_TARGET_VERB = "mark"

#: The `watch` family's own verb ("watch nearest"/"watch nearest air
#: defence") -- deliberately a *separate* branch from `follow`'s, not a
#: widened `_FOLLOW_VERB` set, because `"watch"` is not `follow`'s own
#: verb and conflating the two parsers would misstate which verb anchors
#: which branch (Design, `plans/that-it-referent/plan.md`). Dispatches
#: the same `"follow"` token/handler either way -- see `_parse_watch_
#: slots`' own docstring.
_WATCH_VERB = "watch"


def _parse_where_is_it_slots(text: str) -> dict[str, int | str] | None:
    """The "where is it"/"where is that [AAA]"'s referent
    form. **Checks for the literal word `"target"` first**: "where is
    target" stays hard-bound to the attack target (Design) and must keep
    falling through unchanged to the ordinary phrase table, where that
    exact phrasing (and "where is it now", which *does* carry the
    pronoun "it" and so resolves here instead) is already recorded.
    `None` (falls through) when no referent word is heard at all --
    unreachable in practice, since every recorded `where_is_it`
    phrasing besides "where is target" contains "it", but kept as the
    same defensive shape every other slotted parser here has."""
    words = normalize_for_match(text).split()
    if "target" in words:
        return None
    if not parse_referent(text):
        return None
    slots: dict[str, int | str] = {"referent": True}
    descriptor = parse_descriptor(text)
    if descriptor is not None:
        slots["descriptor"] = descriptor
    clock = parse_clock(text)
    if clock is not None:
        slots["clock"] = clock
    return slots


def _parse_mark_slots(text: str) -> dict[str, int | str] | None:
    """The "mark it"/"mark that"'s referent form, the same
    explicit-"target"-anchor split `_parse_where_is_it_slots` uses: "mark
    target"/"remember target" (both recorded phrasings carry the literal
    word) keep falling through to the existing hard binding to the attack
    target; only a bare/qualified pronoun reaches here."""
    words = normalize_for_match(text).split()
    if "target" in words:
        return None
    if not parse_referent(text):
        return None
    slots: dict[str, int | str] = {"referent": True}
    descriptor = parse_descriptor(text)
    if descriptor is not None:
        slots["descriptor"] = descriptor
    clock = parse_clock(text)
    if clock is not None:
        slots["clock"] = clock
    return slots


def _parse_watch_slots(text: str) -> dict[str, int | str] | None:
    """The "watch it"/"watch that"'s referent form,
    dispatching `follow`'s own token/handler (`match_transcript`'s own
    branch below sets `token="follow"`) rather than a second resolution
    path: `_handle_follow` already reduces "the player named no specific
    id" to one resolved contact, and a referent is exactly that case.
    `None` (falls through to the ordinary phrase table, where "watch
    nearest"/"watch nearest air defence" are recorded) when no referent
    word is heard."""
    if not parse_referent(text):
        return None
    return {"referent": True}


#: Tens words `_RANGE_NUMBER_WORDS` does not carry (that table tops out
#: at "twenty", the range slot's own 1-20 bound) -- widened here only
#: for D5's own "is this word a number at all" check below, never for
#: parsing a value out of it.
_TENS_WORDS_FOR_NUMBER_DETECTION: frozenset[str] = frozenset(
    {"thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"}
)


def _has_unaccounted_number(words: list[str]) -> bool:
    """`True` if any word is a digit or a recognised
    number word that is not immediately followed by a distance unit
    (`_RANGE_UNIT_WORDS`) or by `"o'clock"`.

    Every legitimate numeric word in a `point` phrase pairs with one of
    those two markers (`"two o'clock"`, `"three kilometres"`) --
    `_parse_point_slots`'s own four parsers each scan the whole
    transcript independently rather than requiring full consumption
    (unlike `rule_patterns`'s grammar), so a direction word plus a bare,
    unmarked number ("right 45", "right forty five" -- whisper dropping
    "turn" from "turn right forty five") would resolve to `point` on the
    `relative` slot alone, silently ignoring the number as leftover
    (`research/2026-11-18-whisper-model-sweep-flight-corpus.md`: base.en
    and medium.en both produce this drop).

    Deliberately checked only here, at the two `point`/`"what"` call
    sites, not folded into `_parse_point_slots` itself -- that function
    is a pure "did any of the four slots fire" parser reused nowhere
    else that has this failure mode, and this is a matching decision
    (what to do about an unaccounted number), not a parsing one."""
    for index, word in enumerate(words):
        is_number = (
            word.isdigit()
            or word in _RANGE_NUMBER_WORDS
            or (word in _TENS_WORDS_FOR_NUMBER_DETECTION)
        )
        if not is_number:
            continue
        next_word = words[index + 1] if index + 1 < len(words) else None
        if next_word in _RANGE_UNIT_WORDS or next_word == "o'clock":
            continue
        return True
    return False


def _where_slot_count(slots: dict[str, int | str]) -> int:
    """How many of `_WHERE_SLOT_NAMES` are present. Two or more means the
    transcript named the direction twice in incompatible frames
    ("report left north"), which `match_transcript` turns into the
    *detected* error shape (`token=None, verb_anchored=True`) rather than
    guessing which one was meant."""
    return sum(1 for name in _WHERE_SLOT_NAMES if name in slots)


# ---------------------------------------------------------------------------
# Step 3b -- a phrase-table command by sound, for a short command STT
# garbled past the word-sequence score ("and develop a clock" for "scan
# twelve o'clock"). Runs only when nothing else resolved and no rule
# partial was found. Numbers are never read from the sound of the whole
# phrase (user: *"all digits and digit matching from digit specific ...
# logic"*): the scored words are the non-number ones, and the only value
# it guesses is a clock hour, by consonant skeleton (U1).
# `plans/bl-b171-short-fuzzy/plan.md`.
# ---------------------------------------------------------------------------

#: A phrase must score at least this by sound to act. Set against every
#: logged say-again (corpus test): admits "and develop a clock"
#: (0.86 as scan), keeps "you can", "lock it", "kind of life" out. A
#: matching constant: no tuning loader in this subproject.
SOUND_PHRASE_FLOOR: Final[float] = 0.6

#: A guessed clock hour must lead the next-closest hour's consonant-skeleton
#: ratio by this much; otherwise "say again clock". First cut ("develop":
#: twelve 0.57 vs two/eight 0.40).
HOUR_GUESS_MARGIN: Final[float] = 0.1

#: Families whose numbers are values read by step 1 (U3): never by sound.
_SOUND_EXCLUDED_TOKENS: frozenset[str] = frozenset(
    {"scan_bearing_deg", "report_bearing_deg"}
)

_HOUR = "<hour>"
_OCLOCK = "o'clock"

#: How each hour is *said* (the digits' own respellings, plus 10-12).
_HOUR_SPOKEN: dict[int, str] = {
    1: "wan",
    2: "tu",
    3: "tri",
    4: "for",
    5: "faiv",
    6: "siks",
    7: "seven",
    8: "eit",
    9: "nain",
    10: "ten",
    11: "ileven",
    12: "twelv",
}
_HOUR_SKELETONS: dict[int, str] = {
    hour: consonant_skeleton(spoken) for hour, spoken in _HOUR_SPOKEN.items()
}


def _is_number(word: str) -> bool:
    return (
        word.isdigit()
        or word in _NUMBER_WORDS_NOT_DIGITS
        or resolve_digit_word(word) is not None
    )


def _build_sound_templates() -> dict[tuple[str, ...], dict[int | None, str]]:
    """Phrase-table phrases as templates: a clock hour before "o'clock"
    becomes `_HOUR` (one template per family, hour -> token); a phrase with
    any other number word is left out (step 1 owns numbers), and so is one
    whose own exact parse carries slots ("report right" is `report` with a
    relative slot -- a sound match would act on the bare token)."""
    templates: dict[tuple[str, ...], dict[int | None, str]] = {}
    for phrase, phrase_words in _PHRASE_WORDS.items():
        token = _PHRASE_INDEX[phrase]
        if token in _SOUND_EXCLUDED_TOKENS:
            continue
        if _match_transcript_core(phrase).slots:
            continue
        words = list(phrase_words)
        hour: int | None = None
        if _OCLOCK in words:
            k = words.index(_OCLOCK)
            if k > 0 and words[k - 1] in _CLOCK_WORD_TO_HOUR:
                hour = _CLOCK_WORD_TO_HOUR[words[k - 1]]
                words[k - 1] = _HOUR
        if any(_is_number(w) for w in words if w != _HOUR):
            continue
        templates.setdefault(tuple(words), {}).setdefault(hour, token)
    return templates


_sound_templates_cache: dict[tuple[str, ...], dict[int | None, str]] | None = None


def _sound_templates() -> dict[tuple[str, ...], dict[int | None, str]]:
    """The build runs the matcher over every phrase, defined further down
    this module; called once at the end of it."""
    global _sound_templates_cache
    if _sound_templates_cache is None:
        _sound_templates_cache = _build_sound_templates()
    return _sound_templates_cache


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


def _keys(words: Sequence[str]) -> str:
    return "".join(sound_key(w) for w in words)


def _sound_score(
    heard: Sequence[str], template: Sequence[str], require_anchor: bool = True
) -> float:
    """Word-aligned: equal words count 1; any other aligned stretch counts its
    sound-key ratio per template word when >= `_WORD_REPAIR_FLOOR`. Zero
    unless a non-number word was heard exactly -- what keeps "fly heading
    seven zero" from scoring as a scan (whole-phrase sound alone did, 0.65)
    and "you can" from "full scan" (a sound-alike anchor "can"/"scan" let
    it through at 0.67). Step 4 (template pick) drops the anchor
    (`require_anchor=False`): there the score only ranks what the model is
    offered, and the model decides."""
    matcher = difflib.SequenceMatcher(None, list(heard), list(template), autojunk=False)
    score = 0.0
    anchored = False
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            score += i2 - i1
            anchored = anchored or any(
                w != _HOUR and not _is_number(w) for w in heard[i1:i2]
            )
        elif i2 > i1 and j2 > j1:
            ratio = difflib.SequenceMatcher(
                None, _keys(heard[i1:i2]), _keys(template[j1:j2])
            ).ratio()
            if ratio >= _WORD_REPAIR_FLOOR:
                score += ratio * (j2 - j1)
    if require_anchor and not anchored:
        return 0.0
    return score / max(len(heard), len(template))


def _resolve_hour(word: str | None, hours: Sequence[int]) -> int | None:
    """Step 1 first (a clock word, or a digit by sound), then U1's guess:
    the hour whose consonant skeleton is closest, if it leads clearly."""
    if word is None:
        return None
    if word in _CLOCK_WORD_TO_HOUR:
        hour = _CLOCK_WORD_TO_HOUR[word]
        return hour if hour in hours else None
    digit = resolve_digit_word(word)
    if digit is not None:
        return int(digit) if int(digit) in hours else None
    skeleton = consonant_skeleton(word)
    if not skeleton:
        return None
    ranked = sorted(
        (
            (difflib.SequenceMatcher(None, skeleton, _HOUR_SKELETONS[h]).ratio(), h)
            for h in hours
        ),
        reverse=True,
    )
    if not ranked or ranked[0][0] == 0.0:
        return None
    if len(ranked) > 1 and ranked[0][0] - ranked[1][0] < HOUR_GUESS_MARGIN:
        return None
    return ranked[0][1]


@dataclass(frozen=True)
class SoundCandidate:
    """One phrase-table template scored by sound -- the ranking
    step 4 (template pick) takes its candidate templates from."""

    template: tuple[str, ...]
    score: float
    #: The token, or `None` when the template's hour could not be read.
    token: str | None


def rank_sound_candidates(
    words: Sequence[str], require_anchor: bool = True
) -> list[SoundCandidate]:
    """Every template, best first, with its score over `words`."""
    ranked: list[SoundCandidate] = []
    oclock_at = words.index(_OCLOCK) if _OCLOCK in words else None
    for template, by_hour in _sound_templates().items():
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


def _sound_phrase_match(text: str) -> MatchResult | None:
    """Step 3b. `None` when nothing clears `SOUND_PHRASE_FLOOR`. A rival
    with a *different first word* within `SEPARATION_MIN` makes the result
    ambiguous with `alternatives` (U2); a same-first-word rival never
    blocks. A clear command whose hour cannot be read becomes a short
    partial -- "say again clock"."""
    words = _sound_words(text)
    if not words:
        return None
    ranked = rank_sound_candidates(words)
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
                "rule": next(iter(_sound_templates()[best.template].values())),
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
    return MatchResult(
        token=best.token,
        match_ratio=best.score,
        verb_anchored=True,
        match_step="sound",
    )


def _match_boresight(words: list[str]) -> MatchResult:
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
        scan = difflib.SequenceMatcher(None, verb, _SCAN_VERB).ratio()
        select_verbs = ("target",) if len(tail) == 1 else ("select", "set")
        select = _verb_anchor_ratio(verb, frozenset(select_verbs))
        engage = difflib.SequenceMatcher(None, verb, "engage").ratio()
        if scan >= VERB_FLOOR and scan > max(select, engage) and len(tail) == 1:
            token = "scan_boresight"
        elif (
            select >= VERB_FLOOR
            and select > max(scan, engage)
            and (verb not in _SELECT_TARGET_VERBS or verb in select_verbs)
        ):
            token = "select_target"
    if token is None:
        return MatchResult(
            token=None,
            match_ratio=0.0,
            verb_anchored=_verb_anchor_ratio(verb) >= VERB_FLOOR,
        )
    return MatchResult(
        token=token,
        match_ratio=1.0,
        verb_anchored=True,
        slots=slots,
        match_step="exact",
    )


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
        return _match_boresight(words)
    result = _with_repair_fields(text, rules, anchor_words)
    if (
        result.addressed
        or result.token is not None
        or result.ambiguous
        or result.partial is not None
    ):
        return result
    if _retired_scan(words) is not None:
        return result
    sound = _sound_phrase_match(text)
    if sound is not None:
        return replace(sound, continuations=result.continuations)
    # Imported here: `template_pick` builds on this module's sound ranking.
    from template_pick import build_candidates, to_wire

    return replace(result, pick_candidates=to_wire(build_candidates(text, rules or ())))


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
    """Normalise -> wake word / HVRT bare word -> (rule match | legacy
    match) -> cross-pipeline separation check. See module and
    `MatchResult` docstrings for the full outcome shape.

    `rules` (D1/D8) is the adapter's currently-accepted, immutable rule
    set -- `None`/`()` (no rules, and `server.py`'s own state before the
    first successful `PUT /rules`) runs the legacy matcher alone.

    `anchor_words` (D15) is the caller's own precomputed
    `rule_patterns.rule_anchor_words(rules)` -- `server.py` computes this
    once, at the same `PUT /rules` swap point that sets `rules` itself
    (`rule_patterns.RuleRegistry.swap`), rather than this function
    rebuilding it from `rules` on every transcript. `None` (and every test
    that passes a bare `rules` tuple) falls back to computing it here.

    **D13's tie-break**: a rule and a legacy phrase can both resolve the
    same transcript (the rule engine's own literal fuzz and the legacy
    matcher's `_phrase_match_ratio` repair overlap). When both resolve,
    the higher-ratio one wins outright unless the two ratios are within
    `SEPARATION_MIN`, in which case the result is `ambiguous=True` --
    the disposition two legacy phrases at a near-tie get (E3), one level
    up."""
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
    # branch, including the verb-anchor early-out just below. See
    # `_HVRT_BARE_WORD_TOKENS`'s own comment for the measured collision
    # this sidesteps ("right" fuzzy-anchoring onto `_POINT_VERBS`).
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
    # Relative scans historically permit fillers and a trailing address.
    # Only an installed pattern can resolve the command.
    scan_words = _retired_scan(words)
    if scan_words is not None:
        if rule_match is None and scan_words != rule_words:
            rule_match = (
                _match_rules(active_rules, scan_words) if active_rules else None
            )
        return rule_match or MatchResult(
            token=None, match_ratio=0.0, verb_anchored=True
        )
    legacy_match = _match_legacy(text, words, widened_anchor_words)

    if rule_match is None:
        return legacy_match
    if legacy_match.token is None:
        # Nothing in the legacy pipeline resolved (including "never even
        # verb-anchored") -- the rule stands on its own.
        return rule_match
    best, second = (
        (rule_match, legacy_match)
        if rule_match.match_ratio >= legacy_match.match_ratio
        else (legacy_match, rule_match)
    )
    if (best.match_ratio - second.match_ratio) < SEPARATION_MIN:
        return replace(best, ambiguous=True)
    return best


def _retired_scan(words: list[str]) -> list[str] | None:
    """Return the retired phrase without a trailing address, if present."""
    if words and words[-1] == "petrovich":
        words = words[:-1]
    # Remove with legacy matching. Fuzzy legacy scoring otherwise turns
    # disabled relative scans into compass scans or even "cancel watch".
    if " ".join(words) in {
        "scan left",
        "scan right",
        "scan ahead",
        "scan full",
        "scan all around",
        "full scan",
    }:
        return words
    return None


def _match_legacy(
    text: str, words: list[str], anchor_words: frozenset[str]
) -> MatchResult:
    """The legacy matching pipeline: verb anchor -> (bearing slot |
    phrase match) -> separation check. `match_transcript` runs it
    unconditionally and compares its outcome against a rule match (D13)."""
    verb = words[0]
    if _verb_anchor_ratio(verb, anchor_words) < VERB_FLOOR:
        # Cheap early-out (Decision 4 Layer 2 step 2) -- not the primary
        # defence, see module docstring. Nothing downstream is
        # scored at all.
        return MatchResult(token=None, match_ratio=0.0, verb_anchored=False)

    if "bearing" in words:
        bearing = parse_bearing(text)
        if bearing.heard is not None:
            if bearing.degrees is not None:
                bearing_token = _bearing_verb_token(verb)
                if bearing_token is not None:
                    return MatchResult(
                        token=bearing_token,
                        match_ratio=1.0,
                        verb_anchored=True,
                        slots={"bearing_degrees": bearing.degrees},
                    )
            # Heard digits after "bearing" that either do not name a legal
            # bearing, or a verb that fits no bearing-taking token -- a
            # *detected* recognition error, not a silent one. See module
            # docstring.
            return MatchResult(token=None, match_ratio=0.0, verb_anchored=True)

    # `follow`'s slot resolution (`plans/watch-reporting/plan.md` Decision
    # 2b-i), tried **before** the generic phrase table below, not as a
    # fallback after it -- a clock-only "follow two o'clock" otherwise
    # collides with "report two o'clock"/"scan two o'clock" (the
    # word-sequence score only differs on the verb, and "follow"/"report"
    # both anchor, so it can clear `MATCH_FLOOR` against the wrong
    # family). "follow nearest"/"follow nearest air defence" (Decision
    # 2a's synonym phrasings) and the bare "follow" phrase parse to zero
    # slots here (no descriptor/clock/range word present) and fall through
    # to the ordinary phrase table unchanged.
    if difflib.SequenceMatcher(None, verb, _FOLLOW_VERB).ratio() >= VERB_FLOOR:
        follow_slots = _parse_follow_slots(text)
        if follow_slots is not None:
            return MatchResult(
                token="follow", match_ratio=1.0, verb_anchored=True, slots=follow_slots
            )

    # The slotted crew query (`plans/crew-query-path/plan.md` Decision A),
    # tried before the generic phrase table for the identical reason the
    # `follow` branch above is -- and **after** `follow`, an order that is
    # load-bearing and pinned by a test: `"follow"` and `"report"` are far
    # apart under `SequenceMatcher` so the two branches do not contend,
    # but the follow branch's own comment records this collision
    # class and a reordering must fail a test rather than a sortie.
    #
    # A zero-slot `"report"`/`"describe"`/`"report contacts"`/`"what do
    # you see"` parses to no slots here and falls through to the phrase
    # table, landing on `report_all`.
    if any(
        difflib.SequenceMatcher(None, verb, report_verb).ratio() >= VERB_FLOOR
        for report_verb in _REPORT_VERBS
    ):
        report_slots = _parse_report_slots(text)
        if report_slots is not None:
            if _where_slot_count(report_slots) > 1:
                # Two *where* slots in incompatible frames -- a detected
                # recognition error, deliberately the same shape an
                # illegal bearing returns, so the caller asks rather than
                # picking one (see `_where_slot_count`).
                return MatchResult(token=None, match_ratio=0.0, verb_anchored=True)
            return MatchResult(
                token="report", match_ratio=1.0, verb_anchored=True, slots=report_slots
            )

    # `set identification ...`, ahead of `select
    # target`: both take the verb "set", and the identification noun is
    # what tells them apart (`_parse_identification_slots` returns `None`
    # without it, so "set target ..." falls through unchanged).
    if (
        difflib.SequenceMatcher(None, verb, _SET_IDENTIFICATION_VERB).ratio()
        >= VERB_FLOOR
    ):
        identification_slots = _parse_identification_slots(text)
        if identification_slots is not None:
            return MatchResult(
                token="set_identification",
                match_ratio=1.0,
                verb_anchored=True,
                slots=identification_slots,
            )

    # `select target`/`set target` (`plans/attack-run/plan.md` Decision
    # 14), tried before the generic phrase table for the identical reason
    # `follow`/`report` are -- a clock-only "select two o'clock" would
    # otherwise collide with "report two o'clock"/"scan two o'clock" under
    # the word-sequence score. Ordered after `follow`/`report`: neither
    # verb set ("select"/"set") overlaps either of theirs, so there is no
    # collision to order against, but the same defensive ordering is kept
    # for consistency with the other two slot-resolution branches.
    if any(
        difflib.SequenceMatcher(None, verb, select_verb).ratio() >= VERB_FLOOR
        for select_verb in _SELECT_TARGET_VERBS
    ):
        select_slots = _parse_select_slots(text)
        if select_slots is not None:
            if _where_slot_count(select_slots) + ("mark" in select_slots) > 1:
                return MatchResult(token=None, match_ratio=0.0, verb_anchored=True)
            return MatchResult(
                token="select_target",
                match_ratio=1.0,
                verb_anchored=True,
                slots=select_slots,
            )

    # "group <N>" -- an exact first word: "group" is also a
    # descriptor, so this must not fuzz onto other verbs.
    option = _parse_choose_group(words)
    if option is not None:
        return MatchResult(
            token="choose_group",
            match_ratio=1.0,
            verb_anchored=True,
            slots={"option": option},
        )

    # `step [<count>] left/right/near/far` (`plans/attack-run/plan.md`
    # Decision 6), tried before the generic phrase table for the
    # identical reason the three branches above are. `step`'s own verb
    # does not overlap `follow`/`report`/`select`/`set`, so there is no
    # collision to order against, but the ordering is kept consistent
    # with the others (branch order is pinned by a test).
    if difflib.SequenceMatcher(None, verb, _STEP_VERB).ratio() >= VERB_FLOOR:
        step_slots = _parse_step_slots(text)
        if step_slots is not None:
            return MatchResult(
                token="step", match_ratio=1.0, verb_anchored=True, slots=step_slots
            )

    # `engage` (Decision 15), tried before the generic phrase table for
    # the identical reason. A bare `"engage"`/`"engage target"` parses to
    # no slots here (`_parse_engage_slots` returns `None`) and falls
    # through to the phrase table, landing on `engage` with `slots=None`
    # -- this branch only intercepts the slotted form, "select target"/"report"'s own
    # pattern. (`_ENGAGE_VERBS`' own comment explains why the spec's
    # `attack`/`attack-run` synonym is not admitted.)
    if any(
        difflib.SequenceMatcher(None, verb, engage_verb).ratio() >= VERB_FLOOR
        for engage_verb in _ENGAGE_VERBS
    ):
        engage_slots = _parse_engage_slots(text)
        if engage_slots is not None:
            if _where_slot_count(engage_slots) > 1:
                return MatchResult(token=None, match_ratio=0.0, verb_anchored=True)
            return MatchResult(
                token="engage",
                match_ratio=1.0,
                verb_anchored=True,
                slots=engage_slots,
            )

    # `good <morning|day|evening|night> petrovich`, tried
    # before the generic phrase table for the identical reason the slotted
    # branches above are. No other verb here is close to "good", so there
    # is no collision to order against, but the ordering is kept
    # consistent with the others (branch order is pinned by a test). A
    # bare "good" with no recognised time-of-day word parses to no slots
    # here (`_parse_greeting_slots` returns `None`) and falls through to
    # the phrase table, where it resolves to nothing (`"good"` alone is
    # not one of `greeting`'s recorded phrasings) -- the "say again" shape
    # every other slotted token's unresolved form takes.
    if difflib.SequenceMatcher(None, verb, _GREETING_VERB).ratio() >= VERB_FLOOR:
        greeting_slots = _parse_greeting_slots(text)
        if greeting_slots is not None:
            return MatchResult(
                token="greeting",
                match_ratio=1.0,
                verb_anchored=True,
                slots=greeting_slots,
            )

    # `look`/`sight` (`plans/9k113-scan-procedure/plan-stage2.md`), tried
    # before the generic phrase table for the identical reason the
    # slotted branches above are -- a clock-only "look two o'clock" would
    # otherwise collide with "report two o'clock"/"scan two o'clock"
    # under the word-sequence score. No other verb here overlaps `look`/
    # `sight`, so there is no collision to order against, but the
    # ordering is kept consistent with the others. A bare `"look"`/
    # `"sight"` with no recognised `where`/`distance_km` word parses to
    # no slots here (`_parse_point_slots` returns `None`) and falls
    # through to the phrase table, where it resolves to nothing (neither
    # is a recorded bare phrasing of any other token) -- the "say again"
    # shape every other slotted token's unresolved form takes.
    if any(
        difflib.SequenceMatcher(None, verb, point_verb).ratio() >= VERB_FLOOR
        for point_verb in _POINT_VERBS
    ):
        point_slots = _parse_point_slots(text)
        if point_slots is not None:
            if _where_slot_count(point_slots) > 1 or _has_unaccounted_number(words):
                return MatchResult(token=None, match_ratio=0.0, verb_anchored=True)
            return MatchResult(
                token="point", match_ratio=1.0, verb_anchored=True, slots=point_slots
            )

    # `"what [is at] <where>"` (`plans/9k113-scan-procedure/plan-stage2.md`)
    # -- a second, `"what"`-anchored entry point into the same point-slot
    # parser, deliberately not merged into `_POINT_VERBS` (that tuple's
    # own comment). A `where` slot resolves to `point`; none resolves
    # ("what do you see") falls through unchanged to the ordinary phrase
    # table, where it lands on `report_all`.
    if difflib.SequenceMatcher(None, verb, _WHAT_VERB).ratio() >= VERB_FLOOR:
        what_slots = _parse_point_slots(text)
        if what_slots is not None:
            if _where_slot_count(what_slots) > 1 or _has_unaccounted_number(words):
                return MatchResult(token=None, match_ratio=0.0, verb_anchored=True)
            return MatchResult(
                token="point", match_ratio=1.0, verb_anchored=True, slots=what_slots
            )

    # The flight-goal commands (`turn_heading`/`set_speed`/`speed_step`/
    # `set_altitude`/`altitude_step`) are rules (`config/rules/
    # flight.lua`), matched by `_match_rules` above.

    # "where is it"/"where is that [AAA]", tried before
    # the generic phrase table for the identical reason the slotted
    # branches above are. "where is target" (no pronoun) parses to no
    # slots here (`_parse_where_is_it_slots` returns `None`) and falls
    # through to the phrase table, where it already resolves to
    # `where_is_it` with `slots=None`.
    if difflib.SequenceMatcher(None, verb, _WHERE_IS_IT_VERB).ratio() >= VERB_FLOOR:
        where_is_it_slots = _parse_where_is_it_slots(text)
        if where_is_it_slots is not None:
            return MatchResult(
                token="where_is_it",
                match_ratio=1.0,
                verb_anchored=True,
                slots=where_is_it_slots,
            )

    # "mark it"/"mark that", tried before the generic
    # phrase table for the identical reason. "mark target"/"remember
    # target" parse to no slots here and fall through unchanged to the
    # phrase table, where they already resolve to `mark_target` with
    # `slots=None`.
    if difflib.SequenceMatcher(None, verb, _MARK_TARGET_VERB).ratio() >= VERB_FLOOR:
        mark_slots = _parse_mark_slots(text)
        if mark_slots is not None:
            return MatchResult(
                token="mark_target",
                match_ratio=1.0,
                verb_anchored=True,
                slots=mark_slots,
            )

    # "watch it"/"watch that", dispatching `follow`'s own
    # token/handler (`_parse_watch_slots`' own docstring). "watch
    # nearest"/"watch nearest air defence" parse to no slots here (no
    # referent word heard) and fall through unchanged to the phrase
    # table, where they already resolve to `watch_nearest`/`watch_
    # nearest_air_defence`.
    if difflib.SequenceMatcher(None, verb, _WATCH_VERB).ratio() >= VERB_FLOOR:
        watch_slots = _parse_watch_slots(text)
        if watch_slots is not None:
            return MatchResult(
                token="follow", match_ratio=1.0, verb_anchored=True, slots=watch_slots
            )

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


# Built here, once the matcher it runs over every phrase exists, so the first
# missed transcript in flight does not pay for it (~80 ms measured).
_sound_templates()
