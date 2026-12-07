"""`detect_questions`: MI-5's deterministic ambiguity detector
(`plans/mi5-player-questions/plan.md`, Implementation Plan stage 2).

Grounded in what MI-3/MI-4 actually produce today
(`Tagged.epistemic_status == "UNKNOWN"`, `Tagged.confidence == "low"`,
`narrative` left `None`) -- not the concept doc's three worked examples,
which depend on schema fields (`task.type`, `protected_element`, a
masking-terrain marker) that don't exist yet on `MissionUnderstanding`
(see the plan's Decision 1, resolved).

`plans/mi-briefing-reading/plan.md` Stage 5 replaced the separate
`purpose`/`task` confidence questions with one `narrative` question (the
schema change that retired those two fields). Stage 6 (U5) adds the
map-legend question, one per distinct visible, non-zero-fill-alpha
drawing colour in scope -- replacing the "is that a real threat?"
question Stage 1 removed; `legend_candidates` carries that scope's
already-computed colours/nearest-labels in (`schema.territory.
candidate_legend_colours`, computed by the caller from `RawMission`
directly, since drawings are not part of `MissionUnderstanding` at all).

Otherwise a pure function: reads `understanding`/`legend_candidates`
only, no model, no world-model call, no I/O -- the cheapest stage of
this plan to test.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from schema.territory import LEGEND_QUESTION_ID_PREFIX, LegendColourCandidate
from schema.understanding import MissionUnderstanding


@dataclass(frozen=True, slots=True)
class Question:
    """One detected ambiguity to surface to the player. `options` is only
    populated for `kind="choice"` (1-based index answers are matched
    against it by `console.py`)."""

    id: str
    text: str
    kind: Literal["free_text", "bool", "choice"]
    options: tuple[str, ...] = field(default=())


def detect_questions(
    understanding: MissionUnderstanding,
    legend_candidates: tuple[LegendColourCandidate, ...] = (),
) -> tuple[Question, ...]:
    questions: list[Question] = []

    ownship_question = _detect_ownship_question(understanding)
    if ownship_question is not None:
        questions.append(ownship_question)

    questions.extend(_detect_narrative_question(understanding))
    questions.extend(_detect_legend_questions(legend_candidates))

    return tuple(questions)


def _detect_ownship_question(understanding: MissionUnderstanding) -> Question | None:
    if understanding.ownship.epistemic_status != "UNKNOWN":
        return None

    candidates = _ownship_candidates(understanding)
    if candidates:
        return Question(
            id="ownship",
            text="Which aircraft is yours?",
            kind="choice",
            options=candidates,
        )
    # `_build_ownship`'s UNKNOWN basis today is only a match count (e.g.
    # "found 2 Player/Client-skill units, expected exactly 1") -- no
    # enumerable candidate ids/names to build real `choice` options from.
    # Fall back to free_text for this one question only, per the plan's
    # Decision 3 / Implementation Plan stage 2 note, rather than inventing
    # unit data that isn't there. See the plan's stage 5 refinement note:
    # revisiting this requires `_build_ownship` itself to start recording
    # candidate ids/names.
    return Question(id="ownship", text="Which aircraft is yours?", kind="free_text")


def _ownship_candidates(understanding: MissionUnderstanding) -> tuple[str, ...]:
    """Placeholder extraction point for enumerable ownship candidates, once
    `_build_ownship` records them on `basis` -- always empty today (see
    `_detect_ownship_question`'s docstring)."""
    return ()


def _detect_narrative_question(
    understanding: MissionUnderstanding,
) -> tuple[Question, ...]:
    """One question about the whole `BriefingNarrative` -- it is tagged
    once, as a whole (`schema.briefing_narrative`'s own docstring), so
    there is one question here, not a `purpose`/`task` pair."""
    tagged = understanding.narrative

    if tagged is None:
        return (
            Question(
                id="narrative",
                text="What is the mission's purpose and ownship's task?",
                kind="free_text",
            ),
        )

    if tagged.confidence == "low":
        return (
            Question(
                id="narrative",
                text=(
                    "Petrovich's best guess at the mission is: "
                    f"'{tagged.value.mission_summary}'. Is that right?"
                ),
                kind="bool",
            ),
        )

    return ()


def _detect_legend_questions(
    legend_candidates: tuple[LegendColourCandidate, ...],
) -> tuple[Question, ...]:
    """One `free_text` question per distinct, in-scope, non-zero-fill-
    alpha drawing colour -- `legend_candidates` is already scoped/
    deduplicated by the caller (`schema.territory.
    candidate_legend_colours`). No question at all when `legend_candidates`
    is empty (no visible, non-transparent-filled drawings in scope)."""
    questions: list[Question] = []
    for candidate in legend_candidates:
        near = f" near '{candidate.nearest_label}'" if candidate.nearest_label else ""
        if candidate.mgrs:
            near = f"{near} ({candidate.mgrs})" if near else f" at {candidate.mgrs}"
        questions.append(
            Question(
                id=f"{LEGEND_QUESTION_ID_PREFIX}{candidate.fill_color}",
                text=(
                    f"What does the {colour_name(candidate.fill_color)} shaded "
                    f"area{near} mean?"
                ),
                kind="free_text",
            )
        )
    return tuple(questions)


#: Basic colour names the pilot would use looking at the F10 map, by
#: RGB. Black is "grey": a drawing's fill is always see-through on the
#: map, and see-through black reads as grey shading.
_COLOUR_NAMES: tuple[tuple[str, tuple[int, int, int]], ...] = (
    ("red", (255, 0, 0)),
    ("red", (128, 0, 0)),
    ("green", (0, 128, 0)),
    ("green", (0, 255, 0)),
    ("blue", (0, 0, 255)),
    ("blue", (0, 0, 128)),
    ("light blue", (0, 255, 255)),
    ("yellow", (255, 255, 0)),
    ("orange", (255, 165, 0)),
    ("purple", (128, 0, 128)),
    ("pink", (255, 0, 255)),
    ("brown", (139, 69, 19)),
    ("white", (255, 255, 255)),
    ("grey", (128, 128, 128)),
    ("grey", (0, 0, 0)),
)


def colour_name(colour: str) -> str:
    """A DCS drawing colour (`"0xRRGGBBAA"`) as the plain colour word a
    pilot would use -- the nearest `_COLOUR_NAMES` entry by RGB distance;
    opacity is ignored. The raw string itself when it does not parse.
    User, 2026-12-07: a hex code in the legend question meant nothing
    ("I cannot know what "0x00000032" means here"); wording is just
    "<colour> shaded area" and near what."""
    text = colour[2:] if colour.lower().startswith("0x") else colour
    if len(text) != 8:
        return colour
    try:
        r, g, b = (int(text[i : i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return colour
    return min(
        _COLOUR_NAMES,
        key=lambda entry: sum((c - e) ** 2 for c, e in zip((r, g, b), entry[1])),
    )[0]
