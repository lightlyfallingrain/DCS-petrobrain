"""Tests for `vocabulary.py`'s internal consistency.

This module cannot assert equality against `aircraft-layer`'s
`ALLOWED_COMMANDS` or `body-layer`'s token tables directly -- `audio-adapter`
must stand alone (root `CLAUDE.md` module-independence rule), which is
exactly why `vocabulary.py` is a hand-synced duplicate rather than a
shared import. What *is* testable here is that this file's own two tables
(`TOKENS`, `PHRASES`) stay internally consistent, and that its helpers
behave as `stt_engine.py`/`tools/stt_bench.py` need them to.
"""

from __future__ import annotations

import re

from vocabulary import (
    BAND_WORDS,
    DESCRIPTOR_WORDS,
    LEGACY_F10_TOKENS,
    LEGAL_BEARINGS_DEG,
    PHRASES,
    REFERENT_WORDS,
    RELATIVE_WORDS,
    ROUTING_TOKENS,
    SECTOR_WORDS,
    STEP_DIRECTION_WORDS,
    TIME_OF_DAY_WORDS,
    TOKENS,
    VOICE_ONLY_TOKENS,
    WEAPON_WORDS,
    bearing_digits,
    bearing_phrase,
    normalize_for_match,
    normalized_phrase_index,
    parse_band,
    parse_bearing,
    parse_clock,
    parse_descriptor,
    parse_range_km,
    parse_referent,
    parse_relative_word,
    parse_sector_word,
    parse_step_count,
    parse_step_direction,
    parse_time_of_day,
    parse_weapon,
    report_verbs,
    spoken_phrases,
    to_gbnf,
    to_prompt,
    token_for_phrase,
)


def test_tokens_is_the_groups_with_no_overlap() -> None:
    """No assertion on how many tokens exist, deliberately.

    An earlier version pinned the count at 15 to guard a mirror of the
    F10 menu. That obligation is gone -- voice is the primary command
    surface and the F10 path is being retired, so this vocabulary is
    expected to grow past it and diverge from it. A count assertion here
    would now be a counter someone bumps on every addition, which tests
    nothing. What still matters is structural: the groups are disjoint
    and nothing is duplicated.
    """
    assert TOKENS == LEGACY_F10_TOKENS + VOICE_ONLY_TOKENS + ROUTING_TOKENS
    assert not set(LEGACY_F10_TOKENS) & set(VOICE_ONLY_TOKENS)
    assert len(set(TOKENS)) == len(TOKENS), "TOKENS must not contain duplicates"


def test_report_and_scan_share_bearings_under_different_verbs() -> None:
    """The scan/report bearing pair is the confusion the bench must expose.

    These eight pairs differ by one word, and mishearing that word swaps
    one action for a different one rather than garbling a phrase. Pinning
    the pairing here means a later edit cannot quietly drop one side and
    leave the bench unable to measure it.
    """
    for suffix in ("n", "ne", "e", "se", "s", "sw", "w", "nw"):
        assert f"scan_bearing_{suffix}" in LEGACY_F10_TOKENS
        assert f"report_bearing_{suffix}" in VOICE_ONLY_TOKENS


def test_every_token_has_phrases() -> None:
    assert set(PHRASES) == set(TOKENS)
    for token in TOKENS:
        assert len(PHRASES[token]) >= 1


def test_no_phrase_belongs_to_two_tokens() -> None:
    seen: dict[str, str] = {}
    for token, phrasings in PHRASES.items():
        for phrase in phrasings:
            assert phrase not in seen, (
                f"phrase {phrase!r} claimed by both {seen.get(phrase)!r} and {token!r}"
            )
            seen[phrase] = token


def test_spoken_phrases_covers_every_phrase() -> None:
    all_phrases = spoken_phrases()
    for phrasings in PHRASES.values():
        for phrase in phrasings:
            assert phrase in all_phrases


def test_token_for_phrase_round_trips() -> None:
    for token, phrasings in PHRASES.items():
        for phrase in phrasings:
            assert token_for_phrase(phrase) == token


def test_token_for_phrase_unknown_returns_none() -> None:
    assert token_for_phrase("this is not a command") is None


def test_to_gbnf_contains_every_phrase() -> None:
    grammar = to_gbnf()
    assert grammar.startswith("root ::=")
    for phrase in spoken_phrases():
        assert f'"{phrase}"' in grammar


def test_normalization_bridges_digits_and_number_words() -> None:
    """The failure this exists to prevent is a silent one.

    Recognizers return "report 3 o'clock"; `PHRASES` spells "report three
    o'clock". Without bridging, every clock clip scores as a miss while
    having been heard perfectly -- and on a bench report that is
    indistinguishable from a recognition failure, which is the wrong
    conclusion to hand someone judging whether recognition works on their
    voice.
    """
    assert normalize_for_match(" Report 3 o'clock.") == "report three o'clock"
    assert normalize_for_match("report 12 o’clock") == "report twelve o'clock"
    assert normalize_for_match("report 8 oclock") == "report eight o'clock"


def test_normalization_folds_case_punctuation_and_compass_spelling() -> None:
    assert normalize_for_match("SCAN LEFT") == "scan left"
    assert normalize_for_match(" Scan left.") == "scan left"
    assert normalize_for_match("Scan bearing north-west.") == "scan bearing northwest"
    assert normalize_for_match("scan north west") == "scan northwest"


def test_normalization_does_not_repair_a_wrong_verb() -> None:
    """Normalization must not do the matcher's job.

    "record" for "report" is a real mishearing observed from ggml-base.en.
    Folding it away here would hide the single most consequential error
    class in this vocabulary -- verbs select the action, so a wrong verb
    runs a different command rather than garbling a word. Whether to
    forgive it is the matcher's decision, made with a verb anchor; this
    step only removes differences that carry no meaning.
    """
    assert normalize_for_match("record three o'clock") != normalize_for_match(
        "report three o'clock"
    )


def test_every_phrase_normalizes_to_a_unique_token() -> None:
    index = normalized_phrase_index()
    assert len(index) == len(spoken_phrases())
    for token in TOKENS:
        for phrase in PHRASES[token]:
            assert index[normalize_for_match(phrase)] == token


def test_routing_tokens_are_not_commands() -> None:
    """Routing tokens must stay separable from dispatchable commands.

    `wake_petrovich` and `cancel_nevermind` are recognised and measured
    like any other token, but dispatching either as a command would be a
    bug -- one selects which interpreter handles the transmission, the
    other retracts it. Keeping them in their own tuple is what lets a
    consumer tell the two kinds apart without a name-prefix convention.
    """
    assert set(ROUTING_TOKENS).isdisjoint(LEGACY_F10_TOKENS)
    assert set(ROUTING_TOKENS).isdisjoint(VOICE_ONLY_TOKENS)
    for token in ROUTING_TOKENS:
        assert token in TOKENS
        assert PHRASES[token]


def test_wake_word_has_bare_and_greeted_forms() -> None:
    """Both forms get said, often in one sortie, so both must be heard."""
    phrasings = PHRASES["wake_petrovich"]
    assert any(p == "petrovich" for p in phrasings)
    assert any(p.endswith("petrovich") and p != "petrovich" for p in phrasings)


def test_stop_and_nevermind_are_distinct_tokens() -> None:
    """They look similar and behave oppositely in time.

    `stop_talking` interrupts Petrovich the moment it is recognised;
    `cancel_nevermind` retracts the player's own transmission and can
    only be acted on once that transmission closes. Collapsing them --
    or letting normalization fold one onto the other -- would make an
    interrupt retract a command, or a retraction silence the crew.
    """
    assert normalize_for_match("stop") != normalize_for_match("nevermind")
    index = normalized_phrase_index()
    assert index[normalize_for_match("stop")] == "stop_talking"
    assert index[normalize_for_match("nevermind")] == "cancel_nevermind"


def test_silence_is_distinct_from_stop_talking() -> None:
    """`silence` ("say nothing from here on") and `stop_talking` ("stop
    talking right now") answer different questions and must stay
    separable -- a pilot who wants both says both."""
    assert "silence" in VOICE_ONLY_TOKENS
    index = normalized_phrase_index()
    assert index[normalize_for_match("stop")] == "stop_talking"
    for phrase in PHRASES["silence"]:
        assert index[normalize_for_match(phrase)] == "silence"


def test_bearing_digits_are_always_three() -> None:
    assert bearing_digits(320) == "three two zero"
    assert bearing_digits(5) == "zero zero five"
    assert bearing_digits(0) == "zero zero zero"


def test_parse_bearing_accepts_digits_and_words_interchangeably() -> None:
    """Recognizers mix the two freely, sometimes within one clip."""
    for text in (
        "scan bearing three two zero",
        "scan bearing 320",
        "scan bearing 3 2 0",
    ):
        assert parse_bearing(text).degrees == 320


def test_bearing_resolution_rejects_impossible_values() -> None:
    """The 5 degree step is a checksum, and this is the property it buys.

    Roughly four out of five mishearings land on a number that cannot be
    a real bearing. Returning those as `heard` without `degrees` lets the
    caller ask the player to say again rather than turning to a heading
    nobody said -- a wrong heading flown confidently being much worse
    than one more readback.
    """
    parsed = parse_bearing("scan bearing three two one")
    assert parsed.degrees is None
    assert parsed.heard == 321

    assert parse_bearing("scan bearing nine nine nine").degrees is None
    assert parse_bearing("scan north").heard is None


def test_every_legal_bearing_round_trips() -> None:
    for degrees in LEGAL_BEARINGS_DEG:
        assert parse_bearing(bearing_phrase("scan", degrees)).degrees == degrees


def test_sampled_bearings_cover_every_digit() -> None:
    """The sample exists to measure per-digit reliability, not per-bearing.

    Numbers are the accent-fragile part of this vocabulary, so a sample
    that never says "six" would leave a gap the bench cannot see.
    """
    spoken = "".join(
        p for p in PHRASES["scan_bearing_deg"] + PHRASES["report_bearing_deg"]
    )
    for digit_name in (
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
    ):
        assert digit_name in spoken, f"no sampled bearing says {digit_name!r}"


def test_bearing_compass_phrasings_are_gone() -> None:
    """The user does not say "scan bearing north" -- only "scan north".

    Kept as a test because the phrasing looks natural in a table and
    could easily be reinstated by someone tidying up.
    """
    for phrase in spoken_phrases():
        if "bearing" in phrase:
            assert any(
                word in phrase
                for word in ("zero", "one", "two", "three", "four", "five")
            ), f"{phrase!r} pairs 'bearing' with a compass word"


def test_no_phrasing_carries_a_filler_article() -> None:
    """Phrasings are what this speaker says, not idiomatic English.

    "watch the nearest" and "scan to the right" were both dropped on
    direction. Each costs clips to record and gives a mishearing one more
    way to resolve to something legal, while adding no coverage, since
    the bench can only measure what actually gets uttered. Pinned as a
    test because articles read as natural and would slip back in the next
    time somebody extends this table.
    """
    for token, phrasings in PHRASES.items():
        for phrase in phrasings:
            words = phrase.split()
            for filler in ("the", "a", "an", "to"):
                assert filler not in words, (
                    f"{token}: {phrase!r} carries filler {filler!r}"
                )


def test_bearing_digit_runs_expand_back_to_words() -> None:
    """A heard "180" and a spoken "one eight zero" must compare equal.

    Whisper writes spoken digit sequences back as a numeral -- and
    sometimes as "1.8.0", whose punctuation normalization already
    removes. Left alone, a bearing heard perfectly scores as a complete
    miss, which is the same silent failure the clock bridging fixed: a
    representation difference presenting as a recognition failure, in the
    one part of the vocabulary where numbers are most fragile anyway.
    """
    spoken = normalize_for_match("scan bearing one eight zero")
    assert normalize_for_match("scan bearing 180") == spoken
    assert normalize_for_match("Screen bearing 1.8.0").endswith("one eight zero")


def test_digit_expansion_only_applies_after_bearing() -> None:
    """Clock positions stay whole; only bearings are digit sequences.

    "report 12 o'clock" means twelve, not one-two, so the expansion is
    anchored on the word "bearing" rather than applied to every numeral.
    """
    assert normalize_for_match("report 12 o'clock") == "report twelve o'clock"


def test_whisper_repetition_loops_collapse() -> None:
    """Whisper loops on short utterances; the words are still right.

    Two of the four errors in this project's best bench run were this
    and nothing else -- "Scan west, scan west, scan west..." scored as a
    total miss despite being a perfect recognition with too many copies.
    """
    assert normalize_for_match("Scan west, scan west, scan west.") == "scan west"
    assert (
        normalize_for_match("clock left, clock left, clock left, clock") == "clock left"
    )


def test_collapsing_leaves_genuine_phrases_alone() -> None:
    """A real phrase must survive, including incidental word repeats."""
    for phrase in spoken_phrases():
        assert normalize_for_match(phrase) == normalize_for_match(phrase)
        assert len(normalize_for_match(phrase).split()) == len(phrase.split())


# --- follow's slot parsers (plans/watch-reporting/plan.md Decision 2b-i) ---


def test_parse_clock_reads_a_number_word_before_oclock() -> None:
    assert parse_clock("follow two o'clock") == 2
    assert parse_clock("follow twelve o'clock three km") == 12


def test_parse_clock_accepts_a_single_digit_and_apostrophe_variants() -> None:
    assert parse_clock("follow 3 oclock") == 3
    assert parse_clock("follow 3 o clock") == 3


def test_parse_clock_returns_none_with_no_clock_phrase() -> None:
    assert parse_clock("follow armor three km") is None
    assert parse_clock("follow nearest") is None


def test_parse_range_km_reads_word_and_digit_forms() -> None:
    assert parse_range_km("follow three km") == 3
    assert parse_range_km("follow fifteen kilometres") == 15
    assert parse_range_km("follow 3 km") == 3


def test_parse_range_km_rejects_out_of_range_values() -> None:
    assert parse_range_km("follow 50 km") is None


def test_parse_range_km_returns_none_with_no_range_phrase() -> None:
    assert parse_range_km("follow armor two o'clock") is None


def test_parse_descriptor_matches_the_closed_set() -> None:
    for word in DESCRIPTOR_WORDS:
        assert parse_descriptor(f"follow the {word}") == word


def test_parse_descriptor_returns_none_for_an_unrecognised_word() -> None:
    assert parse_descriptor("follow the helicopter") is None


# --- `[[BL-B102]]`'s referent words -----------------------------------


def test_parse_referent_matches_both_recognised_words() -> None:
    for word in REFERENT_WORDS:
        assert parse_referent(f"follow {word}") is True


def test_parse_referent_returns_false_without_a_referent_word() -> None:
    assert parse_referent("follow nearest") is False


def test_referent_words_is_exactly_it_that_and_them() -> None:
    """Explore-notes decision 6: "keep current vocabulary" -- no other
    pronoun form ("him", "this one", "the second one") is admitted.
    "them" joined by user direction (`[[BL-B171]]`, 2026-12-17: *"mark
    it/that/them" is better*)."""
    assert REFERENT_WORDS == ("it", "that", "them")


# --- the slotted crew query's three new parsers and its mirror tables
# (plans/crew-query-path/plan.md Decision A / Decision E) ---


def test_report_token_exists_and_is_voice_only() -> None:
    """`PHRASES`/`TOKENS` parity for the new token is already covered
    structurally (`test_every_token_has_phrases`, plus `vocabulary.py`'s
    own import-time assertion). What this adds is that it landed in the
    right group: it has no F10 button, so it must not be in
    `LEGACY_F10_TOKENS`."""
    assert "report" in VOICE_ONLY_TOKENS
    assert "report" not in LEGACY_F10_TOKENS
    assert "report" in TOKENS
    assert PHRASES["report"]


def test_bare_report_phrasings_stay_with_report_all() -> None:
    """A zero-slot query must keep resolving to the flat legacy command,
    so neither bare verb may appear among the slotted token's phrasings --
    and `normalized_phrase_index` raises rather than letting one shadow
    the other, which this exercises by calling it."""
    assert "report" not in PHRASES["report"]
    assert "describe" not in PHRASES["report"]
    index = normalized_phrase_index()
    assert index["report"] == "report_all"
    assert index["describe"] == "report_all"


def test_report_verbs_are_report_and_describe() -> None:
    """Both verbs, in this one table, is what makes `"describe"` a
    substitutable verb rather than merely an anchorable one -- the gap
    `0caa39e` left (`plans/crew-query-path/plan.md`, measured finding 2)."""
    assert report_verbs() == ("report", "describe")


def test_report_phrasings_cover_both_verbs_and_every_slot_shape() -> None:
    """The phrasings are recogniser bias hints, so what matters is
    coverage of the *shapes* the bench should measure, not exhaustiveness:
    both verbs, and at least one example each of relative, clock, cardinal,
    descriptor and band."""
    phrasings = PHRASES["report"]
    assert any(p.startswith("report ") for p in phrasings)
    assert any(p.startswith("describe ") for p in phrasings)
    assert any(any(w in p.split() for w in RELATIVE_WORDS) for p in phrasings)
    assert any("o'clock" in p for p in phrasings)
    assert any(any(w in p.split() for w in SECTOR_WORDS) for p in phrasings)
    assert any(any(w in p.split() for w in DESCRIPTOR_WORDS) for p in phrasings)
    assert any(any(w in p.split() for w in BAND_WORDS) for p in phrasings)


def test_sector_words_are_exactly_the_eight_compass_directions() -> None:
    """This side of the `SECTOR_WORDS` <-> `belief.crew_console.
    _SECTOR_SCAN_LABELS` hand-synced mirror (Decision E). body-layer
    asserts the same membership against its own table; a drift then fails
    a test on whichever side changed, rather than during a sortie."""
    assert set(SECTOR_WORDS) == {
        "north",
        "northeast",
        "east",
        "southeast",
        "south",
        "southwest",
        "west",
        "northwest",
    }
    assert len(SECTOR_WORDS) == 8


def test_relative_words_are_exactly_the_four_relative_sectors() -> None:
    """This side of the `RELATIVE_WORDS` <-> `perception.gaze.
    RELATIVE_SECTORS` mirror. The four values are body-layer's
    `RelativeSector` literals verbatim, which is what lets a slot value
    cross the seam as JSON with no translation table."""
    assert set(RELATIVE_WORDS) == {"left", "right", "ahead", "full"}


def test_band_words_name_exactly_three_bands() -> None:
    """This side of the `BAND_WORDS` <-> `belief.crew_console.
    _REPORT_BAND_BOUNDS_M` mirror. The *boundaries* (2 km / 5 km) are
    deliberately not here -- a recogniser has no business knowing metres --
    so what this side owns is the three band names and their synonyms."""
    assert set(BAND_WORDS.values()) == {"near", "medium", "far"}


def test_parse_sector_word_reads_each_compass_word() -> None:
    for word in SECTOR_WORDS:
        assert parse_sector_word(f"report {word}") == word


def test_parse_sector_word_does_not_match_inside_a_longer_word() -> None:
    """Whole-word matching, not substring. `"north"` sits inside
    `"northeast"`/`"northwest"`, and a substring scan would resolve the
    wrong sector for both -- a bug this project has shipped once already
    (a coverage floor's bare-substring scan matching inside longer
    codes)."""
    assert parse_sector_word("report northeast") == "northeast"
    assert parse_sector_word("report northwest") == "northwest"
    assert parse_sector_word("report southeast") == "southeast"


def test_parse_sector_word_accepts_a_split_compass_spelling() -> None:
    """`normalize_for_match` folds `"north east"`/`"north-east"` onto the
    solid form before this parser sees it, so a recogniser's spacing
    cannot cost a slot."""
    assert parse_sector_word("report north east") == "northeast"
    assert parse_sector_word("report South-West") == "southwest"


def test_parse_sector_word_returns_none_without_a_compass_word() -> None:
    assert parse_sector_word("report two o'clock near") is None


def test_parse_relative_word_reads_each_relative_sector() -> None:
    for word in RELATIVE_WORDS:
        assert parse_relative_word(f"report {word}") == word


def test_parse_relative_word_returns_none_without_a_relative_word() -> None:
    assert parse_relative_word("report north") is None


def test_parse_band_reads_every_spoken_form() -> None:
    for word, band in BAND_WORDS.items():
        assert parse_band(f"report two o'clock {word}") == band


def test_parse_band_reads_the_multi_word_forms_decision_12_gives() -> None:
    """*"close in"*, *"medium distance"*, *"far out"* -- all discriminated
    by their first word, which is why a word-level table is enough and no
    phrase matcher is needed here."""
    assert parse_band("report two o'clock close in") == "near"
    assert parse_band("report two o'clock medium distance") == "medium"
    assert parse_band("report two o'clock far out") == "far"


def test_parse_band_takes_the_first_band_word_the_pilot_said() -> None:
    """Transcript order, not table order: a band has several synonyms per
    value, so "whichever came first" is the only tie-break that means
    anything. (Contrast `parse_descriptor`/`parse_sector_word`, where one
    word per value makes table order the natural tie-break.)"""
    assert parse_band("report near far") == "near"
    assert parse_band("report far near") == "far"


def test_parse_band_returns_none_without_a_band_word() -> None:
    assert parse_band("report two o'clock") is None


def test_band_words_do_not_collide_with_any_other_slot_vocabulary() -> None:
    """The five slot vocabularies must stay disjoint, or one transcript
    word would fill two slots and the *where* mutual-exclusion check would
    start firing on a single spoken direction."""
    assert not set(BAND_WORDS) & set(DESCRIPTOR_WORDS)
    assert not set(BAND_WORDS) & set(SECTOR_WORDS)
    assert not set(BAND_WORDS) & set(RELATIVE_WORDS)
    assert not set(DESCRIPTOR_WORDS) & set(SECTOR_WORDS)
    assert not set(DESCRIPTOR_WORDS) & set(RELATIVE_WORDS)
    assert not set(SECTOR_WORDS) & set(RELATIVE_WORDS)


# -- plans/attack-run/plan.md Decision 6 (step's direction/count slots) --


def test_parse_step_direction_reads_every_spoken_form() -> None:
    for word, direction in STEP_DIRECTION_WORDS.items():
        assert parse_step_direction(f"step {word}") == direction


def test_parse_step_direction_returns_none_without_a_direction_word() -> None:
    assert parse_step_direction("step") is None


def test_parse_step_direction_takes_the_first_word_the_pilot_said() -> None:
    """Transcript order, the same tie-break `parse_band` uses and for the
    identical reason: several synonyms per value."""
    assert parse_step_direction("step left right") == "left"


def test_parse_step_count_reads_digits_and_number_words() -> None:
    assert parse_step_count("step 2 left") == 2
    assert parse_step_count("step two left") == 2


def test_parse_step_count_returns_none_without_a_count() -> None:
    assert parse_step_count("step left") is None


# -- plans/attack-run/plan.md Decision 15 (engage's weapon slot) ---------


def test_parse_weapon_reads_each_weapon_word() -> None:
    for weapon in WEAPON_WORDS:
        assert parse_weapon(f"engage armor {weapon}") == weapon


def test_parse_weapon_returns_none_without_a_weapon_word() -> None:
    assert parse_weapon("engage armor north") is None


# -- [[BL-B81]] (radio check / greeting) ---------------------------------


def test_radio_check_token_exists_and_is_voice_only() -> None:
    """Same structural check as `test_report_token_exists_and_is_voice_only`
    above: no F10 button, so it must not be in `LEGACY_F10_TOKENS`."""
    assert "radio_check" in VOICE_ONLY_TOKENS
    assert "radio_check" not in LEGACY_F10_TOKENS
    assert "radio_check" in TOKENS
    assert PHRASES["radio_check"] == ("radio check",)


def test_greeting_token_exists_and_is_voice_only() -> None:
    assert "greeting" in VOICE_ONLY_TOKENS
    assert "greeting" not in LEGACY_F10_TOKENS
    assert "greeting" in TOKENS
    assert PHRASES["greeting"]


def test_time_of_day_words_are_exactly_the_four_greetings() -> None:
    """This side of the `TIME_OF_DAY_WORDS` <-> `belief.crew_console.
    _GREETING_TIMES_OF_DAY` hand-synced mirror --
    `test_greeting_times_of_day_are_exactly_the_four_greetings` in
    `body-layer/tests/test_crew_console.py` asserts the same membership
    against its own set; a drift then fails a test on whichever side
    changed, rather than during a sortie."""
    assert set(TIME_OF_DAY_WORDS) == {"morning", "day", "evening", "night"}
    assert len(TIME_OF_DAY_WORDS) == 4


def test_greeting_phrasings_cover_every_time_of_day() -> None:
    """One recorded phrasing per `TIME_OF_DAY_WORDS` value -- the bias
    hints must actually cover the slot's whole closed set, not just some
    of it."""
    phrasings = PHRASES["greeting"]
    for time_of_day in TIME_OF_DAY_WORDS:
        assert any(time_of_day in p.split() for p in phrasings)


def test_time_of_day_words_do_not_collide_with_any_other_slot_vocabulary() -> None:
    """Same reasoning as `test_band_words_do_not_collide_with_any_other_
    slot_vocabulary`: the slot vocabularies must stay disjoint, or one
    transcript word would resolve to two different slots."""
    assert not set(TIME_OF_DAY_WORDS) & set(BAND_WORDS)
    assert not set(TIME_OF_DAY_WORDS) & set(DESCRIPTOR_WORDS)
    assert not set(TIME_OF_DAY_WORDS) & set(SECTOR_WORDS)
    assert not set(TIME_OF_DAY_WORDS) & set(RELATIVE_WORDS)


def test_parse_time_of_day_reads_each_greeting_word() -> None:
    for word in TIME_OF_DAY_WORDS:
        assert parse_time_of_day(f"good {word} petrovich") == word


def test_parse_time_of_day_returns_none_without_a_greeting_word() -> None:
    assert parse_time_of_day("good job petrovich") is None


def _prompt_words() -> set[str]:
    return set(re.findall(r"[a-z']+", to_prompt().lower()))


def test_prompt_carries_every_word_of_every_phrasing() -> None:
    """The vocabulary/prompt sync rule (user direction, 2026-10-23): a word
    the matcher is meant to hear must be in whisper's prompt, or it comes
    back as a near-homophone -- "silence" as "violence" was logged
    2026-10-15 while `silence` was missing from the sampled prompt.
    Derived from the tables here, not from `recognised_words`, so dropping
    a source from that function fails this test rather than shrinking it."""
    missing = {
        (token, word)
        for token in TOKENS
        for phrase in PHRASES[token]
        for word in re.findall(r"[a-z']+", phrase.lower())
        if word not in _prompt_words()
    }
    assert not missing


def test_prompt_carries_every_slot_word() -> None:
    """Slot words are never a whole phrasing, so a phrasing sample cannot
    cover them: "SAM" was absent and was logged as "same ahead"."""
    slot_tables = {
        "DESCRIPTOR_WORDS": DESCRIPTOR_WORDS,
        "SECTOR_WORDS": SECTOR_WORDS,
        "RELATIVE_WORDS": RELATIVE_WORDS,
        "TIME_OF_DAY_WORDS": TIME_OF_DAY_WORDS,
        "BAND_WORDS": tuple(BAND_WORDS),
        "STEP_DIRECTION_WORDS": tuple(STEP_DIRECTION_WORDS),
        "WEAPON_WORDS": WEAPON_WORDS,
        "REFERENT_WORDS": REFERENT_WORDS,
    }
    missing = {
        (table, word)
        for table, words in slot_tables.items()
        for word in words
        if word not in _prompt_words()
    }
    assert not missing


def test_prompt_fits_whisper_prompt_budget() -> None:
    """whisper.cpp keeps only the last `n_text_ctx/2` = 224 prompt tokens
    and silently drops the front -- the framing sentence would go first.
    No tokenizer is a dependency here, so this bounds words instead:
    measured 2026-10-23 with GPT-2 BPE (the `.en` models' tokenizer), the
    prompt is 133 tokens for 122 words, ~1.1 tokens per word. 180 words
    is ~200 tokens at that ratio, leaving margin; past it, re-measure
    before raising the bound."""
    assert len(to_prompt().split()) <= 180


def test_niner_reads_as_nine_and_reaches_the_prompt() -> None:
    """User direction, 2026-12-17: radio "niner" is 9, and whisper is told
    the word exists."""
    from vocabulary import recognised_words

    assert normalize_for_match("heading three one niner") == "heading three one nine"
    assert "niner" in recognised_words()
    assert "niner" in to_prompt()
