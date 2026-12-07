"""Tests for `player_intent.console.PlayerIntentConsole` -- driven against
in-memory `io.StringIO` pairs, mirroring `body-layer/tests`' fixture-only,
no-live-dependency convention (`plans/mi5-player-questions/plan.md`,
Implementation Plan stage 3). Covers the bool/choice/free_text parse paths
and the re-prompt-once-then-give-up path for both `bool` and `choice`."""

from __future__ import annotations

import io
import threading

from player_intent.console import PlayerIntentConsole, _parse
from player_intent.questions import Question
from schema.tags import Tagged
from schema.understanding import MissionUnderstanding, Ownship

_RESOLVED_OWNSHIP: Tagged[Ownship | None] = Tagged(
    value=Ownship(aircraft="Mi-24P", flight="Visible Group", role=None),
    epistemic_status="FACT",
    basis=("miz:unit.skill",),
)
_EMPTY_ROUTE: Tagged[tuple[()]] = Tagged(
    value=(), epistemic_status="FACT", basis=("miz: group has no route",)
)
_THEATRE: Tagged[str] = Tagged(
    value="TestTheatre", epistemic_status="FACT", basis=("miz:mission.theatre",)
)
_RESOLVED_PURPOSE: Tagged[str] = Tagged(
    value="Interdict enemy armor column",
    epistemic_status="INFERENCE",
    basis=("synth:ollama",),
    confidence="high",
)
_RESOLVED_TASK: Tagged[str] = Tagged(
    value="Escort the convoy",
    epistemic_status="INFERENCE",
    basis=("synth:ollama",),
    confidence="high",
)


def _base_understanding(**overrides: object) -> MissionUnderstanding:
    # purpose/task default to resolved, high-confidence values so a test
    # exercising one detector rule doesn't accidentally also trip the
    # "purpose/task is None" free_text rule for the field it isn't testing.
    fields: dict[str, object] = {
        "schema_version": 1,
        "theatre": _THEATRE,
        "ownship": _RESOLVED_OWNSHIP,
        "route": _EMPTY_ROUTE,
        "purpose": _RESOLVED_PURPOSE,
        "task": _RESOLVED_TASK,
    }
    fields.update(overrides)
    return MissionUnderstanding(**fields)  # type: ignore[arg-type]


def _run(understanding: MissionUnderstanding, input_text: str) -> MissionUnderstanding:
    console = PlayerIntentConsole(input_=io.StringIO(input_text), output=io.StringIO())
    return console.run(understanding)


def test_no_questions_leaves_player_intent_empty() -> None:
    understanding = _base_understanding()

    result = _run(understanding, "")

    assert result.player_intent == ()


def test_free_text_question_skips_blank_and_whitespace_lines() -> None:
    """User, 2026-12-07: a blank or whitespace-only line is never an
    answer -- it is skipped and the read continues."""
    understanding = _base_understanding(purpose=None)

    result = _run(understanding, "\n   \n\t\nEscort the convoy\n")

    assert len(result.player_intent) == 1
    tagged = result.player_intent[0]
    assert tagged.epistemic_status == "FACT"
    assert tagged.basis == ("player:console",)
    assert tagged.value.question_id == "purpose"
    assert tagged.value.question_kind == "free_text"
    assert tagged.value.parsed == "Escort the convoy"


def test_only_blank_lines_then_eof_yields_no_answer() -> None:
    understanding = _base_understanding(purpose=None)

    result = _run(understanding, "\n  \n")

    assert result.player_intent == ()


def test_blank_lines_do_not_burn_a_bool_questions_reprompt() -> None:
    """The 2026-12-07 case: two stray Enters used to fail both attempts
    and record `""`; now they are skipped and the real answer lands."""
    purpose = Tagged(
        value="Interdict armor",
        epistemic_status="INFERENCE",
        basis=("synth:ollama",),
        confidence="low",
    )
    understanding = _base_understanding(purpose=purpose)
    output = io.StringIO()
    console = PlayerIntentConsole(input_=io.StringIO("\n\nyes\n"), output=output)

    result = console.run(understanding)

    assert result.player_intent[0].value.parsed is True
    assert "Sorry" not in output.getvalue()


def test_discard_pending_runs_once_before_each_question() -> None:
    purpose = Tagged(
        value="Interdict armor",
        epistemic_status="INFERENCE",
        basis=("synth:ollama",),
        confidence="low",
    )
    understanding = _base_understanding(purpose=purpose, task=None)
    calls: list[int] = []
    console = PlayerIntentConsole(
        input_=io.StringIO("maybe\nyes\nEscort the convoy\n"),
        output=io.StringIO(),
        discard_pending=lambda: calls.append(1),
    )

    result = console.run(understanding)

    # Two questions; the bool's re-prompt does not discard again.
    assert len(calls) == 2
    assert len(result.player_intent) == 2


def test_free_text_question_accepts_verbatim_text() -> None:
    understanding = _base_understanding(purpose=None)

    result = _run(understanding, "Escort the convoy to the FARP.\n")

    tagged = result.player_intent[0]
    assert tagged.value.parsed == "Escort the convoy to the FARP."


def test_bool_question_parses_yes_variants() -> None:
    purpose = Tagged(
        value="Interdict armor",
        epistemic_status="INFERENCE",
        basis=("synth:ollama",),
        confidence="low",
    )
    understanding = _base_understanding(purpose=purpose)

    result = _run(understanding, "YES\n")

    tagged = result.player_intent[0]
    assert tagged.value.question_kind == "bool"
    assert tagged.value.parsed is True


def test_bool_question_parses_no_variants() -> None:
    purpose = Tagged(
        value="Interdict armor",
        epistemic_status="INFERENCE",
        basis=("synth:ollama",),
        confidence="low",
    )
    understanding = _base_understanding(purpose=purpose)

    result = _run(understanding, "0\n")

    tagged = result.player_intent[0]
    assert tagged.value.parsed is False


def test_bool_question_reprompts_once_then_gives_up_as_free_text() -> None:
    purpose = Tagged(
        value="Interdict armor",
        epistemic_status="INFERENCE",
        basis=("synth:ollama",),
        confidence="low",
    )
    understanding = _base_understanding(purpose=purpose)

    result = _run(understanding, "maybe\nunclear\n")

    tagged = result.player_intent[0]
    # question_kind still reflects what was actually asked (bool) even
    # though the give-up value is the raw unparsed string.
    assert tagged.value.question_kind == "bool"
    assert tagged.value.parsed == "unclear"


def test_bool_question_succeeds_on_second_attempt() -> None:
    purpose = Tagged(
        value="Interdict armor",
        epistemic_status="INFERENCE",
        basis=("synth:ollama",),
        confidence="low",
    )
    understanding = _base_understanding(purpose=purpose)

    result = _run(understanding, "maybe\nyes\n")

    tagged = result.player_intent[0]
    assert tagged.value.question_kind == "bool"
    assert tagged.value.parsed is True


def test_choice_question_parses_1_based_index() -> None:
    # Today's ownship question falls back to free_text (no enumerable
    # candidates in basis -- see test_player_intent_questions.py), so
    # exercise the choice-parsing path directly with a hand-built
    # Question instead of driving it through detect_questions.
    question = Question(
        id="ownship", text="Which aircraft is yours?", kind="choice", options=("A", "B")
    )
    assert _parse(question, "2") == "B"
    assert _parse(question, "b") == "B"
    assert _parse(question, "nonsense") is None


def test_choice_question_reprompts_once_then_gives_up_as_free_text() -> None:
    question = Question(
        id="ownship", text="Which aircraft is yours?", kind="choice", options=("A", "B")
    )
    console = PlayerIntentConsole(
        input_=io.StringIO("nonsense\nstill-nonsense\n"), output=io.StringIO()
    )
    answer = console._ask(question, None)

    assert answer is not None
    assert answer.epistemic_status == "FACT"
    assert answer.basis == ("player:console",)
    assert answer.value.question_kind == "choice"
    assert answer.value.parsed == "still-nonsense"


def test_multiple_questions_are_asked_in_order() -> None:
    purpose = Tagged(
        value="Interdict armor",
        epistemic_status="INFERENCE",
        basis=("synth:ollama",),
        confidence="low",
    )
    understanding = _base_understanding(purpose=purpose, task=None)

    result = _run(understanding, "yes\nEscort the convoy\n")

    assert len(result.player_intent) == 2
    ids = [tagged.value.question_id for tagged in result.player_intent]
    assert ids == ["purpose", "task"]
    assert result.player_intent[0].value.parsed is True
    assert result.player_intent[1].value.parsed == "Escort the convoy"


def test_true_eof_on_a_free_text_question_yields_no_answer_not_an_empty_fact() -> None:
    """BL-15 Stage 2's fix: before, the first `readline()` at true EOF
    returned raw `""`, which `_parse` accepted immediately as a valid
    (empty) `free_text` answer -- recorded as a confirmed `FACT`. `""`
    (zero bytes) is what `io.StringIO("")` gives on every `readline()`
    call, unlike a blank interactive line (`"\\n"`, which is now skipped,
    see the blank-line tests above)."""
    understanding = _base_understanding(purpose=None)

    result = _run(understanding, "")

    assert result.player_intent == ()


def test_true_eof_mid_session_stops_asking_further_questions() -> None:
    purpose = Tagged(
        value="Interdict armor",
        epistemic_status="INFERENCE",
        basis=("synth:ollama",),
        confidence="low",
    )
    understanding = _base_understanding(purpose=purpose, task=None)

    # One real answer, then EOF -- the second question ("task") must be
    # left unanswered, not recorded with an empty value.
    result = _run(understanding, "yes\n")

    assert len(result.player_intent) == 1
    assert result.player_intent[0].value.question_id == "purpose"


def test_stop_event_set_before_the_first_question_yields_no_answers() -> None:
    understanding = _base_understanding(purpose=None)
    console = PlayerIntentConsole(
        input_=io.StringIO("Escort the convoy\n"), output=io.StringIO()
    )
    stop_event = threading.Event()
    stop_event.set()

    result = console.run(understanding, stop_event)

    assert result.player_intent == ()


def test_stop_event_set_mid_session_leaves_the_rest_unanswered() -> None:
    purpose = Tagged(
        value="Interdict armor",
        epistemic_status="INFERENCE",
        basis=("synth:ollama",),
        confidence="low",
    )
    understanding = _base_understanding(purpose=purpose, task=None)
    console = PlayerIntentConsole(
        input_=io.StringIO("yes\nEscort the convoy\n"), output=io.StringIO()
    )
    stop_event = threading.Event()

    def on_question_count(count: int) -> None:
        # Fires once, before the first question -- set the stop signal
        # right then, as if a `finish-without-answers` arrived the
        # instant this run started.
        stop_event.set()

    result = console.run(understanding, stop_event, on_question_count)

    assert result.player_intent == ()


def test_on_question_count_reports_zero_when_nothing_is_ambiguous() -> None:
    understanding = _base_understanding()  # purpose/task both resolved, high-confidence
    console = PlayerIntentConsole(input_=io.StringIO(""), output=io.StringIO())
    counts: list[int] = []

    console.run(understanding, on_question_count=counts.append)

    assert counts == [0]


def test_on_question_count_reports_the_real_pending_count() -> None:
    purpose = Tagged(
        value="Interdict armor",
        epistemic_status="INFERENCE",
        basis=("synth:ollama",),
        confidence="low",
    )
    understanding = _base_understanding(purpose=purpose, task=None)
    console = PlayerIntentConsole(
        input_=io.StringIO("yes\nEscort the convoy\n"), output=io.StringIO()
    )
    counts: list[int] = []

    console.run(understanding, on_question_count=counts.append)

    assert counts == [2]
