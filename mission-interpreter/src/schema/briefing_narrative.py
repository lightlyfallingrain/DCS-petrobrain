"""`BriefingNarrative`: the model's reformatting of the pilot's own-side
briefing prose into the pilot's brief's fixed narrative sections.

The model never invents a number, a unit, or a position here -- it only
turns already-given prose (the situation text plus the player's own
side's task text, `synth.prompts`' own side resolution) into these
sections. `bullseye_name` does **not** live here (it is code-read and
world-model-named in `schema.briefing_facts`) -- see that module's
docstring.

One `Tagged[BriefingNarrative]` wraps the whole object (`schema.
understanding.MissionUnderstanding.narrative`) -- a single epistemic tag
for the object as a whole, since no consumer needs per-field granularity
on this shape.

**`comms`/`ndbs` are two more free-text sections, same shape and posture
as `support`/`friendly_operations`**: a mission's comms plan and NDB list
exist only as free prose inside its own briefing/task text (who controls,
which frequency, which beacon) -- there is no structured `.miz` field for
either, so this is the same "model reformats already-given prose into
fixed sections" job, not a second mechanism. **Optional, defaulting to
`()`** (`synth.synthesize._parse_narrative_value`) so an older stored
reading/test fixture still parses -- the model is not required to produce
them, only invited to."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BriefingNarrative:
    """`support`/`friendly_operations`/`comms`/`ndbs` are lifted, not
    cross-checked against `CrewAvailableMission`'s own-side groups -- pure
    prose reformatting of the task text."""

    mission_summary: str
    threat: str
    support: tuple[str, ...]
    friendly_operations: tuple[str, ...]
    comms: tuple[str, ...] = ()
    ndbs: tuple[str, ...] = ()
