"""`[[BL-17]]` Stage 4's flight-control rule patterns (`plans/speech-rules/
plan.md` D18) -- differential pins against the deleted legacy slotted
branches/parsers this stage replaced (`test_bl16_stage_p2_vocabulary.py`,
removed in this same stage), plus the real collision check (D9) over the
whole real pattern set, hand-copied from `body-layer/config/rules/
flight.lua` (module independence: this subproject cannot import that
file). Keep these pattern strings in sync with the Lua file by hand, the
same convention `test_command_matcher_rules.py`'s own `_TURN_RULE` already
follows."""

from __future__ import annotations

import command_matcher
from command_matcher import match_transcript
from rule_patterns import (
    CompiledPattern,
    CompiledRule,
    LegacyProbeResult,
    compile_rules,
    parse_pattern,
    rule_words,
)
from vocabulary import FREE_SPEECH_GUARD


def _rule(rule_id: str, pattern: str) -> CompiledRule:
    return CompiledRule(
        id=rule_id, patterns=(CompiledPattern(pattern, parse_pattern(pattern)),)
    )


#: Every rule `config/rules/flight.lua` ships, `(id, pattern)` -- the
#: `category` argument `when.speech` also takes plays no part in
#: matching (`server.py`'s own comment on why `compile_rules` never
#: reads it), so it is omitted here. **Still single-pattern strings**
#: (`[[BL-17]]` multi-pattern stage) -- no shipped `flight.lua` rule
#: gained a second pattern in Stage 1-4; `_rule`/`compile_rules` below
#: wrap each one in a one-element tuple at the call site instead of
#: changing this table's own shape.
_FLIGHT_RULE_PATTERNS: tuple[tuple[str, str], ...] = (
    ("turn_heading_relative", "turn <direction:left|right> <degrees:angle>"),
    # `[[BL-B129]]` D6: this entry had drifted from the real shipped
    # pattern (`"<heading_deg:heading>"`, missing the `<verb:turn|fly>
    # heading` prefix `flight.lua` actually has) since before D6 -- the
    # real pattern's own double-"heading" defect (the slot's own hidden
    # anchor duplicating this literal) was undiscovered until D3's
    # implementation. Corrected to the real string.
    ("turn_heading", "<verb:turn|fly> heading <heading_deg:heading>"),
    ("level_flight", "level <form:flight|off>"),
    ("set_speed", "speed <speed_target:speed_target>"),
    ("speed_step", "<verb:slow|speed> <direction:down|up>"),
    (
        "set_altitude",
        "altitude <altitude_m:quantity> [<reference:radar|barometric>]",
    ),
    ("altitude_step", "<direction:climb|descend> <amount_m:quantity>"),
    ("hold_altitude", "hold altitude"),
    ("level_off", "stop turn"),
    ("hvrt_translate_left", "left"),
    ("hvrt_translate_right", "right"),
    ("hvrt_translate_forward", "forward"),
    ("hvrt_translate_back", "back"),
    ("hvrt_hold", "hold"),
    ("hvrt_step_up", "up"),
    ("hvrt_step_down", "down"),
    ("you_have_controls", "you have controls"),
    ("i_have_controls", "i have controls"),
)

_FLIGHT_RULES: tuple[CompiledRule, ...] = tuple(
    _rule(rule_id, pattern) for rule_id, pattern in _FLIGHT_RULE_PATTERNS
)


def _real_legacy_probe(text: str) -> LegacyProbeResult:
    """Mirrors `server.py`'s own `_legacy_probe` exactly -- the real
    legacy matcher, no `rules=` argument, so it is unaffected by
    whatever candidate rule is being checked."""
    result = match_transcript(text)
    return LegacyProbeResult(
        token=result.token,
        verb_anchored=result.verb_anchored,
        match_ratio=result.match_ratio,
    )


#: **Notable discovery, Stage 4, recalibrated 2026-11-17** -- running the
#: *real* flight rule set through the *real* collision check (D9) first
#: surfaced five candidate wording collisions, all under D9/D13's
#: original "any hit at or above the floor disables" criterion. That
#: criterion did not distinguish *same* wording (U10's own words --
#: `body-layer/ROADMAP/BL-17.md` "Settled after the goal check": "Two
#: rules claiming the same wording: both disabled") from merely *similar*
#: wording, so it over-fired -- `rule_patterns._is_genuine_collision`
#: replaces it with a ratio/`SEPARATION_MIN`-aware comparison (own ratio
#: vs. the competing resolution's own ratio on the same sample; see that
#: function's own docstring for the exact three-way split). Re-measured
#: against the recalibrated check, **three of the five are rescued**
#: (own confidently outscores the competing resolution, so there is
#: nothing for the runtime confirm band to need help with):
#:
#: - `set_speed` / `altitude_step`: own `1.0` (exact) vs. the other
#:   rule's `0.5` fuzzy word-set resolution, both directions -- gap
#:   `0.5`, far clear of `SEPARATION_MIN` in `set_speed`'s favour.
#: - `level_off` / the existing `observe_off` command: own `1.0` vs.
#:   legacy's `0.75` -- gap `0.25`.
#:
#: **`straight`/`hvrt_translate_right` collided** (a perturbed
#: "straight" lands exactly on the HVRT bare word "right"); the user
#: dropped the `straight` synonym (2026-11-17, "Drop "straight"") --
#: "level off" does the same thing -- so none remain.
#:
#: These are real: `compile_rules`'s own rule x legacy check is fixed in
#: this same stage to stop flagging a sample that resolves to the rule's
#: *own* id as a collision (the actual bug this discovery process also
#: found, affecting all seven HVRT bare-word rules before the fix) and
#: `heading`'s own collision-probe sample moved off a value that
#: coincided with `scan_bearing_deg`'s hardcoded example list -- both
#: zero-behaviour-change fixes, already applied. `body.py`'s existing
#: `_push_rules` already handles an adapter-rejected rule exactly like a
#: load-time failure (D6): one stderr banner naming each id and reason,
#: "Action file error." spoken once, and the id excluded from
#: `enabled_rule_ids` -- graceful, not silent, degradation that needed no
#: new code.
_EXPECTED_REJECTED_IDS: frozenset[str] = frozenset()


def test_the_real_shipped_pattern_set_rejects_exactly_the_known_collisions() -> None:
    """Mirrors body-layer's own `test_shipped_rule_files_load_with_zero_
    failures` from this side, but -- unlike that one -- this is **not** a
    zero-rejections pin; see `_EXPECTED_REJECTED_IDS`'s own comment.
    A rejection *count* that drifts (up or down) from this exact set is
    exactly the kind of change that must be looked at, not silently
    absorbed by a looser assertion."""
    accepted, rejected = compile_rules(
        [(rid, (pattern,)) for rid, pattern in _FLIGHT_RULE_PATTERNS],
        _real_legacy_probe,
        FREE_SPEECH_GUARD,
    )
    assert {r.id for r in rejected} == _EXPECTED_REJECTED_IDS
    assert {rule.id for rule in accepted} == {
        rid for rid, _ in _FLIGHT_RULE_PATTERNS
    } - _EXPECTED_REJECTED_IDS


class TestTurnHeadingAbsolute:
    """Differential pin against the deleted `parse_heading_deg`'s
    digit-by-digit form (`test_bl16_stage_p2_vocabulary.py`'s own
    `TestParseHeadingDeg`/`TestMatchTranscriptTurnHeading`).

    `[[BL-B129]]` D6 moved "heading" out of the `heading` slot type's
    own `consume` and into this pattern's grammar as an ordinary
    literal -- every phrase below now needs the verb
    ("turn"/"fly") the real pattern actually requires, which the
    pre-D6 fixture (missing that prefix entirely) never exercised."""

    def test_digit_by_digit(self) -> None:
        result = match_transcript("turn heading three one five", rules=_FLIGHT_RULES)
        assert result.token == "turn_heading"
        assert result.slots == {"verb": "turn", "heading_deg": 315}

    def test_digits(self) -> None:
        result = match_transcript("fly heading 090", rules=_FLIGHT_RULES)
        assert result.token == "turn_heading"
        assert result.slots == {"verb": "fly", "heading_deg": 90}

    def test_a_homophone_mid_run_resolves(self) -> None:
        """`[[BL-17]]`/`[[BL-B129]]` D3's own bench-measured case:
        "heading **to** seven zero" -> 270 -- now reachable through the
        real shipped pattern, not just the bare slot
        (`test_rule_patterns.py::TestDigitWordHomophones`)."""
        result = match_transcript("turn heading to seven zero", rules=_FLIGHT_RULES)
        assert result.token == "turn_heading"
        assert result.slots == {"verb": "turn", "heading_deg": 270}

    def test_a_value_above_360_does_not_match(self) -> None:
        result = match_transcript("turn heading nine nine nine", rules=_FLIGHT_RULES)
        assert result.token is None

    def test_heading_with_nothing_after_it_does_not_match(self) -> None:
        result = match_transcript("turn heading", rules=_FLIGHT_RULES)
        assert result.token is None

    def test_the_legacy_compass_point_form_is_dropped(self) -> None:
        """`[[BL-17]]` Stage 4's own deliberate narrowing (D18): the
        shipped `heading` slot type is three digits only, with no
        compass-word alternative -- "heading north" used to resolve via
        `parse_heading_deg`'s compass branch and no longer does."""
        result = match_transcript("turn heading north", rules=_FLIGHT_RULES)
        assert result.token is None

    def test_turn_heading_relative_is_unaffected(self) -> None:
        """ "turn left two zero" still anchors on "turn," not "heading" --
        `turn_heading`'s own pattern needs the literal word "heading"
        after the verb, so the two rules never compete."""
        result = match_transcript("turn left two zero", rules=_FLIGHT_RULES)
        assert result.token == "turn_heading_relative"

    def test_double_heading_no_longer_matches(self) -> None:
        """`[[BL-B129]]` D6's own fix target: before D6, this exact
        wording was the *only* one the real shipped pattern accepted
        (the slot's own hidden anchor duplicating this pattern's own
        literal "heading") -- "turn heading three one five", what a
        pilot actually says, never matched. Rejected now, as unconsumed
        extra "heading" should be."""
        result = match_transcript(
            "turn heading heading three one five", rules=_FLIGHT_RULES
        )
        assert result.token is None

    def test_heading_alone_without_the_verb_does_not_match(self) -> None:
        """ "heading 315" with no "turn"/"fly" verb before it must not
        become `turn_heading` -- the verb is a required, not optional,
        element of this pattern."""
        result = match_transcript("heading 315", rules=_FLIGHT_RULES)
        assert result.token is None


class TestLevelFlight:
    def test_level_flight(self) -> None:
        assert match_transcript("level flight", rules=_FLIGHT_RULES).token == (
            "level_flight"
        )

    def test_level_off_phrasing_resolves_to_level_flight_not_level_off(self) -> None:
        """ "level off" is `level_flight`'s own second wording
        (`"level <form:flight|off>"`), not `level_off`'s -- that rule's
        real pattern is "stop turn" (`TestPlainPhrases.test_level_off`).
        This is the exact collision `[[BL-17]]`'s own Stage 5 U25 proof
        measured when it tried adding "level off" as a second pattern to
        `level_off`: both rules resolve this wording at ratio 1.0, which
        is why that trial pattern was reverted rather than kept
        (`plans/speech-rules/plan-multi-pattern.md`'s own U25 entry).
        Corrected 2026-12-11 (`plans/speech-rules/review-multi-pattern.md`
        Required Fix 3) -- this fixture used to read
        `("level_off", "level off")`, which does not match the real file
        and hid exactly this collision from this test module."""
        result = match_transcript("level off", rules=_FLIGHT_RULES)
        assert result.token == "level_flight"
        assert result.slots == {"form": "off"}


class TestSetSpeed:
    """Differential pin against the deleted `parse_speed_value`
    (`test_bl16_stage_p2_vocabulary.py`'s own `TestParseSpeedValue`/
    `TestMatchTranscriptSpeed`)."""

    def test_numeric(self) -> None:
        result = match_transcript("speed two zero zero", rules=_FLIGHT_RULES)
        assert result.token == "set_speed"
        assert result.slots == {"speed_target": {"kind": "number", "value": 200}}

    def test_max(self) -> None:
        result = match_transcript("speed max", rules=_FLIGHT_RULES)
        assert result.token == "set_speed"
        assert result.slots == {"speed_target": {"kind": "max"}}

    def test_speed_up_resolves_to_speed_step_not_set_speed(self) -> None:
        """`speed_target`'s own grammar does not accept "up" (neither a
        number nor the literal "max"), so `set_speed` does not match at
        all -- `speed_step` is the only rule left standing, the same
        disambiguation the deleted `parse_speed_value`'s "immediate
        token only" rule used to provide."""
        result = match_transcript("speed up", rules=_FLIGHT_RULES)
        assert result.token == "speed_step"


class TestSpeedStep:
    """Differential pin against the deleted `parse_speed_step_direction`."""

    def test_slow_down(self) -> None:
        result = match_transcript("slow down", rules=_FLIGHT_RULES)
        assert result.token == "speed_step"
        assert result.slots == {"verb": "slow", "direction": "down"}

    def test_speed_up(self) -> None:
        result = match_transcript("speed up", rules=_FLIGHT_RULES)
        assert result.token == "speed_step"
        assert result.slots == {"verb": "speed", "direction": "up"}

    def test_the_two_invalid_pairings_still_match_the_pattern(self) -> None:
        """The pattern's own two word-sets admit "slow up"/"speed down"
        too (full-consumption matching has no exclusive-or) -- the
        rule's own Lua handler rejects them explicitly (`config/rules/
        flight.lua`'s own comment); this is a matching-layer pin that
        they still reach the rule (`token` is set), not a claim about
        what the handler does with them."""
        for text in ("slow up", "speed down"):
            result = match_transcript(text, rules=_FLIGHT_RULES)
            assert result.token == "speed_step", text


class TestSetAltitude:
    """Differential pin against the deleted `parse_altitude_value`.

    **"alt" dropped (`[[BL-B129]]` D1)** -- `set_altitude`'s verb slot was
    a `<verb:alt|altitude>` word-set; it is now the plain literal
    "altitude", so `result.slots` no longer carries a `"verb"` key at
    all. The former `test_alt_without_reference` pinned exactly the
    wording this decision removes, so it is gone, not reworded -- "alt"
    is no longer a legal way to say this command."""

    def test_altitude_without_reference(self) -> None:
        result = match_transcript("altitude three zero zero", rules=_FLIGHT_RULES)
        assert result.token == "set_altitude"
        assert result.slots == {"altitude_m": 300}

    def test_altitude_with_radar(self) -> None:
        result = match_transcript("altitude three zero zero radar", rules=_FLIGHT_RULES)
        assert result.token == "set_altitude"
        assert result.slots == {
            "altitude_m": 300,
            "reference": "radar",
        }

    def test_altitude_with_barometric(self) -> None:
        result = match_transcript(
            "altitude nine zero zero barometric", rules=_FLIGHT_RULES
        )
        assert result.token == "set_altitude"
        assert result.slots == {
            "altitude_m": 900,
            "reference": "barometric",
        }

    def test_alt_still_fuzzy_repairs_onto_the_literal(self) -> None:
        """`[[BL-B129]]` D1 drops "alt" from the *grammar* (no longer a
        `WordSetElement` alternative) -- measured here: `_char_ratio("alt",
        "altitude") == 0.5454...`, clear of `LiteralElement`'s own
        `_WORD_REPAIR_FLOOR` (0.5), so a heard "alt" still repairs onto
        the literal "altitude" and the rule still matches. D1's actual
        mechanism is upstream of matching, not here: dropping "alt" from
        `rule_words()` (`RuleRegistry.anchor_words`/the whisper prompt
        bias, see `test_rule_words_omits_alt`) stops whisper from being
        biased toward hearing "alt" at all -- the bench problem was "hold
        alt" misheard as "hold out" wholesale, not this grammar accepting
        "alt" when correctly heard. This test exists so a future change
        to `_WORD_REPAIR_FLOOR` does not silently flip this without
        anyone noticing the repair, now pinned to the real character
        ratio rather than assumed."""
        result = match_transcript("alt three zero zero", rules=_FLIGHT_RULES)
        assert result.token == "set_altitude"
        assert result.slots == {"altitude_m": 300}

    def test_no_anchor_word_does_not_match(self) -> None:
        result = match_transcript("three zero zero", rules=_FLIGHT_RULES)
        assert result.token is None

    def test_anchor_with_nothing_numeric_after_it_does_not_match(self) -> None:
        result = match_transcript("altitude radar", rules=_FLIGHT_RULES)
        assert result.token is None

    def test_rule_words_omits_alt(self) -> None:
        """D1's actual mechanism (see `test_alt_still_fuzzy_repairs_onto_
        the_literal`'s own docstring): "alt" is gone from `set_altitude`'s
        pattern entirely, so `rule_words` -- what `server.py` feeds into
        the whisper prompt bias (D10) -- no longer carries it, and
        whisper is no longer biased toward hearing "alt" at all."""
        set_altitude = next(r for r in _FLIGHT_RULES if r.id == "set_altitude")
        assert "alt" not in rule_words(set_altitude)
        assert "altitude" in rule_words(set_altitude)


class TestAltitudeStep:
    """Differential pin against the deleted `parse_altitude_step`."""

    def test_climb(self) -> None:
        result = match_transcript("climb five zero", rules=_FLIGHT_RULES)
        assert result.token == "altitude_step"
        assert result.slots == {"direction": "climb", "amount_m": 50}

    def test_descend(self) -> None:
        result = match_transcript("descend one zero zero", rules=_FLIGHT_RULES)
        assert result.token == "altitude_step"
        assert result.slots == {"direction": "descend", "amount_m": 100}

    def test_no_verb_does_not_match(self) -> None:
        """ "ten four" has neither "climb"/"descend" (this rule's own
        verbs) nor "alt"/"altitude" (`set_altitude`'s), so neither rule
        matches -- unlike "altitude five zero," which is a genuinely
        valid `set_altitude` utterance now that both rules are active
        together (no collision: `_SET_ALTITUDE_VERBS`/
        `_ALTITUDE_STEP_VERBS` never overlapped in the deleted legacy
        code either)."""
        result = match_transcript("ten four", rules=_FLIGHT_RULES)
        assert result.token is None

    def test_verb_with_nothing_numeric_after_it_does_not_match(self) -> None:
        result = match_transcript("climb", rules=_FLIGHT_RULES)
        assert result.token is None


class TestPlainPhrases:
    def test_hold_altitude(self) -> None:
        """`[[BL-B129]]` D1: `hold_altitude`'s own "alt" is dropped the
        same way -- it is now a plain two-literal pattern with no slot
        at all. `MatchResult.slots` is `None` for an empty slots dict
        (`_match_rules`'s own `typed_slots or None`), not `{}` and not
        `{"verb": "altitude"}`."""
        result = match_transcript("hold altitude", rules=_FLIGHT_RULES)
        assert result.token == "hold_altitude"
        assert result.slots is None

    def test_hold_altitude_rule_words_omits_alt(self) -> None:
        hold_altitude = next(r for r in _FLIGHT_RULES if r.id == "hold_altitude")
        assert "alt" not in rule_words(hold_altitude)
        assert "altitude" in rule_words(hold_altitude)

    def test_level_off(self) -> None:
        """ "stop turn" is `level_off`'s own -- and only -- real wording
        (`config/rules/flight.lua`); "level off" resolves to the
        *different* command `level_flight` instead
        (`TestLevelFlight.test_level_off_phrasing_resolves_to_level_
        flight_not_level_off`). Corrected 2026-12-11
        (`plans/speech-rules/review-multi-pattern.md` Required Fix 3) --
        this fixture used to read `("level_off", "level off")`."""
        result = match_transcript("stop turn", rules=_FLIGHT_RULES)
        assert result.token == "level_off"


class TestHaveControls:
    def test_you_have_controls(self) -> None:
        result = match_transcript("you have controls", rules=_FLIGHT_RULES)
        assert result.token == "you_have_controls"

    def test_i_have_controls(self) -> None:
        result = match_transcript("i have controls", rules=_FLIGHT_RULES)
        assert result.token == "i_have_controls"


def test_hvrt_bare_words_still_resolve_with_the_rule_set_active() -> None:
    """The bare-word shortcut (`_HVRT_BARE_WORD_TOKENS`) runs before rule
    matching regardless of what is active -- confirmed here with the
    real flight rule set active too, not just absent."""
    assert match_transcript("left", rules=_FLIGHT_RULES).token == (
        "hvrt_translate_left"
    )
    assert match_transcript("hold", rules=_FLIGHT_RULES).token == "hvrt_hold"
    assert match_transcript("up", rules=_FLIGHT_RULES).token == "hvrt_step_up"


def test_free_speech_guard_sentences_still_resolve_to_nothing() -> None:
    """The whole flight rule set active, run against every free-speech
    guard sentence -- the same check `PUT /rules`'s own collision pass
    makes at load time, repeated here for direct visibility."""
    for sentence in FREE_SPEECH_GUARD:
        result = match_transcript(sentence, rules=_FLIGHT_RULES)
        assert result.token is None, sentence


def test_anchor_words_widen_to_include_the_new_rules() -> None:
    """`rule_anchor_words` picks up every rule's own first literal --
    `hold_altitude`'s is "hold" (a `LiteralElement`); rules starting with
    a slot/word-set (`turn_heading`, `speed_step`, `altitude_step`,
    `set_speed`) contribute no anchor word of their own, same as any
    other such rule (`CompiledRule.first_literal`'s own docstring)."""
    anchors = command_matcher.rule_anchor_words(_FLIGHT_RULES)
    assert "hold" in anchors
    assert "level" in anchors
