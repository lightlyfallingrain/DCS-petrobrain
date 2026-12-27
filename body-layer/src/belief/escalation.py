"""`handle_player_utterance` -- the one body->brain entry point, plus a
`BrainClient` protocol and two stand-in implementations for running
without a brain.

**Critically, the brain is never started from raw transcript text** --
`handle_player_utterance` hands the brain the transcript plus everything
`belief.utterance.parse_utterance` already extracted (`utterance.parse`), so
the brain disambiguates a partly-understood utterance rather than parsing
from scratch. This module does not decide *what* to escalate (that is
`belief.crew_console`'s job, per the three-way parse outcome); it only
builds and delivers the payload once a caller has already decided escalation
is needed.

**`situational_header` is a documented stand-in, not the final shape**
(its shape is underspecified). `{contact_counts, our_position}` is the
minimal pair; `our_position` is present only when an `EnrichmentContext`
is supplied (absent-not-null, `belief.tools`' own convention) since a bare
`ContactStore` has no ownship state of its own to report. `estimated_units`
is unconditional,
unlike `our_position` -- unit count needs no ownship data, only
`belief.tools._estimated_units_lower_bound(store)` -- and `contact_counts`
keeps its existing bare-int shape (`len(store.contacts)`) rather than being
reshaped into a dict, matching `get_situation`'s identical reasoning.

**`NullBrainClient`/`DebugPrintBrainClient`.** If the brain does nothing
within a timeout, body says nothing -- it does not invent a fallback
utterance. Silence is honest; a guessed response is not. With no brain,
every escalation "times out" immediately under `NullBrainClient` -- the
honest behaviour, not a gap. `DebugPrintBrainClient` additionally prints
the payload labelled `"[escalated - no brain yet]"` for session visibility
while testing; it still produces no spoken output, and is a debug aid, not
the default a live session uses with a real brain.

**`poll_replies` is this protocol's outbound-reply method.** `handle` is
fire-and-forget (`-> None`); the brain must never be synchronous or block
anything (user's rule) -- a real brain (`belief.brain_client.
BrainLayerClient`) answers
asynchronously into its own queue, and `poll_replies()` is how
`belief.crew_console.CrewConsole.drain_brain` drains it once per poll,
alongside `drain_events`/`_poll_transcripts`. Both stand-ins below return
`[]`."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from typing import Literal, Protocol, TextIO

from belief.contacts import ContactStore
from belief.enrichment import EnrichmentContext
from belief.tools import _estimated_units_lower_bound
from belief.utterance import PartialParse, PlayerUtterance

#: The closed reply vocabulary (no `SAYAGAIN` form).
#:
#: **Three more kinds serve the tool-loop (`mode="addressed"`) seam only**:
#: `tool_call` (a round's call, `BrainReply.tool`/`.args`), `answer` (a
#: template final, `.form`/`.refs`/`.because`), `command` (a hook final,
#: `.token`/`.target`/`.slots`/`.because`, validated against the brain
#: catalogue, `belief.brain_commands`), `say` (free words with `[REF]`
#: markers, `.text`, plan D8). `pick`/`confirm` serve the unaddressed decider's
#: replies.
BrainReplyKind = Literal[
    "pick",
    "ask",
    "confirm",
    "unable",
    "tool_call",
    "answer",
    "command",
    "template",
    "say",
]


@dataclass(frozen=True, slots=True)
class BrainReply:
    """One decided reply, as `belief.brain_client.BrainLayerClient.
    poll_replies` returns it -- a structured decoding of whatever JSON
    `GET /replies/poll` (`brain-layer/src/server.py`) handed back, not raw
    model text (that text-vs-structure distinction is `brain-layer/src/
    decider.py`'s own docstring's point: the "one line drawn from a closed
    vocabulary" constraint is about what a *model* internally produces,
    not this wire's shape).

    `utterance_id` is what `belief.crew_console.CrewConsole.
    _handle_brain_reply` uses to look up the `belief.utterance.
    PartialParse` that was escalated (so `kind == "pick"`/`"ask"` know
    *what* to act on -- `belief.tools.find_contact`'s original candidate
    list, or the intent to re-run once a single id resolves). `t_sim` is
    the original escalation's own `EscalationPayload.t_sim`, carried back
    unchanged -- the staleness check
    (`now_sim - t_sim > BRAIN_REPLY_MAX_AGE_S`) reads it directly, "the
    question's age for free" rather than a separately-tracked clock.

    Only the fields `kind` actually uses are populated by a real decider;
    the others default to `None` and are simply ignored by
    `_handle_brain_reply`'s branch for a different `kind`.

    **Tool-loop fields**: `tool`/`args` (`tool_call`), `form`/`refs`
    (`answer`), `target`/`slots` (`command`). `because` (also used by
    `pick`) is reused by `answer`/`command` for the ambiguity-evidence
    rule -- one field, same meaning, across both seams."""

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
    #: A `template` reply's chosen candidate id, `None`
    #: when the model chose none.
    choice: str | None = None
    #: A `say` final's words with `[REF]` markers (plan D8).
    text: str | None = None


@dataclass(frozen=True, slots=True)
class EscalationPayload:
    """`handle_player_utterance`'s payload shape, trimmed to what body can
    actually populate (see module docstring on `situational_header`).

    **`mode`/`round`/`steps`/`tools`/`commands`.** `mode="unaddressed"`
    (the default) is the unaddressed decider's payload; `mode="addressed"`
    is what `CrewConsole._start_brain_turn`/
    `_post_tool_continuation` build for the tool-loop seam -- `round`/
    `steps` carry this turn's own call/observation record forward each
    continuation POST (brain-layer is stateless across rounds), and
    `tools`/`commands` are the JSON-schema-subset tool/command lists
    (`belief.tool_api.BRAIN_TOOL_SPECS`) the model may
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
    #: `mode="template_pick"` only: `{"id", "line"}` per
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
        """Always unavailable:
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
    """The "header refs" -- `belief.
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
    """The one body->brain entry point. Builds the escalation payload
    from `utterance` (its `parse: belief.utterance.PartialParse` is what the
    brain actually reasons from, never the bare transcript alone -- see
    module docstring) and hands it to `brain_client`. Callers decide *when*
    to escalate; this function only delivers.

    **Keyword-only parameters**: the unaddressed path passes
    `mode="unaddressed"` with everything else empty; `CrewConsole`'s
    tool-loop turn is the one caller that passes `mode="addressed"` plus a
    non-empty `tools`, and passes a growing `round`/`steps` on each
    continuation POST for the same `utterance.id`. `recent_contacts` is `CrewConsole.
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
