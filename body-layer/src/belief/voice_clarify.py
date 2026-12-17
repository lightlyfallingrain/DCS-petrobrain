"""`[[BL-B171]]` -- "which one?" when a garbled short command fits two
different commands equally (`plans/bl-b171-short-fuzzy/plan.md`
Amendment 1, item 4). Pure: no console state, no I/O.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; Petrovich is a simulated crew member.

User, 2026-12-17 (U2): *"not confirm, but clarification request, which one?
In "have controls" case just "say again"."* `audio-adapter` sends the tied
commands as `MatchResult.alternatives`, each with the word that tells it
from the others; Petrovich asks *"Scan or report?"* and the pilot's one-word
reply picks. `CrewConsole` holds the question (`PendingClarification`) and
decides *when*; this module holds the choice."""

from __future__ import annotations

import difflib
import re
from collections.abc import Sequence
from dataclasses import dataclass

import tuning

#: How closely a word in the pilot's reply must match one of the offered
#: words ("scan" / "report") to pick it -- lower accepts a mis-heard reply
#: more readily, but risks picking from an unrelated word. First cut: the
#: adapter's own repair floor for a reply (`REPAIR_WORD_FLOOR`, 0.75).
CLARIFY_WORD_FLOOR: float = tuning.real(
    "belief.voice_clarify.CLARIFY_WORD_FLOOR",
    0.75,
    lo=0.5,
    hi=1.0,
    status="uncalibrated",
)

#: The matching steps the adapter names in `MatchResult.match_step`.
MATCH_STEPS: frozenset[str] = frozenset({"exact", "likely", "sound"})

#: Offered words that make a "which one?" meaningless: "I" in a reply is
#: ambiguous about whose seat. Today only "i/you have controls" (user,
#: 2026-12-17: *"the only use of you/I in Petrobrain commands"*).
PRONOUN_WORDS: frozenset[str] = frozenset({"i", "you"})

#: At most this many alternatives are asked about.
MAX_ALTERNATIVES = 3


@dataclass(frozen=True)
class Alternative:
    """One `MatchResult.alternatives` entry, validated."""

    token: str
    slots: dict[str, int | str]
    word: str


@dataclass(frozen=True)
class PendingClarification:
    """An open "Scan or report?" question. Replaced wholesale."""

    alternatives: tuple[Alternative, ...]
    ask_text: str
    expires_sim: float


def is_pronoun_tie(alternatives: Sequence[Alternative]) -> bool:
    return any(alt.word in PRONOUN_WORDS for alt in alternatives)


def render_clarify_ask(alternatives: Sequence[Alternative]) -> str:
    """ "Scan or report?" -- the offered words, in the order given."""
    words = [alt.word for alt in alternatives]
    text = ", ".join(words[:-1]) + " or " + words[-1] if len(words) > 1 else words[0]
    return text[0].upper() + text[1:] + "?"


def choose_alternative(
    pending: PendingClarification, transcript: str, token: str | None = None
) -> Alternative | None:
    """The one alternative whose word the reply contains, or `None` when
    none or more than one is heard. A reply of several words that is itself
    another command ("scan right" while asked "Scan or report?") is that
    command, not an answer: only a one-word reply, or one matched to an
    offered command, answers."""
    heard = re.findall(r"[a-z']+", transcript.lower())
    offered = {alt.token for alt in pending.alternatives}
    if token is not None and token not in offered and len(heard) > 1:
        return None
    picked = [
        alt
        for alt in pending.alternatives
        if any(
            difflib.SequenceMatcher(None, word, alt.word).ratio() >= CLARIFY_WORD_FLOOR
            for word in heard
        )
    ]
    return picked[0] if len(picked) == 1 else None
