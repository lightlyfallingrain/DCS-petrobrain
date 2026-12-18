"""`[[BL-B174]]` step 4 on the body side (`plans/bl-b174-brain-template-pick/
plan.md` D2/D3/D7/D8): the pending pick and what a reply turns into.

audio-adapter offers candidate lines for a clip steps 1-3 could not place;
body-layer posts them to the brain, holds them here, and acts on the one the
model chose -- with the candidate's own token and the values step 1 read,
never anything the model wrote (user answer 2, 2026-12-18). A candidate
with an unheard value becomes BL-B166's "say again <part>" instead.

`crew_console.CrewConsole` owns when a pick starts, ends and is superseded
(the plan's Co-moving Fields table); this module only holds the state and
the pure decision, so the "when" stays in one place.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import tuning
from belief.voice_repair import Partial

#: How long Petrovich waits for the brain to pick which command a garbled clip was, before
#: he says "say again" instead. Longer acts on more garbled commands but leaves the pilot in
#: silence; the body loop's 1 s tick means a pick lands about 1 s after the clip either way.
#: User answer 4 (2026-12-18): *"acceptable. It is much faster that a say-again loop anyhow."*
#: Measured warm pick 0.05-0.26 s (`brain-layer/tools/template_pick_bench.py`, 2026-12-18).
TEMPLATE_PICK_TIMEOUT_S: float = tuning.real(
    "belief.template_pick.TEMPLATE_PICK_TIMEOUT_S",
    1.5,
    lo=0.5,
    hi=5.0,
    status="agreed-guess",
)

#: Wire bound: audio-adapter offers at most 8 (`template_pick.MAX_CANDIDATES`
#: there); a row with more is treated as malformed.
MAX_PICK_CANDIDATES = 16
#: Wire bound on one line (audio-adapter's lines are under 60 characters).
MAX_LINE_CHARS = 120

SlotValue = int | str | dict[str, object]


@dataclass(frozen=True)
class PickCandidate:
    """One offered line, validated (`body._parse_pick_candidates`)."""

    id: str
    line: str
    token: str
    slots: dict[str, SlotValue]
    partial: Partial | None = None


@dataclass(frozen=True)
class PickRequest:
    """What a clip brings to a pick: its words and the offered lines."""

    transcript: str
    confidence: float
    candidates: tuple[PickCandidate, ...]
    correlation_id: str | None = None
    ptt_release_wall: float | None = None


@dataclass(frozen=True)
class PendingPick:
    """The one pick in flight. Replaced wholesale; cleared by any newer
    transcript (`CrewConsole.handle_transcript`)."""

    request: PickRequest
    utterance_id: str
    started_sim: float

    @property
    def deadline_sim(self) -> float:
        return self.started_sim + TEMPLATE_PICK_TIMEOUT_S


PickOutcome = Literal["act", "ask", "none"]


def resolve_pick(
    pending: PendingPick, choice: str | None
) -> tuple[PickOutcome, PickCandidate | None]:
    """`choice` must be one of the ids this pick offered; anything else is
    no pick. A chosen line with an unheard value is an ask, not an act."""
    candidate = next((c for c in pending.request.candidates if c.id == choice), None)
    if candidate is None:
        return "none", None
    if candidate.partial is not None:
        return "ask", candidate
    return "act", candidate


def offered_on_wire(
    candidates: tuple[PickCandidate, ...],
) -> tuple[dict[str, object], ...]:
    """What the brain is sent: ids and lines only -- the model never sees a
    token or a value beyond the line's own words."""
    return tuple({"id": c.id, "line": c.line} for c in candidates)
