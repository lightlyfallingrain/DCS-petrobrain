"""Tests for `command_matcher.py` -- Stage 2 of `plans/inbound-speech/
plan.md`: normalise -> verb anchor -> (bearing slot | phrase match) ->
separation check.

Fixture strings (`_AMBIGUOUS_PROBE` in particular) were picked by directly
measuring `difflib.SequenceMatcher` ratios against real `vocabulary.PHRASES`
entries, not guessed -- see the module docstring on why an ambiguous case
needs genuinely tied ratios rather than "two similar-looking phrases"."""

from __future__ import annotations

from pathlib import Path

import pytest
from direction_rules import DIRECTIONS
from targeting_rules import TARGETING

import command_matcher
from command_matcher import (
    MATCH_FLOOR,
    SEPARATION_MIN,
    VERB_ANCHOR_WORDS,
    VERB_FLOOR,
    MatchResult,
    _phrase_match_ratio,
    match_transcript,
    opens_with_wake_word,
)
from rule_patterns import CompiledPattern, CompiledRule, parse_pattern
from vocabulary import bearing_phrase, normalize_for_match


def _rule(rule_id: str, pattern: str) -> CompiledRule:
    """Mirrors `test_command_matcher_rules.py`'s own helper -- builds a
    `CompiledRule` directly from a hand-copied pattern string (module
    independence: this module cannot import `config/rules/flight.lua`
    from body-layer, so the pattern string must stay in sync by hand)."""
    return CompiledRule(
        id=rule_id, patterns=(CompiledPattern(pattern, parse_pattern(pattern)),)
    )


#: `plans/set-mark/plan.md` Stage 5 -- a stand-in for `config/rules/
#: marks.lua`'s own `mark_target` rule (two literal patterns), just
#: enough for `match_transcript`'s anchor-word widening; this module
#: cannot import the real Lua file (module independence).
_MARK_TARGET_RULE = CompiledRule(
    id="mark_target",
    patterns=(
        CompiledPattern("mark target", parse_pattern("mark target")),
        CompiledPattern("remember target", parse_pattern("remember target")),
    ),
)


#: "scan est" scores an identical 0.941 `SequenceMatcher` ratio against
#: both "scan east" (`scan_bearing_e`) and "scan west" (`scan_bearing_w`)
#: -- a genuine tie, not an approximation, verified against the real
#: vocabulary while writing this test.
_AMBIGUOUS_PROBE = "scan est"


def test_verb_floor_and_match_floor_are_the_measured_bench_cutoff() -> None:
    """`MATCH_FLOOR` must stay the exact figure `tools/stt_bench.py`'s own
    `_MATCH_CUTOFF` uses -- that bench run is what produced Stage 1's
    99.2% result, so a silent drift here would mean the matcher no longer
    matches what was actually measured. `VERB_FLOOR` is deliberately
    *lower* than `MATCH_FLOOR` (0.5 vs 0.6, not the same figure) -- see
    `command_matcher.py`'s own comment on `VERB_FLOOR` for the asymmetry:
    a false anchor costs one phrase-scoring pass that almost always
    rejects it anyway, a false rejection silently discards a command the
    player actually spoke, so the anchor errs toward admitting."""
    assert MATCH_FLOOR == 0.6
    assert VERB_FLOOR == 0.5
    assert VERB_FLOOR < MATCH_FLOOR


def test_exact_phrase_hits_every_token_family() -> None:
    """One canonical phrase from each of the vocabulary's shapes -- a
    plain command, a compass scan, a watch/cancel legacy token, a bare
    report -- all resolve at `match_ratio=1.0`, verb-anchored, unambiguous.

    **`"report east"` and `"report three o'clock"` are deliberately not
    among these cases** (`plans/crew-query-path/plan.md` Decision A): the
    slotted report branch sits in front of the phrase table, so both
    resolve to the `report` token carrying a parsed slot, not to
    `report_bearing_e`/`report_clock_3`. The legacy tokens stay in
    `vocabulary.TOKENS` for the F10 path, the bench corpus and body-layer's
    dispatch, but voice does not reach them -- pinned by
    `TestSlottedReport.test_legacy_report_forms_now_resolve_to_the_slotted_
    token` below. Bare `"report"` keeps this test's report-family coverage,
    and is the one report form that must still resolve to a legacy
    token."""
    cases = {
        "watch nearest": "watch_nearest",
        "watch nearest air defence": "watch_nearest_air_defence",
        "cancel task": "cancel_task",
        "scan north": "scan_bearing_n",
        "report": "report_all",
        # Stage 5 (plans/voice-command-completeness/plan.md Decision 5) --
        # the new ownship-relative o'clock scan family, matched the same
        # way its report-family sibling already is above.
        "scan one o'clock": "scan_clock_1",
        "say again": "say_again",
    }
    for text, expected_token in cases.items():
        result = match_transcript(text, rules=DIRECTIONS + TARGETING)
        assert result == MatchResult(
            token=expected_token, match_ratio=1.0, verb_anchored=True
        ), text


def test_verb_anchor_rejects_non_command_speech() -> None:
    """A first word not close to any known verb stops the whole scoring
    pipeline at the anchor step: no token, no phrase scoring,
    `verb_anchored=False`.

    Deliberately **not** the out-of-vocabulary probe from `research/
    2026-09-19-whisper-contract-and-grammar-probe.md` ("the weather is
    quite nice today") -- measured while writing this test, `"the"`
    scores a 0.667 `SequenceMatcher` ratio against `"hey"`, clearing
    `VERB_FLOOR` (0.6) and false-anchoring. That is a genuine finding
    about fuzzy matching against very short verb-anchor words (`"hey"`,
    `"say"`, `"full"` are all 3-4 letters, where almost anything scores
    reasonably high), not a bug in this test -- flagged for Stage 6
    re-tuning rather than fixed here, since `VERB_FLOOR` is explicitly
    Stage 1's `MATCH_FLOOR` reused, not a verb-specific measurement."""
    result = match_transcript("quite a nice day for flying today", rules=DIRECTIONS)
    assert result == MatchResult(token=None, match_ratio=0.0, verb_anchored=False)


def test_empty_transcript_does_not_anchor() -> None:
    result = match_transcript("   ", rules=DIRECTIONS)
    assert result == MatchResult(token=None, match_ratio=0.0, verb_anchored=False)


def test_separation_check_catches_a_genuine_tie() -> None:
    """Decision 4 Layer 2 step 4: two different-token candidates within
    `SEPARATION_MIN` of each other must never resolve to a silent pick --
    `ambiguous=True`, and `token` still names the best candidate (needed
    so a confirm question can describe it)."""
    result = match_transcript(_AMBIGUOUS_PROBE, rules=DIRECTIONS)
    assert result.verb_anchored is True
    assert result.ambiguous is True
    assert result.token in ("scan_bearing_e", "scan_bearing_w")
    assert result.match_ratio >= MATCH_FLOOR


def test_close_but_separated_candidates_are_not_ambiguous() -> None:
    """A control for the separation test above: "scan east" is an exact
    hit (ratio 1.0), so even though "scan west" is a close neighbour in
    the phrase table, the gap comfortably clears `SEPARATION_MIN` and this
    must resolve cleanly, not ambiguously."""
    result = match_transcript("scan east", rules=DIRECTIONS)
    assert result == MatchResult(
        token="scan_bearing_e", match_ratio=1.0, verb_anchored=True
    )


_SCANS = tuple(_rule("scan_" + d, "scan " + d) for d in ("left", "right", "ahead")) + (
    CompiledRule(
        id="scan_full",
        patterns=tuple(
            CompiledPattern(p, parse_pattern(p))
            for p in ("scan full", "full scan", "scan all around")
        ),
    ),
)


def test_relative_scans_require_active_rules() -> None:
    from rule_patterns import compile_rules
    from server import _legacy_probe
    from template_pick import build_candidates
    from vocabulary import FREE_SPEECH_GUARD

    raw = [(r.id, tuple(p.pattern for p in r.patterns)) for r in _SCANS]
    accepted, rejected = compile_rules(raw, _legacy_probe, FREE_SPEECH_GUARD)
    assert not rejected
    assert build_candidates("skan lift", tuple(accepted))[0].token == "scan_left"
    for rule in _SCANS:
        for pattern in rule.patterns:
            others = tuple(r for r in _SCANS if r.id != rule.id)
            for phrase in (pattern.pattern, pattern.pattern + ", Petrovich"):
                for rules in ((), others):
                    disabled = match_transcript(phrase, rules=rules)
                    assert disabled.token is None
                    assert not disabled.pick_candidates
                assert match_transcript(phrase, rules=_SCANS).token == rule.id


def test_fuzzy_repair_below_exact_match() -> None:
    """A one-character-off phrase ("scan lft") still resolves via fuzzy
    matching, with a ratio below 1.0 reflecting the imperfect match."""
    result = match_transcript("scan lft", rules=_SCANS)
    assert result.token == "scan_left"
    assert result.verb_anchored is True
    assert MATCH_FLOOR <= result.match_ratio < 1.0


def test_legal_bearing_resolves_via_the_parsed_slot_not_the_phrase_table() -> None:
    """A bearing far outside `vocabulary.PHRASES["scan_bearing_deg"]`'s
    small sampled set (e.g. 175) must still resolve -- proving this goes
    through `parse_bearing`, not a fuzzy match against the sample."""
    phrase = bearing_phrase("scan", 175)
    result = match_transcript(phrase, rules=DIRECTIONS)
    assert result == MatchResult(
        token="scan_bearing_deg",
        match_ratio=1.0,
        verb_anchored=True,
        slots={"bearing_degrees": 175},
    )


def test_legal_bearing_report_verb() -> None:
    phrase = bearing_phrase("report", 90)
    result = match_transcript(phrase, rules=DIRECTIONS)
    assert result == MatchResult(
        token="report_bearing_deg",
        match_ratio=1.0,
        verb_anchored=True,
        slots={"bearing_degrees": 90},
    )


def test_illegal_bearing_is_a_detected_error_not_a_fallthrough() -> None:
    """333 is not a multiple of 5 -- `parse_bearing` reports `heard` but
    not `degrees`. This must NOT fall through as an ordinary non-command
    transcript (`verb_anchored=False`): a verb clearly anchored, so the
    caller is expected to say "say again", not silently drop this on the
    typed-text floor."""
    result = match_transcript("scan bearing three three three", rules=DIRECTIONS)
    assert result.verb_anchored is True
    assert result.token is None
    assert result.ambiguous is False
    assert result.slots is None


def test_never_mind_anchors_despite_not_being_in_the_plans_prose_list() -> None:
    """`vocabulary.py`'s own docstring: `base.en` splits a spoken
    "nevermind" into two words ("Never mind."), which is exactly why
    `PHRASES["cancel_nevermind"]` carries `"never mind"` as its own entry.
    `VERB_ANCHOR_WORDS` must include "never" or this phrasing could never
    anchor at all -- see `command_matcher.py`'s module docstring for why
    the derived verb set is a deliberate superset of Decision 4 REVISED's
    prose enumeration."""
    assert "never" in VERB_ANCHOR_WORDS
    result = match_transcript("never mind")
    assert result == MatchResult(
        token="cancel_nevermind", match_ratio=1.0, verb_anchored=True
    )


_NOT_A_COMMAND = MatchResult(token=None, match_ratio=0.0, verb_anchored=False)
#: `plans/brain-tool-calls/plan.md` D4's wire note -- the wake-word branch
#: of `_NOT_A_COMMAND`'s own outcome (same token/match_ratio/verb_anchored
#: shape), but `addressed=True`: this is what tells body-layer to route
#: the utterance to the brain rather than treat it as unheard free speech.
_ADDRESSED_NOT_A_COMMAND = MatchResult(
    token=None, match_ratio=0.0, verb_anchored=False, addressed=True
)


@pytest.mark.parametrize(
    "text",
    [
        # The two from the 2026-10-20 speech log that got "say again".
        "Petrovich, where is mark one?",
        "Petrovich, where are we?",
        # A command phrasing after the wake word still goes to the brain:
        # user direction, 2026-10-25, AA-B7.
        "Petrovich, scan left",
        "Petrovich, report left",
        "Petrovich, describe.",
        "Hey, Petrovich! What do you see?",
        "hey petrovich",
        "Petrovich.",
        # Filler before the name is not a word before it.
        "um, Petrovich, where are we?",
        # Whisper's other spelling of the name, and a near miss of it.
        "Petrovitch, where are we?",
        "Petrowich, where are we?",
    ],
)
def test_opening_wake_word_is_free_speech_for_the_brain(text: str) -> None:
    """`[[AA-B7]]`: a transmission opening with "[hey] Petrovich" is never
    a command attempt, so body-layer routes it to the brain rather than
    answering "say again". This replaces a test that pinned
    `"hey petrovich"` anchoring as the `wake_petrovich` command -- the
    defect itself."""
    assert match_transcript(text) == _ADDRESSED_NOT_A_COMMAND


@pytest.mark.parametrize(
    ("text", "token"),
    [
        # "Petrovich later in the sentence does not trigger that."
        ("scan left, Petrovich", "scan_left"),
        ("good morning Petrovich", "greeting"),
        ("scan left", "scan_left"),
    ],
)
def test_wake_word_only_counts_at_the_start(text: str, token: str) -> None:
    assert match_transcript(text, rules=_SCANS + _CREW).token == token


def test_wake_floor_rejects_words_that_only_begin_like_the_name() -> None:
    for word in ("petro", "petrol", "pedro"):
        assert not opens_with_wake_word([word, "where", "are", "we"])
    assert not opens_with_wake_word(["hey"])
    assert not opens_with_wake_word(["hey", "scan", "left"])
    assert not opens_with_wake_word([])


def test_separation_min_is_measured_none_available_and_documented_as_such() -> None:
    """Not a behavioural assertion -- guards the constant's value itself,
    since its own comment says it is unmeasured; this fails loudly if
    someone quietly changes the figure without updating the comment."""
    assert SEPARATION_MIN == 0.05


# --- Regression: the verb-anchor / whole-string-scoring false-positive ----
# --- command-execution bug a reviewer found live on this branch ----------


def test_look_at_that_does_not_execute_scan_ahead() -> None:
    """The reviewer's own smoking-gun case: under the old character-stream
    `difflib.SequenceMatcher`/`get_close_matches` scoring, this scored
    0.727 against `scan_ahead` ("look ahead") and cleared `MATCH_FLOOR` --
    a false command execution from ordinary speech, not spurious "say
    again" noise. Must resolve to no token at all now."""
    result = match_transcript("look at that")
    assert result.token is None
    assert result.ambiguous is False


def test_watch_out_does_not_execute_watch_nearest() -> None:
    """The reviewer's second smoking-gun case: scored 0.636 against
    `watch_nearest` under the old scoring, also clearing `MATCH_FLOOR`."""
    result = match_transcript("watch out")
    assert result.token is None


def test_report_says_otherwise_does_not_match() -> None:
    """A third sentence from the same failure family named in the review
    (`"report", "watch", "look", "scan", "say", "stop", "cancel", "full"`
    are all both command verbs and ordinary English words)."""
    result = match_transcript("report says otherwise", rules=DIRECTIONS)
    assert result.token is None


def test_phrase_match_ratio_word_sequence_scoring() -> None:
    """Pins `_phrase_match_ratio`'s exact numbers against the reviewer's
    own verification table (`plans/inbound-speech/review.md`'s required
    fix): false positives score low, real mishearings still score at or
    above `MATCH_FLOOR`, each figure checked against the one phrase it is
    plausibly a mishearing/false-positive of. A silent change to the
    scoring algorithm that shifts any of these numbers needs to be a
    deliberate, reviewed decision, not an accidental side effect of an
    unrelated refactor."""
    cases: list[tuple[str, str, float]] = [
        ("look at that", "scan ahead", 0.0),
        ("watch out", "watch nearest", 0.5),
        ("this kind of stuff", "cancel task", 0.0),
        ("it's kind of full", "scan full", 0.25),
        ("scan the trucks on the road", "scan bearing three two zero", 1 / 6),
        ("report so", "report south", 0.7857142857142857),
        ("report conducts", "report contacts", 0.875),
        ("scan left", "scan left", 1.0),
    ]
    for heard, phrase, expected in cases:
        heard_words = tuple(normalize_for_match(heard).split())
        phrase_words = tuple(normalize_for_match(phrase).split())
        ratio = _phrase_match_ratio(heard_words, phrase_words)
        assert ratio == pytest.approx(expected), (heard, phrase)


def test_phrase_match_ratio_finds_real_mishearings_above_floor() -> None:
    """The other half of the reviewer's table: real mishearings clear
    `MATCH_FLOOR` against their *best* candidate in the whole phrase
    table (not necessarily the single phrase named in the table above --
    "walk ahead" is closest to "look ahead", not "scan ahead", and both
    map to `scan_ahead` anyway)."""
    best_clock_left = max(
        _phrase_match_ratio(
            tuple(normalize_for_match("clock left").split()),
            tuple(normalize_for_match(phrase).split()),
        )
        for phrase in ("scan left", "look left")
    )
    assert best_clock_left >= MATCH_FLOOR

    best_walk_ahead = max(
        _phrase_match_ratio(
            tuple(normalize_for_match("walk ahead").split()),
            tuple(normalize_for_match(phrase).split()),
        )
        for phrase in ("scan ahead", "look ahead")
    )
    assert best_walk_ahead >= MATCH_FLOOR

    assert match_transcript("scan lft", rules=_SCANS).token == "scan_left"


def test_skin_bearing_315_matches_end_to_end() -> None:
    """`"skin bearing 315"` is an **actual whisper transcript from the
    user's own recorded corpus** (a mishearing of "scan bearing three one
    five"), not a hypothetical fixture -- see `plans/inbound-speech/
    review.md`'s follow-up finding. At the old `VERB_FLOOR` (0.6, the same
    as `MATCH_FLOOR`), `ratio("skin", "scan")` = 0.5 failed to anchor at
    all, so a command the player really spoke would have silently fallen
    through as free speech -- a wrong action, not a missed one, and
    exactly the failure class Stage 1's whole bench exists to avoid.
    `VERB_FLOOR` was lowered to 0.5 specifically to admit this case."""
    result = match_transcript("skin bearing 315", rules=DIRECTIONS)
    assert result == MatchResult(
        token="scan_bearing_deg",
        match_ratio=1.0,
        verb_anchored=True,
        slots={"bearing_degrees": 315},
    )


def test_walk_ahead_matches_end_to_end() -> None:
    """A mishearing of "look ahead" (`ratio("walk", "look")` = 0.5) --
    the second case the lowered `VERB_FLOOR` was required to admit,
    alongside `test_skin_bearing_315_matches_end_to_end`'s real corpus
    case.

    **Resolves to `point`'s `relative` slot, not `scan_ahead`, since
    `plans/9k113-scan-procedure/plan-stage2.md`** -- `"look"` is no
    longer an alias of `scan` (`vocabulary.PHRASES["scan_ahead"]` no
    longer carries a `"look ahead"` phrasing at all), so a mishearing
    that lands on `"look"` now anchors `point`'s own verb branch
    (`VERB_FLOOR`, 0.5, admits `ratio("walk","look")`) before the generic
    phrase table is ever reached -- `_parse_point_slots("walk ahead")`
    resolves `relative="ahead"` the same way `"look ahead"` itself would.
    This is the intended consequence of removing `"look ahead"` from
    `scan_ahead`'s phrase list, not a regression: before Stage 2, `"walk
    ahead"` had no `point` token to collide with and fell through to
    `scan_ahead` via its removed `"look ahead"` phrasing; now that `look`
    means the 9K113 specifically, the more faithful reading of this exact
    mishearing is the sight command, not the naked-eye/binocular scan."""
    result = match_transcript("walk ahead")
    assert result.token == "point"
    assert result.slots == {"relative": "ahead"}
    assert result.match_ratio == 1.0


def test_lowering_verb_floor_does_not_reopen_the_false_positives() -> None:
    """The required check before shipping a looser `VERB_FLOOR`: none of
    the reviewer's original false-positive fixtures (or the two later
    additions covering the rest of the ordinary-English-word verb set)
    may resolve to a token end to end just because more transcripts now
    clear the anchor."""
    still_rejected = [
        "look at that",
        "watch out",
        "report says otherwise",
        "this kind of stuff",
        "it's kind of full",
        "the tanks are on the ridge",
        "scan the trucks on the road",
    ]
    for text in still_rejected:
        result = match_transcript(text)
        assert result.token is None, text
        assert result.ambiguous is False, text


def test_scan_left_vs_scan_right_and_scan_north_vs_scan_south() -> None:
    """The separation-check pair the reviewer verified by hand: "scan
    left" against *scan right* scores 0.5 (below `MATCH_FLOOR`, correctly
    rejected as that token); "scan north" against *scan south* scores 0.8,
    a real but losing runner-up to the 1.0 exact hit -- resolved by the
    separation check, not ambiguous."""
    left = tuple(normalize_for_match("scan left").split())
    right = tuple(normalize_for_match("scan right").split())
    assert _phrase_match_ratio(left, right) == 0.5

    north = tuple(normalize_for_match("scan north").split())
    south = tuple(normalize_for_match("scan south").split())
    assert _phrase_match_ratio(north, south) == 0.8

    # And the full pipeline: "scan north" resolves cleanly, not ambiguously
    # -- the runner-up "scan south" is a different token but 0.8 is not
    # within SEPARATION_MIN of the 1.0 exact hit.
    result = match_transcript("scan north", rules=DIRECTIONS)
    assert result == MatchResult(
        token="scan_bearing_n", match_ratio=1.0, verb_anchored=True
    )


def test_filler_words_do_not_cost_a_match() -> None:
    """Filler actively depresses the score of the intended command.

    `_phrase_match_ratio` divides by the longer word count, so every
    unnecessary word a player says counts against them. These three all
    scored 0.500 -- rejections -- before filler was stripped.
    """
    assert (
        match_transcript("um scan the left", rules=_SCANS + TARGETING).token
        == "scan_left"
    )
    assert (
        match_transcript("scan to the right", rules=_SCANS + TARGETING).token
        == "scan_right"
    )
    assert match_transcript("cancel the task", rules=TARGETING).token == "cancel_task"
    assert (
        match_transcript("watch the nearest contact", rules=TARGETING).token
        == "watch_nearest"
    )


def test_filler_stripping_does_not_reopen_the_false_positives() -> None:
    """Stripping words raises scores, so the adversarial set is re-pinned.

    Removing words shortens the transcript and therefore inflates every
    ratio, which is exactly the direction that could resurrect the
    false-execution bug this matcher was rewritten to fix. Each of these
    resolved to a real command at some point during that bug's life.
    """
    for text in (
        "look at that",
        "watch out",
        "the tanks are on the ridge",
        "scan the trucks on the road",
        "this kind of stuff",
        "it's kind of full",
    ):
        assert match_transcript(text).token is None, text


def test_descriptive_speech_is_not_pulled_into_a_command() -> None:
    """The case that decided how short `FILLER_WORDS` should be.

    A wider list including "of"/"on"/"in"/"this"/"that" gave identical
    gains on every real phrasing while pulling this one up to a
    `scan_left` match. It is description, not an order, and under the
    two-tier design it belongs to the brain rather than the matcher.
    """
    assert match_transcript("scan the ridge on the left").token is None


def test_an_all_filler_transmission_stays_an_ordinary_no_match() -> None:
    """Stripping must not empty the transcript into a different path.

    What matters is that no command resolves. `verb_anchored` is
    deliberately not asserted either way: "okay" scores 0.571 against a
    real verb, clearing the intentionally loose `VERB_FLOOR`, so it
    reports anchored-but-unresolved and body will answer "say again"
    rather than passing it to the brain.

    Whether that is the right answer for a bare acknowledgement is a
    live question -- a player saying "okay" is not asking for anything
    and may not want to be asked to repeat it -- but it follows from the
    loose anchor being correct elsewhere, and guessing at it here would
    pin behaviour nobody has decided. Recorded in
    `plans/inbound-speech/plan.md` instead.
    """
    assert match_transcript("okay").token is None


class TestNarrowCancels:
    """`cancel scan` / `cancel watch` by voice (user, 2026-09-23).

    These tokens existed on the F10 menu first and were deliberately kept
    out of the spoken vocabulary, because this subproject's 99.2% gate was
    measured on a recorded corpus that contains no examples of them. The
    user's answer was that a menu-only way to say something they are
    already saying out loud is the wrong side of that trade. The risk that
    remains is real and worth naming: **these two phrasings are unbenched**
    -- the tests below prove they are unambiguous against the rest of the
    vocabulary, which is a different claim from proving whisper hears them.
    """

    def test_cancel_scan_resolves(self) -> None:
        assert match_transcript("cancel scan").token == "cancel_scan"

    def test_cancel_watch_resolves(self) -> None:
        assert match_transcript("cancel watch").token == "cancel_watch"

    def test_stop_scan_is_a_cancel_not_a_silence_request(self) -> None:
        """`stop` alone silences Petrovich, so the two readings share a
        first word. The stop rule counts only when the whole transmission
        is that single word, which is what keeps these apart."""
        assert match_transcript("stop scan").token == "cancel_scan"
        assert match_transcript("stop scanning").token == "cancel_scan"
        assert match_transcript("stop watch").token == "cancel_watch"
        assert match_transcript("stop watching").token == "cancel_watch"

    def test_a_bare_stop_still_silences(self) -> None:
        assert match_transcript("stop", rules=_CREW).token == "stop_talking"

    def test_a_bare_cancel_stays_the_all_modes_form(self) -> None:
        """An unqualified "cancel" cannot name which mode it means, and
        guessing is exactly what the narrow tokens were introduced to
        stop. The all-modes reading is the honest one, and its readback
        names everything it stopped."""
        assert match_transcript("cancel").token == "cancel_task"
        assert match_transcript("cancel task").token == "cancel_task"

    def test_the_three_cancels_are_separable(self) -> None:
        """None of them is ambiguous against the others -- the property
        that matters, since all three destroy standing state."""
        for phrase in ("cancel", "cancel task", "cancel scan", "cancel watch"):
            assert match_transcript(phrase).ambiguous is False, phrase

    def test_a_scan_command_is_not_a_cancel(self) -> None:
        """ "scan left" and "cancel scan" share a word; confusing them
        would start a scan when the pilot asked to end one."""
        assert match_transcript("scan left", rules=_SCANS).token == "scan_left"


class TestSilence:
    """`silence` by voice (`plans/silence-command/implementation.md`, user
    direction 2026-10-04) -- mutes Petrovich absolutely, including urgent
    callouts, until any dispatched command clears it. **Unbenched, like
    `cancel_scan`/`cancel_watch` before it**: these three phrasings have no
    recordings in this corpus, so the tests below prove only that they are
    unambiguous against the rest of the vocabulary and do not falsely fire
    on ordinary sentences that merely contain one of their words -- not
    that whisper actually hears them on this speaker's voice.

    A fourth candidate, bare "quiet", was measured and rejected
    because as a
    one-word phrase it would have become a verb-anchor word 0.889 close to
    the ordinary English word "quite", which broke
    `test_verb_anchor_rejects_non_command_speech` below. "quiet" survives
    only inside "be quiet", where it is not the first word and so never
    becomes an anchor.
    """

    def test_all_three_phrasings_resolve(self) -> None:
        for phrase in ("silence", "be quiet", "shut up"):
            result = match_transcript(phrase, rules=_CREW)
            assert result.token == "silence", phrase
            assert result.match_ratio == 1.0, phrase
            assert result.ambiguous is False, phrase

    def test_does_not_steal_stop_talking(self) -> None:
        """`"stop"` alone must keep meaning "stop talking right now", not
        fall through to "say nothing from here on"."""
        assert match_transcript("stop", rules=_CREW).token == "stop_talking"

    def test_does_not_steal_the_cancel_family(self) -> None:
        for phrase in ("cancel", "cancel task", "cancel scan", "cancel watch"):
            assert match_transcript(phrase, rules=_CREW).token != "silence", phrase

    def test_adversarial_sentences_do_not_falsely_fire(self) -> None:
        """Ordinary sentences containing "quiet"/"shut"/"silence"/"be" as
        an incidental word must not execute the command -- `token=None`
        (say-again at most) is the correct outcome, never a false
        `silence`."""
        for phrase in (
            "be careful",
            "shut the door",
            "silence is golden",
            "quiet down there",
            "report quietly",
            "stay quiet",
        ):
            assert match_transcript(phrase, rules=_CREW).token != "silence", phrase

    def test_silence_is_separable_from_everything_else(self) -> None:
        for phrase in ("silence", "be quiet", "shut up"):
            assert match_transcript(phrase, rules=_CREW).ambiguous is False, phrase


# --- follow: watch's synonym (plans/watch-reporting/plan.md Decision 2a) ---


def test_follow_nearest_is_a_synonym_for_watch_nearest() -> None:
    result = match_transcript("follow nearest", rules=TARGETING)
    assert result.token == "watch_nearest"
    assert result.match_ratio == 1.0
    assert result.ambiguous is False


def test_follow_nearest_air_defence_is_a_synonym() -> None:
    result = match_transcript("follow nearest air defence", rules=TARGETING)
    assert result.token == "watch_nearest_air_defence"
    assert result.ambiguous is False


def test_stop_following_and_cancel_follow_are_synonyms_for_cancel_watch() -> None:
    assert match_transcript("stop following").token == "cancel_watch"
    assert match_transcript("cancel follow").token == "cancel_watch"


def test_follow_is_derived_into_the_verb_anchor_words() -> None:
    from command_matcher import VERB_ANCHOR_WORDS

    assert "follow" in VERB_ANCHOR_WORDS


# --- follow slot resolution (plans/watch-reporting/plan.md Decision 2b) ----


def test_follow_with_all_three_slots_resolves_to_the_follow_token() -> None:
    result = match_transcript("follow armor two o'clock three km", rules=TARGETING)
    assert result.token == "follow"
    assert result.verb_anchored is True
    assert result.ambiguous is False
    assert result.slots == {"descriptor": "armor", "clock": 2, "range_km": 3}


def test_follow_with_only_a_descriptor() -> None:
    result = match_transcript("follow the sam", rules=TARGETING)
    assert result.token == "follow"
    assert result.slots == {"descriptor": "sam"}


def test_follow_with_only_a_clock() -> None:
    result = match_transcript("follow two o'clock", rules=TARGETING)
    assert result.token == "follow"
    assert result.slots == {"clock": 2}


def test_follow_with_only_a_range() -> None:
    result = match_transcript("follow three km", rules=TARGETING)
    assert result.token == "follow"
    assert result.slots == {"range_km": 3}


def test_bare_follow_alone_has_no_slots() -> None:
    """A bare "follow" (no qualifiers) resolves via the ordinary phrase
    table (Decision 2b-i's own `PHRASES["follow"] = ("follow",)` entry),
    not the slot fallback -- `slots` stays `None`, which is what tells the
    body-layer resolver there is nothing to match against."""
    result = match_transcript("follow", rules=TARGETING)
    assert result.token == "follow"
    assert result.slots is None


def test_follow_nearest_is_still_the_watch_nearest_synonym_not_the_follow_token() -> (
    None
):
    """The phrase table must win over the slot fallback for the exact
    synonym phrasings -- `_parse_follow_slots` is never even consulted."""
    result = match_transcript("follow nearest", rules=TARGETING)
    assert result.token == "watch_nearest"
    assert result.slots is None


def test_follow_with_no_recognisable_slots_says_again() -> None:
    """A follow-anchored utterance whose words parse to zero slots (and
    which does not match any enumerated phrase) is a detected recognition
    gap, not a silent fallthrough."""
    result = match_transcript("follow the thing over there")
    assert result.verb_anchored is True
    assert result.token is None


# -- plans/attack-run/plan.md Decision 14 (select_target/drop_target) ---


def test_select_target_with_descriptor_and_clock_resolves() -> None:
    result = match_transcript("select target armor two o'clock", rules=TARGETING)
    assert result.token == "select_target"
    assert result.verb_anchored is True
    assert result.ambiguous is False
    assert result.slots == {"descriptor": "armor", "clock": 2}


def test_set_target_is_the_second_legal_verb() -> None:
    result = match_transcript("set target north", rules=TARGETING)
    assert result.token == "select_target"
    assert result.slots == {"sector": "north"}


def test_select_target_with_only_a_descriptor() -> None:
    result = match_transcript("select target the sam", rules=TARGETING)
    assert result.token == "select_target"
    assert result.slots == {"descriptor": "sam"}


def test_select_without_the_word_target_never_reaches_the_slot_parser() -> None:
    """`"target"` must actually be heard -- `_parse_select_slots` must
    refuse (returning `None`) so `match_transcript` falls through to the
    ordinary phrase table rather than acting on slots nobody said."""
    result = match_transcript("select the armor two o'clock")
    assert result.slots is None


def test_set_the_throttle_does_not_false_fire() -> None:
    """A real adversarial sentence: `"set"` anchors as a verb (it is a
    legal first word of `select_target`'s own phrase table), but with no
    `"target"` and no slot this must not resolve to any command."""
    result = match_transcript("set the throttle to idle")
    assert result.token is None


def test_drop_target_matches_the_exact_phrase() -> None:
    result = match_transcript("drop target", rules=TARGETING)
    assert result.token == "drop_target"
    assert result.slots is None


def test_several_confirm_band_answer_words_do_anchor_a_verb() -> None:
    """A cross-subproject fact `body-layer` depends on, recorded here
    because this is the side that owns it.

    `belief.voice_commands` classifies answers to a confirm question
    ("<X>, confirm?") from its own small word set, and for multi-word
    utterances it consults `verb_anchored` to tell an answer from a
    command. It must *not* consult it for a bare answer word, and this
    test is why: `VERB_FLOOR` (0.5) is deliberately permissive fuzzy
    matching, so several plain English answers clear it against real
    command verbs -- "roger" scores 0.55 against "report". "Disregard" is
    stronger still: it is a literal `cancel_nevermind` phrasing.

    Nothing here is a defect in this module -- the floor's asymmetry is
    deliberate (see `VERB_FLOOR`'s own comment). It is a coupling body-layer
    had to be told about, and it was found only after a body-layer change
    broke bare "roger" and "negative" in the confirm band. If a future
    change to the phrase table makes one of these *stop* anchoring, that is
    fine and this test should be updated; it exists so the reverse -- more
    answer words silently starting to anchor -- is visible here rather than
    in the cockpit.
    """
    for word in ("roger", "ok", "okay", "negative", "nope", "belay", "disregard"):
        assert match_transcript(word).verb_anchored is True, word


# -- plans/attack-run/plan.md Decision 6 (step) --------------------------


def test_step_right_resolves_with_direction_slot() -> None:
    result = match_transcript("step right", rules=TARGETING)
    assert result.token == "step"
    assert result.verb_anchored is True
    assert result.ambiguous is False
    assert result.slots == {"direction": "right"}


def test_step_with_a_count_resolves_both_slots() -> None:
    result = match_transcript("step two left", rules=TARGETING)
    assert result.token == "step"
    assert result.slots == {"direction": "left", "count": 2}


def test_step_near_and_far_resolve_via_synonyms() -> None:
    assert match_transcript("step closer", rules=TARGETING).slots == {
        "direction": "near"
    }
    assert match_transcript("step further", rules=TARGETING).slots == {
        "direction": "far"
    }


def test_step_with_no_direction_never_reaches_a_command() -> None:
    """`_parse_step_slots` returns `None` without a direction word --
    `"step"` has no bare phrasing of its own, so this falls all the way
    through to no command at all, not a silent pick."""
    result = match_transcript("step aside")
    assert result.token is None


# -- plans/attack-run/plan.md Decision 15 (engage/disengage) -------------


def test_engage_with_slots_resolves_what_and_where() -> None:
    result = match_transcript("engage armor north", rules=TARGETING)
    assert result.token == "engage"
    assert result.verb_anchored is True
    assert result.ambiguous is False
    assert result.slots == {"descriptor": "armor", "sector": "north"}


def test_engage_accepts_the_weapon_slot() -> None:
    result = match_transcript("engage armor rockets", rules=TARGETING)
    assert result.token == "engage"
    assert result.slots == {"descriptor": "armor", "weapon": "rockets"}


def test_engage_bare_falls_through_to_the_phrase_table_with_no_slots() -> None:
    """A bare `"engage"`/`"engage target"` carries no what/where/weapon
    slot (`_parse_engage_slots` returns `None`), so it resolves via the
    ordinary phrase table instead, with `slots=None` -- the same shape
    `select_target`'s own bare-form tests do not need, since `select
    target` always requires at least one slot to mean anything, but
    `engage` does not."""
    result = match_transcript("engage", rules=TARGETING)
    assert result.token == "engage"
    assert result.slots is None

    result = match_transcript("engage target", rules=TARGETING)
    assert result.token == "engage"
    assert result.slots is None


def test_engage_attack_synonym_is_deliberately_not_admitted() -> None:
    """`vocabulary.PHRASES["engage"]`'s own comment: the spec's `attack`/
    `attack-run` synonym is not admitted, because it collides with an
    existing pinned adversarial sentence (`"tanks"` vs `"attack"` at
    ratio 0.545, just over `VERB_FLOOR`). A bare `"attack"` must
    therefore not resolve to `engage`."""
    result = match_transcript("attack")
    assert result.token != "engage"


# -- Commands ("scan/target/engage boresight") ----------------------------


def test_scan_boresight_resolves_with_the_slot() -> None:
    result = match_transcript("scan boresight", rules=DIRECTIONS)
    assert result.token == "scan_boresight"
    assert result.slots == {"boresight": True}
    assert result.verb_anchored is True


def test_target_boresight_forms_resolve_as_select_target() -> None:
    for phrase in (
        "target boresight",
        "set target boresight",
        "select target boresight",
    ):
        result = match_transcript(phrase, rules=TARGETING)
        assert result.token == "select_target", phrase
        assert result.slots.get("boresight") is True, phrase


def test_target_boresight_with_a_second_where_is_a_detected_error() -> None:
    result = match_transcript("target boresight two o'clock", rules=DIRECTIONS)
    assert result.token is None
    assert result.verb_anchored is True


def test_engage_boresight_exact_verb_and_word_resolves() -> None:
    result = match_transcript("engage boresight", rules=DIRECTIONS + TARGETING)
    assert result.token == "engage"
    assert result.slots == {"boresight": True}

    result = match_transcript("engage boresight missiles", rules=DIRECTIONS + TARGETING)
    assert result.token == "engage"
    assert result.slots == {"boresight": True, "weapon": "missiles"}


def test_engage_boresight_garbled_verb_never_engages() -> None:
    """A boresight attempt whose verb was mis-heard is a detected
    error -- never the bare-engage fall-through (which would resume
    the already-selected target)."""
    result = match_transcript("engaje boresight", rules=DIRECTIONS)
    assert result.token is None
    assert result.verb_anchored is True


def test_engage_boresight_garbled_boresight_word_never_engages() -> None:
    """The slot word itself must be exact; "bore sight" is heard
    as a boresight attempt and refused, not guessed."""
    result = match_transcript("engage bore sight")
    assert result.token is None
    assert result.verb_anchored is True


def test_ordinary_engage_still_fuzzy_matches_its_verb() -> None:
    """The exactness is scoped to the boresight branch: ordinary
    `engage <what> <where>` keeps its fuzzy verb."""
    result = match_transcript("engage armor north", rules=TARGETING)
    assert result.token == "engage"
    assert result.slots == {"descriptor": "armor", "sector": "north"}


def test_boresight_free_speech_never_resolves_to_a_command() -> None:
    """Ordinary sentences mentioning boresight
    (or the split "bore sight") resolve to no token at all."""
    for phrase in (
        "check your boresight",
        "bore sight",
        "the boresight is fine",
        "scan bore sight",
    ):
        result = match_transcript(phrase)
        assert result.token is None, phrase


def test_disengage_matches_its_phrasings() -> None:
    for phrase in ("disengage", "stop attack", "abort"):
        result = match_transcript(phrase, rules=TARGETING)
        assert result.token == "disengage", phrase
        assert result.slots is None


# --- BL-B64 Stage 2, direction §6: "OBSERV ON only on pilot command" ----


class TestObservOnOff:
    """`observ_on`/`observ_off` -- both spoken
    forms admitted ("OBSERV" is not an
    English word, so a recognizer may decode the sound as the real word
    "observe" instead of the cockpit abbreviation, and nothing here bets
    on one over the other)."""

    def test_both_phrasings_resolve_each_token(self) -> None:
        for phrase in ("observ on", "observe on"):
            result = match_transcript(phrase, rules=_CREW)
            assert result.token == "observ_on", phrase
            assert result.match_ratio == 1.0, phrase
            assert result.verb_anchored is True, phrase
            assert result.ambiguous is False, phrase
            assert result.slots == {"verb": phrase.split()[0]}, phrase
        for phrase in ("observ off", "observe off"):
            result = match_transcript(phrase, rules=_CREW)
            assert result.token == "observ_off", phrase
            assert result.match_ratio == 1.0, phrase
            assert result.verb_anchored is True, phrase
            assert result.ambiguous is False, phrase
            assert result.slots == {"verb": phrase.split()[0]}, phrase

    def test_survives_trailing_punctuation_and_casing(self) -> None:
        """Realistic STT output -- trailing punctuation, a leading filler
        word, and mixed case all survive to the same token (the shapes
        observed in a speech log: `"scan north,"`, `"Describe at
        eleven o'clock."`)."""
        for transcript, token in (
            ("Observe on.", "observ_on"),
            ("observ off,", "observ_off"),
            ("OBSERVE OFF", "observ_off"),
            ("please observe off", "observ_off"),
            ("um observe on", "observ_on"),
        ):
            result = match_transcript(transcript, rules=_CREW)
            assert result.token == token, transcript

    def test_does_not_collide_with_any_existing_phrase(self) -> None:
        """Neither phrasing fuzzy-matches an unrelated token -- there is
        exactly one candidate above `MATCH_FLOOR` for each, and it is the
        intended one. Guards against "observ"/"observe" stealing a match
        that belongs to `watch`/`report`/`select_target`/etc."""
        for phrase, expected in (
            ("observ on", "observ_on"),
            ("observe on", "observ_on"),
            ("observ off", "observ_off"),
            ("observe off", "observ_off"),
        ):
            result = match_transcript(phrase, rules=_CREW)
            assert result.ambiguous is False, phrase
            assert result.token == expected, phrase


# --- weapons_armed / weapons_safe: BL-B66, plans/9k113-effectors/plan.md §4 -


class TestWeaponsArmedSafe:
    """`weapons_armed`/`weapons_safe` -- the user's own exact words
    (Decision 3), plain slot-free phrases, no F10 equivalent (same
    posture `observ_on`/`observ_off` have)."""

    def test_both_phrasings_resolve(self) -> None:
        result = match_transcript("weapons armed", rules=_CREW)
        assert result.token == "weapons_armed"
        assert result.match_ratio == 1.0
        assert result.verb_anchored is True
        assert result.ambiguous is False
        assert result.slots is None

        result = match_transcript("weapons safe", rules=_CREW)
        assert result.token == "weapons_safe"
        assert result.match_ratio == 1.0
        assert result.verb_anchored is True
        assert result.ambiguous is False
        assert result.slots is None

    def test_weapons_is_a_measured_false_anchor_against_tanks(self) -> None:
        """`vocabulary.py`'s own comment on this pair: unlike `engage`'s
        "attack" rejection, "weapons" is admitted despite colliding with
        the reviewer's adversarial sentence at exactly `VERB_FLOOR`
        (`ratio("tanks", "weapons") == 0.5`). The phrase-sequence score --
        the real defence -- still rejects the sentence end to end, which
        is the only guarantee this module's design ever makes about a
        false anchor."""
        from command_matcher import VERB_FLOOR, _verb_anchor_ratio

        assert _verb_anchor_ratio(
            "tanks", command_matcher.rule_anchor_words(_CREW)
        ) == pytest.approx(VERB_FLOOR)

        result = match_transcript("the tanks are on the ridge", rules=_CREW)
        assert result.verb_anchored is True
        assert result.token is None  # the phrase-sequence score still rejects it

    def test_does_not_collide_with_any_existing_phrase(self) -> None:
        for phrase, expected in (
            ("weapons armed", "weapons_armed"),
            ("weapons safe", "weapons_safe"),
        ):
            result = match_transcript(phrase, rules=_CREW)
            assert result.ambiguous is False, phrase
            assert result.token == expected, phrase


# --- mark_here / mark_target: plans/bl8-mission-memory/plan.md Decision 6 -


class TestMarkHereMarkTarget:
    """`mark_here`/`mark_target`'s own literal phrasings moved onto Lua
    rules (`config/rules/marks.lua`, `plans/set-mark/plan.md`) -- the
    rule-matched resolution is tested in `test_command_matcher_rules.py`
    (like `turn_heading_relative`), not here. What stays here is the
    no-rules baseline: with no rules pushed, "mark"/"remember" do not
    anchor at all (the "no rules, no change" invariant, from this
    side)."""

    def test_mark_phrases_do_not_resolve_with_no_rules_pushed(self) -> None:
        for phrase in (
            "mark here",
            "mark this position",
            "remember this location",
            "mark target",
            "remember target",
        ):
            result = match_transcript(phrase)
            assert result.token is None, phrase
            assert result.verb_anchored is False, phrase

    def test_ordinary_sentences_do_not_false_fire(self) -> None:
        """Adversarial sentences containing "mark"/"remember" as ordinary
        English, not the command -- must not resolve to either token."""
        for sentence in (
            "I will remember that for next time",
            "we marked the spot earlier",
            "remember me to the crew",
            "mark my words",
        ):
            result = match_transcript(sentence)
            assert result.token is None, sentence


# --- describe: report's synonym (sortie 2026-10-05 debrief,
# plans/sortie-2026-10-05-refinements/plan.md Item 2) ---


class TestDescribeSynonym:
    """ "describe"/"describe contacts" resolve to `report_all`, the same
    token "report"/"report contacts"/"what do you see" already resolve
    to. Unlike bare "quiet" (rejected for `silence`, see `TestSilence`'s
    own docstring), "describe" was measured and found clear: it does not
    sit close to any existing verb-anchor word, and ordinary sentences
    that merely contain "describe"/"describing"/"scribe" do not resolve
    to a command."""

    def test_both_phrasings_resolve_to_report_all(self) -> None:
        for phrase in ("describe", "describe contacts"):
            result = match_transcript(phrase, rules=DIRECTIONS)
            assert result.token == "report_all", phrase
            assert result.match_ratio == 1.0, phrase
            assert result.ambiguous is False, phrase

    def test_is_separable_from_everything_else(self) -> None:
        for phrase in ("describe", "describe contacts"):
            assert match_transcript(phrase).ambiguous is False, phrase

    def test_adversarial_sentences_do_not_falsely_fire(self) -> None:
        """Sentences that merely contain "describe"/a near-miss of it must
        not execute `report_all` -- `token=None` (or a genuine anchor
        rejection) is the correct outcome."""
        for phrase in (
            "describe the mission to me",
            "can you describe that",
            "i described it already",
            "describing the situation",
            "the scribe wrote it down",
        ):
            assert match_transcript(phrase, rules=DIRECTIONS).token != "report_all", (
                phrase
            )


# --- the slotted crew query (plans/crew-query-path/plan.md Decision A,
# Stage 1) -- `report|describe [what] [where] [how far]` ---


class TestSlottedReport:
    """`report|describe [<what>] [<where>] [<how far>]`, every slot
    optional, resolving to the single `report` token with its slots parsed.

    Every case here was measured against `match_transcript` **before** the
    feature was written (`plans/crew-query-path/plan.md`, "What I measured
    before designing"), so each one is a regression against a real
    observed outcome rather than a guess about one."""

    def test_report_left_is_not_report_east(self) -> None:
        """`BL-B28`, and the measurement that reframed it. `"report left"`
        resolved to `token='report_bearing_e'` at ratio **0.75** with
        `ambiguous=True` -- *report east*, a silent wrong-direction match,
        not the "missing right-hand form" the backlog item described.
        `"left"` landed on `"east"` purely because `"report left"` and
        `"report east"` differ in one of two words."""
        result = match_transcript("report left", rules=DIRECTIONS)
        assert result.token == "report"
        assert result.slots == {"relative": "left"}
        assert result.ambiguous is False
        # The specific wrong answer this closes. Asserted by name because
        # "not a cardinal" is the claim, and a future reordering that
        # reopened it would otherwise just look like a different token.
        assert result.token != "report_bearing_e"

    def test_report_right_resolves_symmetrically(self) -> None:
        """The other half of `BL-B28`: `"report right"` measured
        `token=None`, ratio 0.0 -- a say-again where `"report left"` got a
        confident wrong direction. Both now resolve, and to the same
        frame."""
        result = match_transcript("report right", rules=DIRECTIONS)
        assert result.token == "report"
        assert result.slots == {"relative": "right"}

    def test_no_relative_form_can_resolve_to_a_cardinal(self) -> None:
        """Stage 1's stated acceptance criterion, over all four relative
        words and both verbs: none of them may land on a `report_bearing_*`
        token."""
        for verb in ("report", "describe"):
            for word in ("left", "right", "ahead", "full"):
                result = match_transcript(f"{verb} {word}", rules=DIRECTIONS)
                assert result.token == "report", (verb, word)
                assert result.slots == {"relative": word}, (verb, word)

    def test_describe_is_a_substitutable_verb_not_just_an_anchor(self) -> None:
        """What `0caa39e` left undone. `"describe"` shipped 2026-10-05 as a
        bare `report_all` phrasing, which made it *anchorable* but not
        *substitutable*: `"describe two o'clock near"` came back
        `token=None` while `"report two o'clock near"` worked. Every
        slotted form must now resolve identically under either verb."""
        for form in (
            "left",
            "two o'clock",
            "north",
            "armor north",
            "group near",
            "two o'clock near",
        ):
            report = match_transcript(f"report {form}", rules=DIRECTIONS)
            describe = match_transcript(f"describe {form}", rules=DIRECTIONS)
            assert report.token == "report", form
            assert describe.token == report.token, form
            assert describe.slots == report.slots, form

    def test_each_slot_parses_on_its_own(self) -> None:
        cases: list[tuple[str, dict[str, int | str]]] = [
            ("report armor", {"descriptor": "armor"}),
            ("report two o'clock", {"clock": 2}),
            ("report north", {"sector": "north"}),
            ("report left", {"relative": "left"}),
            ("report near", {"band": "near"}),
        ]
        for text, expected in cases:
            result = match_transcript(text, rules=DIRECTIONS)
            assert result.token == "report", text
            assert result.slots == expected, text

    def test_all_three_slot_kinds_together(self) -> None:
        result = match_transcript("report armor two o'clock near", rules=DIRECTIONS)
        assert result.token == "report"
        assert result.slots == {"descriptor": "armor", "clock": 2, "band": "near"}

    def test_the_band_was_already_being_heard_and_discarded(self) -> None:
        """Measured finding 3: `"report 2 o'clock close"` resolved to
        `report_clock_2` at 0.75 -- the extra word cost score but cleared
        `MATCH_FLOOR`, so the *where* worked and the *how far* was dropped
        without trace. The band slot is therefore not new recognition
        surface, it is stopping a silent drop. `"close"` is a `near`
        synonym and a digit `"2"` reaches the clock parser as `"two"`."""
        result = match_transcript("report 2 o'clock close", rules=DIRECTIONS)
        assert result.token == "report"
        assert result.slots == {"clock": 2, "band": "near"}

    def test_two_where_slots_are_a_detected_error_not_a_guess(self) -> None:
        """`clock`/`sector`/`relative` all answer *where*; a transcript
        carrying two is a recognition failure, not a conjunction. The
        outcome is deliberately the shape `parse_bearing`'s illegal-bearing
        branch already uses -- `token=None, verb_anchored=True` -- which
        earns a "say again" rather than a silent pick of one frame."""
        for text in (
            "report left north",
            "report two o'clock north",
            "describe two o'clock left",
        ):
            result = match_transcript(text, rules=DIRECTIONS)
            assert result.token is None, text
            assert result.verb_anchored is True, text
            assert result.ambiguous is False, text

    def test_a_band_alongside_two_where_slots_still_rejects(self) -> None:
        """The exclusion is over the three *where* slots only -- a band
        present as well must not rescue the transcript."""
        result = match_transcript("report left north near", rules=DIRECTIONS)
        assert result.token is None
        assert result.verb_anchored is True

    def test_zero_slot_report_still_falls_through_to_report_all(self) -> None:
        """The one report form that must *not* reach the slotted token:
        the legacy flat command, under all five of its phrasings."""
        for text in (
            "report",
            "report contacts",
            "what do you see",
            "describe",
            "describe contacts",
        ):
            result = match_transcript(text, rules=DIRECTIONS)
            assert result.token == "report_all", text
            assert result.slots is None, text

    def test_legacy_report_forms_now_resolve_to_the_slotted_token(self) -> None:
        """`"report east"`/`"report three o'clock"` resolve to the slotted
        `report` token, not their legacy tokens (see
        `test_exact_phrase_hits_every_token_family`'s docstring). The
        legacy tokens stay reachable from the F10 path and body-layer's
        dispatch; voice routes them through the slot."""
        east = match_transcript("report east", rules=DIRECTIONS)
        assert east.token == "report"
        assert east.slots == {"sector": "east"}
        clock = match_transcript("report three o'clock", rules=DIRECTIONS)
        assert clock.token == "report"
        assert clock.slots == {"clock": 3}

    def test_numeric_bearings_still_take_the_bearing_branch(self) -> None:
        """The bearing branch runs ahead of both slot branches, so
        `report_bearing_deg` is untouched -- and `"bearing"` is not a slot
        word, so the report branch would not have claimed it anyway."""
        result = match_transcript(bearing_phrase("report", 320), rules=DIRECTIONS)
        assert result.token == "report_bearing_deg"
        assert result.slots == {"bearing_degrees": 320}

    def test_follow_branch_is_tried_before_the_report_branch(self) -> None:
        """Branch order is load-bearing and is pinned here rather than
        left to the comment that explains it. `"follow"`/`"report"` are far
        apart under `SequenceMatcher`, so the two do not contend today --
        but the follow branch's own comment records this collision class
        (a clock-only `"follow two o'clock"` scoring against `"report two
        o'clock"`), and the shared `clock` slot means a reordering would
        send one verb's utterance to the other's handler."""
        assert (
            match_transcript("follow two o'clock", rules=DIRECTIONS + TARGETING).token
            == "follow"
        )
        assert (
            match_transcript("report two o'clock", rules=DIRECTIONS + TARGETING).token
            == "report"
        )

    def test_adversarial_sentences_do_not_falsely_fire_a_report(self) -> None:
        """The report branch runs on every transcript whose first word
        fuzzy-matches `report`/`describe`, which includes ordinary English
        ("report says otherwise", and "scribe" sits a 0.857 ratio from
        "describe"). None of them carries a slot word, so none may
        resolve."""
        for text in (
            "report says otherwise",
            "report quietly",
            "describe the mission to me",
            "the scribe wrote it down",
            "describing the situation",
        ):
            result = match_transcript(text, rules=DIRECTIONS)
            assert result.token is None, text

    def test_a_landmark_where_degrades_rather_than_saying_again(self) -> None:
        """Stage 5's deferred landmark slot: a spoken `"report south of
        <place>"` must not become a say-again while it is unbuilt.
        Measured outcome is slightly better than the plan predicted -- it
        does not degrade to a *bare* report but to the `south` sector,
        because "south" is a cardinal word the new parser legitimately
        hears. Honest either way: the pilot gets a directional report
        rather than a refusal."""
        result = match_transcript("report south of gemerek", rules=DIRECTIONS)
        assert result.token == "report"
        assert result.slots == {"sector": "south"}


# -- [[BL-B81]] (radio check / greeting) ---------------------------------


def test_radio_check_matches_the_exact_phrase() -> None:
    result = match_transcript("radio check", rules=_CREW)
    assert result == MatchResult(
        match_step="exact", token="radio_check", match_ratio=1.0, verb_anchored=True
    )


def test_each_greeting_resolves_with_its_time_of_day_slot() -> None:
    cases = {
        "good morning petrovich": "morning",
        "good day petrovich": "day",
        "good evening petrovich": "evening",
        "good night petrovich": "night",
    }
    for text, expected_time_of_day in cases.items():
        result = match_transcript(text, rules=_CREW)
        assert result == MatchResult(
            match_step="exact",
            token="greeting",
            match_ratio=1.0,
            verb_anchored=True,
            slots={"time_of_day": expected_time_of_day},
        ), text


def test_good_is_derived_into_the_verb_anchor_words() -> None:
    """Same structural check as `test_follow_is_derived_into_the_verb_
    anchor_words` -- `"good"` becomes anchorable because it is `greeting`'s
    phrasings' first word, not by a hand-maintained list."""
    assert "good" in command_matcher.rule_anchor_words(_CREW)


def test_greeting_with_no_recognisable_time_of_day_says_again() -> None:
    """An incomplete greeting must never supply an unheard time of day."""
    result = match_transcript("good", rules=_CREW)
    assert result.verb_anchored is True
    assert result.token is None


def test_greeting_without_the_word_petrovich_still_resolves() -> None:
    """The address at the end of the greeting is optional."""
    result = match_transcript("good evening", rules=_CREW)
    assert result.token == "greeting"
    assert result.slots == {"time_of_day": "evening"}


def test_radio_check_does_not_falsely_fire_on_report_or_check_style_speech() -> None:
    """`"radio"`'s own anchor word is derived solely from `radio_check`'s
    one phrasing, so it has no fuzzy-match relationship to `report`'s verb
    (`report`/`describe`) or to any other existing anchor word -- a
    transcript that merely contains "report" or "check" without the exact
    "radio check" sequence must not resolve to `radio_check`, and a
    transcript anchored on `report` must not resolve to it either."""
    for text in (
        "report check",
        "check report",
        "radio",
        "check",
        "report radio",
        "report the radio is working",
    ):
        result = match_transcript(text, rules=_CREW)
        assert result.token != "radio_check", text


def test_radio_check_survives_a_trailing_filler_word() -> None:
    """`strip_filler` drops "please" before this ever reaches the phrase
    table, the same mechanism `test_filler_words_do_not_cost_a_match`
    exercises for other short phrases."""
    result = match_transcript("radio check please", rules=_CREW)
    assert result.token == "radio_check"


def test_good_night_does_not_collide_with_stop_or_cancel_style_speech() -> None:
    """`"good night"`/`"good evening"` must not be confused with any
    existing short command -- in particular `stop_talking`'s bare
    `"stop"` and `cancel_task`'s bare `"cancel"`, the two shortest
    existing phrasings and therefore the likeliest accidental collision
    for another short phrase."""
    for text in ("good night petrovich", "good evening petrovich"):
        result = match_transcript(text, rules=_CREW)
        assert result.token == "greeting", text


def test_good_job_degrades_rather_than_falsely_resolving_a_greeting() -> None:
    """Unrelated speech must never supply a greeting slot."""
    result = match_transcript("good job petrovich", rules=_CREW)
    assert result.verb_anchored is True
    assert result.token is None


# --- `point` ("look"/"sight"/"what is at") -- BL-B89 Stage 2 --------------


class TestPointSlots:
    """`plans/9k113-scan-procedure/plan-stage2.md`'s "Vocabulary design"
    and Tests section."""

    def test_look_clock_resolves_with_expected_slots(self) -> None:
        result = match_transcript("look two o'clock")
        assert result.token == "point"
        assert result.slots == {"clock": 2}
        assert result.verb_anchored is True
        assert result.ambiguous is False

    def test_sight_clock_and_distance_resolves_with_expected_slots(self) -> None:
        result = match_transcript("sight two o'clock three kilometres")
        assert result.token == "point"
        assert result.slots == {"clock": 2, "distance_km": 3}

    def test_what_is_at_clock_resolves_to_point(self) -> None:
        result = match_transcript("what is at two o'clock")
        assert result.token == "point"
        assert result.slots == {"clock": 2}

    def test_what_do_you_see_still_resolves_to_report_all(self) -> None:
        """`"what"`'s own point-slot branch must fall through unchanged
        when no `where` slot fires -- `report_all`'s existing phrasing
        must still win, not be shadowed by the new branch."""
        result = match_transcript("what do you see", rules=DIRECTIONS)
        assert result.token == "report_all"
        assert result.slots is None

    def test_look_left_right_ahead_resolve_to_point_relative(self) -> None:
        """`"look"` is not an alias of `scan` -- these three carry the
        `relative` slot instead of resolving to `scan_left`/`scan_right`/
        `scan_ahead`."""
        for text, relative in (
            ("look left", "left"),
            ("look right", "right"),
            ("look ahead", "ahead"),
        ):
            result = match_transcript(text)
            assert result.token == "point", text
            assert result.slots == {"relative": relative}, text

    def test_scan_left_is_unaffected(self) -> None:
        """`scan <direction>` keeps its own dispatch unchanged -- `look`'s
        new vocabulary surface must not collide with it."""
        result = match_transcript("scan left", rules=_SCANS)
        assert result.token == "scan_left"
        assert not result.slots

    def test_two_where_slots_is_a_detected_error(self) -> None:
        """`"look left two o'clock"` names the direction twice in
        incompatible frames -- the same detected-error shape `_where_
        slot_count` already gives `follow`/`report`/`select_target`/
        `engage`, never a guess."""
        result = match_transcript("look left two o'clock")
        assert result.token is None
        assert result.verb_anchored is True
        assert result.ambiguous is False

    def test_sight_compass_resolves_with_sector_slot(self) -> None:
        result = match_transcript("sight north")
        assert result.token == "point"
        assert result.slots == {"sector": "north"}

    def test_a_bare_direction_followed_by_a_number_never_becomes_point(self) -> None:
        """`[[BL-B129]]` D5 -- evidence: `research/2026-11-18-whisper-
        model-sweep-flight-corpus.md`. Whisper dropping "turn" from
        "turn right forty five" leaves "right forty five"/"right 45",
        which must not resolve to `point` on the `relative` slot alone,
        silently ignoring the trailing number as leftover. The correct
        outcome is a miss ("say again"), not a silently invented
        `turn_heading_relative` -- that rule needs the literal "turn",
        which whisper already dropped, so nothing here may add it back."""
        for text in ("right 45", "right forty five", "left 30", "look right 45"):
            result = match_transcript(text)
            assert result.token is None, text
            assert result.verb_anchored is True, text

    def test_a_bare_number_does_not_block_a_legitimate_distance_phrase(self) -> None:
        """The counterfactual for the guard above: a number immediately
        followed by its own unit marker ("kilometres"/"o'clock") is
        exactly what a real `point` phrase looks like and must still
        resolve -- `test_sight_clock_and_distance_resolves_with_expected_
        slots` above already pins the clock+distance combination; this
        pins the bare `relative` + distance form specifically, which the
        D5 guard's own accounting (a number followed by a unit is
        "accounted for") must not catch."""
        result = match_transcript("look right 5 kilometres")
        assert result.token == "point"
        assert result.slots == {"relative": "right", "distance_km": 5}


# --- `[[BL-B102]]` -- "that"/"it" referent resolution
# (plans/that-it-referent/plan.md) ---


class TestReferentSlots:
    """The `referent` slot on `follow`/`select_target`/`engage`, and the
    three new tokens (`where_is_it`/`mark_target` via their explicit-
    "target" split, `follow` via the new `watch` verb branch)."""

    def test_follow_it_and_follow_that_resolve_with_a_bare_referent(self) -> None:
        for word in ("it", "that"):
            result = match_transcript(f"follow {word}", rules=TARGETING)
            assert result.token == "follow", word
            assert result.verb_anchored is True, word
            assert result.ambiguous is False, word
            assert result.slots == {"referent": True}, word

    def test_follow_that_group_carries_both_the_descriptor_and_the_referent(
        self,
    ) -> None:
        result = match_transcript("follow that group", rules=TARGETING)
        assert result.token == "follow"
        assert result.slots == {"descriptor": "group", "referent": True}

    def test_target_it_and_target_that_resolve_to_select_target(self) -> None:
        """The user's own verb in their worked examples -- `"target"` is a
        legal first word of `select_target` (`_SELECT_TARGET_VERBS`), not
        only its noun."""
        for word in ("it", "that"):
            result = match_transcript(f"target {word}", rules=TARGETING)
            assert result.token == "select_target", word
            assert result.slots == {"referent": True}, word

    def test_target_with_a_qualifier_and_a_referent(self) -> None:
        result = match_transcript("target that 11 o'clock armor", rules=TARGETING)
        assert result.token == "select_target"
        assert result.slots == {
            "descriptor": "armor",
            "clock": 11,
            "referent": True,
        }

    def test_select_target_still_requires_the_literal_word_target(self) -> None:
        """Adding `"target"` as a verb must not loosen the existing
        literal-word gate -- a bare `"select"`/`"set"` with a referent
        but no actual "target" word still fails this branch."""
        result = match_transcript("select it")
        assert result.token != "select_target"

    def test_engage_it_and_engage_that_resolve_with_a_bare_referent(self) -> None:
        for word in ("it", "that"):
            result = match_transcript(f"engage {word}", rules=TARGETING)
            assert result.token == "engage", word
            assert result.slots == {"referent": True}, word

    def test_bare_engage_with_no_referent_is_unaffected(self) -> None:
        """A bare "engage"/"engage target" (resume the already-selected
        run) must still fall through to the phrase table with no slots
        at all -- the referent slot is additive, not a new requirement."""
        result = match_transcript("engage", rules=TARGETING)
        assert result.token == "engage"
        assert result.slots is None

    def test_where_is_it_and_where_is_that_resolve_with_a_bare_referent(self) -> None:
        for phrase in ("where is it", "where is that", "where is it now"):
            result = match_transcript(phrase)
            assert result.token == "where_is_it", phrase
            assert result.slots == {"referent": True}, phrase

    def test_where_is_that_aaa_carries_the_descriptor_too(self) -> None:
        result = match_transcript("where is that AAA")
        assert result.token == "where_is_it"
        assert result.slots == {"referent": True, "descriptor": "aaa"}

    def test_where_is_target_stays_hard_bound_with_no_slots(self) -> None:
        """Decision 1: "where is target" stays bound to the attack
        target -- the literal word "target" keeps it out of the referent
        branch entirely, falling through to the existing phrase."""
        result = match_transcript("where is target")
        assert result.token == "where_is_it"
        assert result.slots is None

    def test_mark_it_and_mark_that_resolve_to_mark_target(self) -> None:
        """ "mark_target" is Lua-rule-only since `plans/set-mark/plan.md`
        Stage 5 (`config/rules/marks.lua`), so "mark" only anchors with
        the real rule's own words in the widened anchor set -- the
        `_MARK_TARGET_RULE` fixture stands in for it, matching `test_
        command_matcher_rules.py`'s own `_TURN_RULE` precedent. The
        referent branch (`_parse_mark_slots`) still resolves this
        independently of whether the rule's own literal pattern matches
        "it"/"that" (it does not)."""
        for word in ("it", "that", "them"):
            result = match_transcript(f"mark {word}", rules=(_MARK_TARGET_RULE,))
            assert result.token == "mark_target", word
            assert result.slots == {"referent": True}, word

    def test_mark_them_is_the_referent_not_ownship_position(self) -> None:
        """`[[BL-B171]]`: with "them" unknown, "mark them" matched the
        `mark_here` rule ("mark here", ownship's position) at 0.75."""
        mark_here = CompiledRule(
            id="mark_here",
            patterns=(CompiledPattern("mark here", parse_pattern("mark here")),),
        )
        result = match_transcript("mark them", rules=(_MARK_TARGET_RULE, mark_here))
        assert result.token == "mark_target"
        assert result.slots == {"referent": True}

    def test_mark_target_stays_hard_bound_with_no_slots(self) -> None:
        for phrase in ("mark target", "remember target"):
            result = match_transcript(phrase, rules=(_MARK_TARGET_RULE,))
            assert result.token == "mark_target", phrase
            # Resolves via the rule's own literal pattern now (no slots
            # of its own), not the referent branch -- same observable
            # outcome (`slots is None`) either way.
            assert result.slots is None, phrase

    def test_watch_it_and_watch_that_dispatch_the_follow_token(self) -> None:
        """`_parse_watch_slots` reuses `follow`'s own token/handler --
        "watch" is deliberately not folded into `_FOLLOW_VERB`'s own
        branch (see that branch's module comment)."""
        for word in ("it", "that", "them"):
            result = match_transcript(f"watch {word}", rules=TARGETING)
            assert result.token == "follow", word
            assert result.slots == {"referent": True}, word

    def test_watch_nearest_is_unaffected_by_the_new_watch_branch(self) -> None:
        for phrase, expected_token in (
            ("watch nearest", "watch_nearest"),
            ("watch nearest air defence", "watch_nearest_air_defence"),
        ):
            result = match_transcript(phrase, rules=TARGETING)
            assert result.token == expected_token, phrase
            assert result.slots is None, phrase

    def test_ordinary_sentences_containing_it_or_that_do_not_false_fire(self) -> None:
        """A referent word alone is not enough -- the verb must still
        anchor against one of the referent-bearing tokens' own verbs."""
        for sentence in (
            "that was a close call",
            "it is getting dark",
            "I saw that on the ridge",
        ):
            result = match_transcript(sentence)
            assert result.token is None, sentence

    def test_referent_branches_are_tried_before_the_phrase_table(self) -> None:
        """Branch order, pinned against the source rather than left to
        the comment that explains it -- the same convention `test_
        follow_branch_is_tried_before_the_report_branch` uses."""
        source = (Path(command_matcher.__file__)).read_text(encoding="utf-8")
        phrase_table_index = source.index("heard_words = tuple(words)")
        for marker in (
            "_parse_where_is_it_slots(text)",
            "_parse_mark_slots(text)",
        ):
            assert source.index(marker) < phrase_table_index


def test_free_speech_guard_sentences_never_resolve_to_a_command() -> None:
    """`vocabulary.FREE_SPEECH_GUARD` (`[[BL-17]]` D9) -- the same tuple
    the rule-push collision check reads, so this is the "both the tests
    and the check read one shared list" half of that design."""
    from vocabulary import FREE_SPEECH_GUARD

    for sentence in FREE_SPEECH_GUARD:
        result = match_transcript(sentence)
        assert result.token is None, sentence


class TestHvrtBareWordShortcut:
    """`_HVRT_BARE_WORD_TOKENS` -- checked as an exact, whole-transcript
    match before any fuzzy branch, legacy phrase table or rule matching
    (that constant's own comment on the measured `"right"`/`"sight"`
    collision this sidesteps). Independent of `hvrt_translate_*`/
    `hvrt_hold`/`hvrt_step_*` being rule ids rather than `PHRASES`
    entries: no `rules=` argument is needed at all."""

    def test_bare_direction_words_each_resolve_to_their_own_token(self) -> None:
        assert match_transcript("left").token == "hvrt_translate_left"
        assert match_transcript("right").token == "hvrt_translate_right"
        assert match_transcript("forward").token == "hvrt_translate_forward"
        assert match_transcript("back").token == "hvrt_translate_back"

    def test_hold(self) -> None:
        assert match_transcript("hold").token == "hvrt_hold"

    def test_up_and_down(self) -> None:
        assert match_transcript("up").token == "hvrt_step_up"
        assert match_transcript("down").token == "hvrt_step_down"

    def test_a_multi_word_transcript_never_takes_this_shortcut(self) -> None:
        """`len(words) == 1` guards the shortcut -- "the tanks are on the
        right" never reaches it, and nothing else in this vocabulary
        resolves it to a command either."""
        result = match_transcript("the tanks are on the right")
        assert result.token is None

    def test_alright_and_all_right_resolve_to_hvrt_translate_right(self) -> None:
        """`[[BL-B129]]` D4, user direction 2026-11-18: *"'alright' is not
        a word we use -> map to 'right'"* -- bench evidence: `right_3`'s
        "alright" fuzzy-anchored onto `point` (`SequenceMatcher("right",
        "sight") == 0.8`) instead of resolving here, the corpus's one
        wrong command. `_BARE_WORD_ALIASES` fixes the bare-word case
        exactly."""
        assert match_transcript("alright").token == "hvrt_translate_right"
        assert match_transcript("all right").token == "hvrt_translate_right"
        assert match_transcript("Alright!").token == "hvrt_translate_right"

    def test_alright_inside_a_free_speech_sentence_still_falls_through(self) -> None:
        """`_BARE_WORD_ALIASES` is keyed on the *whole* transcript's own
        word tuple, not a per-word fold -- a global fold in
        `vocabulary.normalize_for_match` was tried and reverted (see that
        function's own docstring): it exposed this shortcut's own
        "right"~"sight" collision to every sentence *starting* with
        "alright", measured directly ("alright then let's go" resolved
        to `point` before this was narrowed). These must still fall
        through to no command, exactly as before D4."""
        for sentence in (
            "it's all right with me",
            "that was alright I guess",
            "alright then lets go",
        ):
            result = match_transcript(sentence)
            assert result.token is None, sentence

    def test_hold_altitude_and_bare_hold_resolve_to_different_tokens(self) -> None:
        """ "hold altitude" (two words, now `hold_altitude`'s own rule
        pattern) and "hold" (one word, the bare-word shortcut's
        `hvrt_hold`) must not collapse onto the same token."""
        rules = (_rule("hold_altitude", "hold altitude"),)
        assert match_transcript("hold altitude", rules=rules).token == "hold_altitude"
        assert match_transcript("hold", rules=rules).token == "hvrt_hold"


def test_boresight_errors_are_terminal() -> None:
    for phrase in (
        "scan boresite",
        "scan boresight north",
        "engage boresight cancel",
        "engage boresight two o'clock",
        "engage boresight tanks",
        "engage not boresight",
        "engage bore right",
        "engage bore",
        "engaje bore",
        "engaje boresight",
        "engage boresite",
        "target boresight three kilometers",
        "target tanks boresight",
    ):
        result = match_transcript(phrase)
        assert result.token is None and result.verb_anchored, phrase
        assert not result.pick_candidates and not result.partial, phrase


_CREW_PATTERNS = {
    "radio_check": ("radio check",),
    "greeting": ("good <time_of_day:morning|day|evening|night> [petrovich]",),
    "stop_talking": ("stop",),
    "silence": ("silence", "be quiet", "shut up"),
    "observ_on": ("<verb:observ|observe> on",),
    "observ_off": ("<verb:observ|observe> off",),
    "weapons_armed": ("weapons armed",),
    "weapons_safe": ("weapons safe",),
}
_CREW = tuple(
    CompiledRule(
        id=name, patterns=tuple(CompiledPattern(p, parse_pattern(p)) for p in patterns)
    )
    for name, patterns in _CREW_PATTERNS.items()
)


def test_crew_commands_require_installed_rules() -> None:
    from rule_patterns import compile_rules
    from server import _legacy_probe
    from vocabulary import FREE_SPEECH_GUARD

    accepted, rejected = compile_rules(
        [
            *_CREW_PATTERNS.items(),
            ("speed_step", ("<verb:slow|speed> <direction:down|up>",)),
        ],
        _legacy_probe,
        FREE_SPEECH_GUARD,
    )
    assert not rejected
    for name, patterns in _CREW_PATTERNS.items():
        others = tuple(r for r in accepted if r.id != name)
        if name in {"observ_on", "observ_off"}:
            state = name.removeprefix("observ_")
            patterns = (f"observ {state}", f"observe {state}")
        if name == "greeting":
            patterns = tuple(
                "good " + word for word in ("morning", "day", "evening", "night")
            )
        for phrase in patterns:
            for text in (phrase, phrase + ", Petrovich"):
                for rules in ((), others):
                    result = match_transcript(text, rules=rules)
                    assert result.token is None and not result.pick_candidates, text
                assert match_transcript(text, rules=tuple(accepted)).token == name, text


def test_greeting_recovery_and_rule_prompt() -> None:
    from template_pick import build_candidates
    from whisper_prompt import first_pass_prompt

    found = build_candidates("gud morning", _CREW)[0]
    assert found.token == "greeting"
    assert found.slots == {"time_of_day": "morning"}
    missing = build_candidates("good", _CREW)[0]
    assert missing.token == "greeting" and missing.partial and not missing.slots
    prompt = first_pass_prompt(_CREW, frozenset()).lower()
    for word in (
        "morning",
        "day",
        "evening",
        "night",
        "observ",
        "weapons",
        "silence",
        "stop",
        "radio",
    ):
        assert word in prompt.split()


def test_crew_fragments_do_not_offer_complete_commands() -> None:
    for word in [
        "quiet",
        "be",
        "armed",
        "safe",
        "on",
        "off",
        "radio",
        "check",
        "morning",
    ]:
        result = match_transcript(word, rules=_CREW)
        assert result.token is None and not result.pick_candidates, word


def test_direction_rules_are_required_even_with_other_rules_active() -> None:
    from direction_rules import DIRECTION_PATTERNS

    from rule_patterns import compile_rules
    from server import _legacy_probe
    from vocabulary import FREE_SPEECH_GUARD

    accepted, rejected = compile_rules(
        list(DIRECTION_PATTERNS.items()), _legacy_probe, FREE_SPEECH_GUARD
    )
    assert not rejected
    for name, patterns in DIRECTION_PATTERNS.items():
        others = tuple(r for r in accepted if r.id != name)
        for pattern in patterns:
            text = pattern.replace("<bearing_degrees:bearing>", "005").replace(
                "<filters:report_filters>", "armor north"
            )
            assert match_transcript(text, tuple(accepted)).token == name
            for active in ((), others):
                result = match_transcript(text, active)
                assert (
                    result.token is None
                    and not result.pick_candidates
                    and not result.partial
                ), text


def test_direction_errors_are_terminal_even_with_flight_rules() -> None:
    rules = (
        *DIRECTIONS,
        _rule("altitude_step", "<direction:climb|descend> <amount_m:quantity>"),
    )
    for text in (
        "scan bearing",
        "scan bearing 123",
        "report bearing 360",
        "report bearing 270 north",
        "scan two o’clock north",
        "report left north",
        "scan clock",
        "scan o'clock",
        "scan six o'clock",
        "scan west north",
        "scan left right",
        "scan one o’clock two o’clock",
        "report five o'clock",
        "scan five",
        "scan 123",
        "report 123",
    ):
        result = match_transcript(text, rules)
        assert (
            result.token is None and not result.pick_candidates and not result.partial
        ), text
    assert match_transcript("scan north west", rules).token == "scan_bearing_nw"
    assert match_transcript("scan two", rules).token == "scan_clock_2"
    assert match_transcript("scan twelve a clock", rules).token == "scan_clock_12"


def test_direction_candidates_keep_flat_values_and_spoken_filters() -> None:
    from template_pick import build_candidates

    found = build_candidates("repor armor north", DIRECTIONS)[0]
    assert found.token == "report" and found.line == "report armor north"
    assert found.slots == {"descriptor": "armor", "sector": "north"}
    bearing = build_candidates("scan bearing three two zero", DIRECTIONS)[0]
    assert bearing.token == "scan_bearing_deg" and bearing.slots == {
        "bearing_degrees": 320
    }


def test_bearing_parser_keeps_digit_homophones_and_units() -> None:
    for phrase, degrees in (
        ("scan bearing to seven zero", 270),
        ("report bearing 045 degrees", 45),
    ):
        assert match_transcript(phrase, DIRECTIONS).slots == {
            "bearing_degrees": degrees
        }


def test_migrated_targeting_commands_require_installed_rules() -> None:
    for phrase, token, slots in (
        ("watch nearest", "watch_nearest", None),
        ("follow nearest air defense", "watch_nearest_air_defence", None),
        ("watch them", "follow", {"referent": True}),
        ("target boresight", "select_target", {"boresight": True}),
        ("group two", "choose_group", {"option": 2}),
        ("set identification", "set_identification", None),
        ("drop target", "drop_target", None),
        ("step right", "step", {"direction": "right"}),
        (
            "engage boresight with rockets",
            "engage",
            {"boresight": True, "weapon": "rockets"},
        ),
        ("abort", "disengage", None),
    ):
        result = match_transcript(phrase, rules=TARGETING)
        assert (result.token, result.slots) == (token, slots), phrase
        remaining = tuple(rule for rule in TARGETING if rule.id != token)
        result = match_transcript(phrase, rules=DIRECTIONS + remaining)
        assert (
            result.token is None and not result.pick_candidates and not result.partial
        ), phrase


def test_targeting_fragments_do_not_invent_a_command() -> None:
    from template_pick import build_candidates

    for phrase in (
        "step",
        "group 10",
        "engage target petrovich",
        "engage armor north left",
    ):
        result = match_transcript(phrase, rules=TARGETING + DIRECTIONS)
        assert (
            result.token is None and not result.pick_candidates and not result.partial
        ), phrase
    assert not build_candidates("armor", TARGETING)
    recovered = match_transcript("engaje armor north", rules=TARGETING)
    assert recovered.token is None
    assert recovered.pick_candidates[0]["slots"] == {
        "descriptor": "armor",
        "sector": "north",
    }


def test_targeting_rules_compile_with_similar_existing_commands() -> None:
    from direction_rules import DIRECTION_PATTERNS
    from targeting_rules import TARGETING_PATTERNS

    from rule_patterns import compile_rules
    from server import _legacy_probe
    from vocabulary import FREE_SPEECH_GUARD

    accepted, rejected = compile_rules(
        [
            *TARGETING_PATTERNS.items(),
            *DIRECTION_PATTERNS.items(),
            ("mark_target", ("mark target", "remember target")),
        ],
        _legacy_probe,
        FREE_SPEECH_GUARD,
    )
    assert not rejected
    assert "engage" in {rule.id for rule in accepted}
