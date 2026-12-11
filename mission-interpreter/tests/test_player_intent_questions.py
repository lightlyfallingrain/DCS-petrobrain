"""Unit tests for `player_intent.questions.detect_questions` -- one case
per detector rule (`plans/mi5-player-questions/plan.md`, Implementation
Plan stage 2), plus a no-questions case on a fully-resolved,
high-confidence understanding.

`plans/mi-briefing-reading/plan.md` Stage 5 replaced the separate
`purpose`/`task` confidence questions with one `narrative` question;
Stage 6 (U5) added the map-legend question, driven by `legend_candidates`
(computed by the caller from the raw mission's drawings, not part of
`MissionUnderstanding` itself -- see `schema.territory`).

Builds `MissionUnderstanding` instances directly rather than through the
full MI-1->MI-4 pipeline -- this stage is a pure function over the schema
shape, so it doesn't need `.miz`/world-model/Ollama fidelity (mirrors
`test_schema_understanding.py`'s bare-`EnrichedMission` edge-case
convention)."""

from __future__ import annotations

from player_intent.questions import colour_name, detect_questions
from schema.briefing_narrative import BriefingNarrative
from schema.tags import Tagged
from schema.territory import LegendColourCandidate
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


def _base_understanding(**overrides: object) -> MissionUnderstanding:
    fields: dict[str, object] = {
        "schema_version": 1,
        "theatre": _THEATRE,
        "ownship": _RESOLVED_OWNSHIP,
        "route": _EMPTY_ROUTE,
    }
    fields.update(overrides)
    return MissionUnderstanding(**fields)  # type: ignore[arg-type]


def test_unresolved_ownship_produces_a_question() -> None:
    unresolved_ownship: Tagged[Ownship | None] = Tagged(
        value=None,
        epistemic_status="UNKNOWN",
        basis=("found 2 Player/Client-skill units, expected exactly 1",),
    )
    understanding = _base_understanding(ownship=unresolved_ownship)

    questions = detect_questions(understanding)

    ownship_questions = [q for q in questions if q.id == "ownship"]
    assert len(ownship_questions) == 1
    question = ownship_questions[0]
    # `_build_ownship`'s UNKNOWN basis carries only a match count today, no
    # enumerable candidate ids/names -- falls back to free_text rather than
    # inventing choice options (see questions.py's docstring).
    assert question.kind == "free_text"
    assert question.options == ()
    assert question.text == "Which aircraft is yours?"


def test_low_confidence_narrative_produces_a_bool_question() -> None:
    narrative = Tagged(
        value=BriefingNarrative(
            mission_summary="Interdict enemy armor column",
            threat="",
            support=(),
            friendly_operations=(),
        ),
        epistemic_status="INFERENCE",
        basis=("synth:ollama",),
        confidence="low",
    )
    understanding = _base_understanding(narrative=narrative)

    questions = detect_questions(understanding)

    narrative_questions = [q for q in questions if q.id == "narrative"]
    assert len(narrative_questions) == 1
    question = narrative_questions[0]
    assert question.kind == "bool"
    assert "Interdict enemy armor column" in question.text


def test_narrative_still_none_produces_a_free_text_question() -> None:
    understanding = _base_understanding(narrative=None)

    questions = detect_questions(understanding)

    narrative_questions = [q for q in questions if q.id == "narrative"]
    assert len(narrative_questions) == 1
    assert narrative_questions[0].kind == "free_text"


def test_medium_or_high_confidence_narrative_produces_no_question() -> None:
    narrative = Tagged(
        value=BriefingNarrative(
            mission_summary="Interdict enemy armor column",
            threat="",
            support=(),
            friendly_operations=(),
        ),
        epistemic_status="INFERENCE",
        basis=("synth:ollama",),
        confidence="high",
    )
    understanding = _base_understanding(narrative=narrative)

    questions = detect_questions(understanding)

    assert not any(q.id == "narrative" for q in questions)


def test_fully_resolved_high_confidence_understanding_produces_no_questions() -> None:
    narrative = Tagged(
        value=BriefingNarrative(
            mission_summary="Interdict enemy armor column",
            threat="",
            support=(),
            friendly_operations=(),
        ),
        epistemic_status="INFERENCE",
        basis=("synth:ollama",),
        confidence="high",
    )
    understanding = _base_understanding(narrative=narrative)

    questions = detect_questions(understanding)

    assert questions == ()


def test_no_legend_candidates_produces_no_legend_question() -> None:
    understanding = _base_understanding()

    questions = detect_questions(understanding, ())

    assert not any(q.id.startswith("territory_legend:") for q in questions)


def test_one_legend_question_per_distinct_colour_with_nearest_label() -> None:
    candidates = (
        LegendColourCandidate(fill_color="0xff000028", nearest_label="Outpost-347"),
        LegendColourCandidate(fill_color="0x0080001e", nearest_label=None),
    )
    understanding = _base_understanding()

    questions = detect_questions(understanding, candidates)

    legend_questions = [q for q in questions if q.id.startswith("territory_legend:")]
    assert len(legend_questions) == 2
    by_id = {q.id: q for q in legend_questions}
    first = by_id["territory_legend:0xff000028"]
    assert first.kind == "free_text"
    assert first.text == "What does the red shaded area near 'Outpost-347' mean?"
    second = by_id["territory_legend:0x0080001e"]
    assert second.text == "What does the green shaded area mean?"


def test_legend_question_names_the_area_mgrs() -> None:
    """User, 2026-12-07: a label alone does not say where the area is --
    the question carries the area's own MGRS."""
    candidates = (
        LegendColourCandidate(
            fill_color="0x00000032",
            nearest_label="Military research base",
            mgrs="37S CA 32269 07977",
        ),
        LegendColourCandidate(
            fill_color="0xff000028", nearest_label=None, mgrs="37S CA 1 2"
        ),
    )

    questions = detect_questions(_base_understanding(), candidates)

    texts = [q.text for q in questions if q.id.startswith("territory_legend:")]
    assert texts == [
        (
            "What does the grey shaded area near 'Military research base' "
            "(37S CA 32269 07977) mean?"
        ),
        "What does the red shaded area at 37S CA 1 2 mean?",
    ]


def test_legend_colour_names_for_real_mission_colours() -> None:
    """The fill colours of a real Syria mission (2026-12-07): plain
    words, never the hex code the pilot cannot read."""
    assert colour_name("0x00000032") == "grey"
    assert colour_name("0x00800028") == "green"
    assert colour_name("0xffff0028") == "yellow"
    assert colour_name("0xff000028") == "red"
    assert colour_name("0xff00000f") == "red"
    assert colour_name("0x0000ff80") == "blue"
    assert colour_name("0xffffff65") == "white"
    assert colour_name("not-a-colour") == "not-a-colour"


class _FakeWorld:
    """Only the theatre: the area's MGRS is converted in-process by the
    shared `dcs_coords` library now, never asked of world-model (user,
    2026-12-11) -- any `describe_position` call is recorded as a failure."""

    def __init__(self, theatre: str) -> None:
        self.theatre = theatre
        self.calls: list[tuple[float, float]] = []

    def get_describe_position(self, x: float, z: float) -> dict[str, object]:
        self.calls.append((x, z))
        return {}


def test_with_mgrs_converts_the_area_anchor_locally() -> None:
    from player_intent.main import _with_mgrs

    world = _FakeWorld("Syria")
    candidate = LegendColourCandidate(
        fill_color="0x00000032", nearest_label=None, anchor=(100.0, 200.0)
    )

    result = _with_mgrs(candidate, world)  # type: ignore[arg-type]

    assert world.calls == []
    assert result.mgrs == "36S YD 64842 79431"


def test_with_mgrs_leaves_candidate_without_anchor_or_known_theatre() -> None:
    from player_intent.main import _with_mgrs

    no_anchor = LegendColourCandidate(fill_color="0x00000032", nearest_label=None)
    assert _with_mgrs(no_anchor, _FakeWorld("Syria")) is no_anchor  # type: ignore[arg-type]
    unknown_theatre = LegendColourCandidate(
        fill_color="0x00000032", nearest_label=None, anchor=(1.0, 2.0)
    )
    assert _with_mgrs(unknown_theatre, _FakeWorld("NoSuchTheatre")).mgrs is None  # type: ignore[arg-type]
