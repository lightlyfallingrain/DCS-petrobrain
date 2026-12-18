"""`handle_player_utterance` -- the one body->brain entry point (`plans/
body-layer/plan.md` §3.5), plus a `BrainClient` protocol and two stand-in
implementations, since no real brain exists yet.

**Critically, the brain is never started from raw transcript text** (§3.5) --
`handle_player_utterance` hands the brain the transcript plus everything
`belief.utterance.parse_utterance` already extracted (`utterance.parse`), so
the brain disambiguates a partly-understood utterance rather than parsing
from scratch. This module does not decide *what* to escalate (that is
`belief.crew_console`'s job, per §2.1's three-way parse outcome); it only
builds and delivers the payload once a caller has already decided escalation
is needed.

**`situational_header` is a documented stand-in, not the final shape**
(plan Risks: "`situational_header` shape is underspecified" -- §3.5
references "the D2 header, same as any other turn," but D2 (§4) is a design
discussion, not a data-model entry, and no code builds that header yet).
`{contact_counts, our_position}` is the minimal pair the plan's own fallback
language names; `our_position` is present only when an `EnrichmentContext`
is supplied (absent-not-null, `belief.tools`' own convention) since a bare
`ContactStore` has no ownship state of its own to report. `estimated_units`
(`plans/group-contact-model/plan.md` Stage 4b, Sec 6) is unconditional,
unlike `our_position` -- unit count needs no ownship data, only
`belief.tools._estimated_units_lower_bound(store)` -- and `contact_counts`
keeps its existing bare-int shape (`len(store.contacts)`) rather than being
reshaped into a dict, matching `get_situation`'s identical reasoning.

**`NullBrainClient`/`DebugPrintBrainClient`.** §3.5: "If the brain does
nothing within a timeout, body says nothing -- it does not invent a fallback
utterance. Silence is honest; a guessed response is not." Since there is no
brain yet, every escalation "times out" immediately under `NullBrainClient`
-- this is the honest behaviour for "no brain built yet," not a gap.
`DebugPrintBrainClient` additionally prints the payload labelled
`"[escalated - no brain yet]"` for session visibility while testing this
milestone; it still produces no spoken output, and is a debug aid, not the
default a live SRS session would use once a real brain exists.

**`poll_replies` (`plans/brain-layer/plan.md` D2) is this protocol's first
outbound-reply method.** §3.5's `handle` was already fire-and-forget
(`-> None`); this is the other half the plan's user constraint ("Brain
cannot be synchronous... it cannot block anything") requires -- a real
brain (`belief.brain_client.BrainLayerClient`, BR-1) answers
asynchronously into its own queue, and `poll_replies()` is how
`belief.crew_console.CrewConsole.drain_brain` drains it once per poll,
alongside `drain_events`/`_poll_transcripts`. Both
stand-ins below return `[]` -- their documented "does nothing" behaviour is
unchanged by this addition."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Literal, Protocol, TextIO

from belief.contacts import ContactStore
from belief.enrichment import EnrichmentContext
from belief.tools import _estimated_units_lower_bound
from belief.utterance import PartialParse, PlayerUtterance

#: `plans/brain-layer/plan.md` D5/D10/D11's closed reply vocabulary,
#: minus `SAYAGAIN` (retired by D11's 2026-09-25 revision -- see
#: `belief.brain_reply`'s eventual D10 validator, Stage 2; Stage 1's wire
#: shape is already the four-form set the validator will enforce).
#:
#: **`plans/brain-tool-calls/plan.md` D1/D7 widens this with three more
#: kinds**, for the tool-loop (`mode="addressed"`) seam only: `tool_call`
#: (a round's call, `BrainReply.tool`/`.args`), `answer` (a template final,
#: `.form`/`.refs`/`.because`), `command` (a Stage-3 hook final, `.token`/
#: `.target`/`.slots`/`.because` -- parsed and D3-validated now, always
#: degraded to `unable` until Stage 3 builds `BRAIN_COMMANDS`). `pick`/
#: `confirm` stay exactly as they were for the BR-1 decider's own replies
#: -- nothing in BR-2 removes them.
BrainReplyKind = Literal[
    "pick", "ask", "confirm", "unable", "tool_call", "answer", "command", "template"
]


@dataclass(frozen=True, slots=True)
class BrainReply:
    """One decided reply, as `belief.brain_client.BrainLayerClient.
    poll_replies` returns it -- a structured decoding of whatever JSON
    `GET /replies/poll` (`brain-layer/src/server.py`) handed back, not raw
    model text (that text-vs-structure distinction is `brain-layer/src/
    decider.py`'s own docstring's point: the "one line drawn from a closed
    vocabulary" constraint is about what a *model* internally produces,
    Stage 2's concern, not this wire's shape).

    `utterance_id` is what `belief.crew_console.CrewConsole.
    _handle_brain_reply` uses to look up the `belief.utterance.
    PartialParse` that was escalated (so `kind == "pick"`/`"ask"` know
    *what* to act on -- `belief.tools.find_contact`'s original candidate
    list, or the intent to re-run once a single id resolves). `t_sim` is
    the original escalation's own `EscalationPayload.t_sim`, carried back
    unchanged -- `plans/brain-layer/plan.md` D4's staleness check
    (`now_sim - t_sim > BRAIN_REPLY_MAX_AGE_S`) reads it directly, "the
    question's age for free" rather than a separately-tracked clock.

    Only the fields `kind` actually uses are populated by a real decider;
    the others default to `None` and are simply ignored by
    `_handle_brain_reply`'s branch for a different `kind`.

    **`plans/brain-tool-calls/plan.md` D1/D2/D7's additional fields**, for
    the three new kinds: `tool`/`args` (`tool_call`), `form`/`refs`
    (`answer`), `target`/`slots` (`command`). `because` (already present
    for `pick`) is reused by `answer`/`command` for D3's ambiguity-evidence
    rule -- one field, same meaning, across both wire generations."""

    utterance_id: str
    kind: BrainReplyKind
    t_sim: float | None = None
    contact_id: str | None = None
    because: str | None = None
    token: str | None = None
    reason: str | None = None
    tool: str | None = None
    args: dict[str, object] | None = None
    form: str | None = None
    refs: tuple[str, ...] | None = None
    target: str | None = None
    slots: dict[str, object] | None = None
    #: `[[BL-B174]]` -- a `template` reply's chosen candidate id, `None`
    #: when the model chose none.
    choice: str | None = None


@dataclass(frozen=True, slots=True)
class EscalationPayload:
    """§3.5's `handle_player_utterance` payload shape, trimmed to what this
    milestone can actually populate (see module docstring on
    `situational_header`).

    **`plans/brain-tool-calls/plan.md` D1 adds `mode`/`round`/`steps`/
    `tools`/`commands`.** `mode="unaddressed"` (the default) keeps every
    existing BR-1 caller's payload byte-for-byte unchanged in shape;
    `mode="addressed"` is what `CrewConsole._start_brain_turn`/
    `_post_tool_continuation` build for the tool-loop seam -- `round`/
    `steps` carry this turn's own call/observation record forward each
    continuation POST (brain-layer is stateless across rounds, D1), and
    `tools`/`commands` are the JSON-schema-subset tool/command lists
    (`belief.tool_api.BRAIN_TOOL_SPECS`, `()` until Stage 3) the model may
    use this turn."""

    utterance_id: str
    transcript: str
    transcript_confidence: float
    t_sim: float
    partial_parse: PartialParse
    situational_header: dict[str, object]
    awaiting_reply_to: str | None = None
    mode: Literal["addressed", "unaddressed", "template_pick"] = "unaddressed"
    round: int = 0
    steps: tuple[dict[str, object], ...] = ()
    tools: tuple[dict[str, object], ...] = ()
    commands: tuple[dict[str, object], ...] = ()
    #: `[[BL-B174]]` -- `mode="template_pick"` only: `{"id", "line"}` per
    #: offered command line (`belief.template_pick.offered_on_wire`).
    candidates: tuple[dict[str, object], ...] = ()


class BrainClient(Protocol):
    """§3.5's two-method shape for a later `ask_player` round trip --
    `awaiting_reply_id` lets a future caller know whether the brain is mid-
    question and the *next* utterance should be matched back to it. Neither
    stand-in implementation below ever returns non-`None` from it, since
    neither ever asks anything."""

    def handle(self, payload: EscalationPayload) -> None: ...

    def awaiting_reply_id(self) -> str | None: ...

    def poll_replies(self) -> list[BrainReply]: ...

    def available(self) -> bool: ...


class NullBrainClient:
    """See module docstring. Does nothing -- the honest "no brain yet"
    behaviour, not a gap."""

    def handle(self, payload: EscalationPayload) -> None:
        return None

    def awaiting_reply_id(self) -> str | None:
        return None

    def poll_replies(self) -> list[BrainReply]:
        return []

    def available(self) -> bool:
        """`plans/brain-tool-calls/plan.md` D4 -- always unavailable:
        there is no brain behind this client at all, so an addressed
        utterance should hear "Unable, no brain." immediately rather than
        wait out a turn budget for a reply that will never come."""
        return False


@dataclass
class DebugPrintBrainClient:
    """See module docstring. Prints the payload for session visibility;
    still produces no spoken output."""

    stream: TextIO = field(default_factory=lambda: sys.stderr)

    def handle(self, payload: EscalationPayload) -> None:
        print(f"[escalated - no brain yet] {payload}", file=self.stream)

    def awaiting_reply_id(self) -> str | None:
        return None

    def poll_replies(self) -> list[BrainReply]:
        return []

    def available(self) -> bool:
        """See `NullBrainClient.available`'s own docstring -- same
        always-unavailable posture, this stand-in never has a real brain
        behind it either."""
        return False


def _situational_header(
    store: ContactStore,
    enrichment: EnrichmentContext | None,
    recent_contacts: tuple[tuple[str, str], ...] = (),
) -> dict[str, object]:
    """`plans/brain-tool-calls/plan.md` D4's "header refs" -- `belief.
    crew_console.CrewConsole._header_contact_refs`'s already-resolved
    `(handle, text)` pairs, serialised as `{"id", "summary"}` dicts under
    `"recent_contacts"`. Omitted entirely when empty (the overwhelming
    common case, a turn with nothing recently mentioned), matching
    `"our_position"`'s own absent-not-null convention just below."""
    header: dict[str, object] = {
        "contact_counts": len(store.contacts),
        "estimated_units": _estimated_units_lower_bound(store),
    }
    if enrichment is not None:
        header["our_position"] = {
            "x": enrichment.ownship.x,
            "z": enrichment.ownship.z,
        }
    if recent_contacts:
        header["recent_contacts"] = [
            {"id": handle, "summary": text} for handle, text in recent_contacts
        ]
    return header


def handle_player_utterance(
    store: ContactStore,
    utterance: PlayerUtterance,
    brain_client: BrainClient,
    enrichment: EnrichmentContext | None = None,
    *,
    mode: Literal["addressed", "unaddressed"] = "unaddressed",
    tools: tuple[dict[str, object], ...] = (),
    commands: tuple[dict[str, object], ...] = (),
    round: int = 0,
    steps: tuple[dict[str, object], ...] = (),
    recent_contacts: tuple[tuple[str, str], ...] = (),
) -> None:
    """The one body->brain entry point (§3.5). Builds the escalation payload
    from `utterance` (its `parse: belief.utterance.PartialParse` is what the
    brain actually reasons from, never the bare transcript alone -- see
    module docstring) and hands it to `brain_client`. Callers decide *when*
    to escalate; this function only delivers.

    **`plans/brain-tool-calls/plan.md` D1's new keyword-only parameters**:
    every BR-1 call site keeps working unchanged (`mode="unaddressed"`,
    everything else empty); `CrewConsole`'s tool-loop turn is the one
    caller that passes `mode="addressed"` plus a non-empty `tools`, and
    passes a growing `round`/`steps` on each continuation POST for the
    same `utterance.id`. `recent_contacts` (Stage 3, D4) is `CrewConsole.
    _header_contact_refs`'s own `(handle, text)` pairs -- `belief.
    crew_console.BrainTurn.header_refs`'s shape -- which `_situational_
    header` serialises into `{"id", "summary"}` dicts on the wire,
    unchanged across a turn's own rounds (`CrewConsole._post_tool_
    continuation`'s own docstring)."""
    payload = EscalationPayload(
        utterance_id=utterance.id,
        transcript=utterance.transcript,
        transcript_confidence=utterance.transcript_confidence,
        t_sim=utterance.t_sim,
        partial_parse=utterance.parse,
        situational_header=_situational_header(store, enrichment, recent_contacts),
        awaiting_reply_to=None,
        mode=mode,
        round=round,
        steps=steps,
        tools=tools,
        commands=commands,
    )
    brain_client.handle(payload)
