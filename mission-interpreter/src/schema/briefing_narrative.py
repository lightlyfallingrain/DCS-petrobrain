"""`BriefingNarrative`: the model's reformatting of the pilot's own-side
briefing prose into the pilot's brief's fixed narrative sections --
`plans/mi-briefing-reading/plan.md` Stage 5.

Replaces the free `purpose`/`task` fields MI-4 originally produced (and
the `known_threats` channel removed by this plan's Stage 1). The model
never invents a number, a unit, or a position here -- it only turns
already-given prose (the situation text plus the player's own side's
task text, `synth.prompts`' own side resolution) into these four
sections. `bullseye_name` does **not** live here (amended 2026-12-07,
moved to `schema.briefing_facts`, code-read and world-model-named) --
see that module's docstring.

One `Tagged[BriefingNarrative]` wraps the whole object (`schema.
understanding.MissionUnderstanding.narrative`) -- a single epistemic tag
for the object as a whole, matching the retired `purpose`/`task`
single-tag precedent, since no consumer needs per-field granularity on
this shape."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BriefingNarrative:
    """`support`/`friendly_operations` are lifted, not cross-checked
    against `CrewAvailableMission`'s own-side groups (U3, this pass) --
    pure prose reformatting of the task text, same posture the plan's own
    Risks section names."""

    mission_summary: str
    threat: str
    support: tuple[str, ...]
    friendly_operations: tuple[str, ...]
