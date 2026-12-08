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
this shape.

**`comms`/`ndbs` (`plans/mi-brief-prose/plan.md` Stage 6) are two more
free-text sections, same shape and posture as `support`/
`friendly_operations`** -- a genuine gap the plan's own Stage 6 JSON
sketch names (`"comms, ... ndbs (from author text, own block)"`) without
an Affected-Modules entry to build them from: the pilot brief's mock
(explore notes, mock 9) shows a comms plan and an NDB list that exist
only as free prose inside the mission's own briefing/task text (who
controls, which frequency, which beacon) -- there is no structured
`.miz` field for either, so this is squarely MI-4's existing "model
reformats already-given prose into fixed sections" job, extended by two
sections rather than a second mechanism. **Optional, defaulting to `()`**
(`synth.synthesize._parse_narrative_value`) so an existing stored
reading/test fixture built before this addition still parses -- the
model is not required to produce them, only invited to."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BriefingNarrative:
    """`support`/`friendly_operations`/`comms`/`ndbs` are lifted, not
    cross-checked against `CrewAvailableMission`'s own-side groups (U3,
    this pass) -- pure prose reformatting of the task text, same posture
    the plan's own Risks section names."""

    mission_summary: str
    threat: str
    support: tuple[str, ...]
    friendly_operations: tuple[str, ...]
    comms: tuple[str, ...] = ()
    ndbs: tuple[str, ...] = ()
