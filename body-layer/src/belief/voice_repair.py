"""`[[BL-B166]]` -- voice command repair (`plans/bl-b166-command-repair/
plan.md`, Stage 3). Pure: no console state, no I/O.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; Petrovich is a simulated crew member.

When a long command is heard with one part missing, Petrovich keeps what he
heard, asks for the missing part (*"mark snail charlie uniform, say again
rest"*), and fills it from the pilot's reply instead of answering "Say
again?" to a fresh, equally mis-heard retry (user, 2026-12-17: *"the
important part is the one he missed the first time"*).

`audio-adapter` stays stateless: for every transcript it reports a
`Partial` (what a half-heard command kept and lacks) and every
`Continuation` (each way the words could be part of a long command). This
module holds the *choice*: given what Petrovich asked for, which reading of
the reply fills it, and what the merged command is. `CrewConsole` holds the
state (`PendingRepair`) and decides *when* (the "actions vs when" shaping
rule, root `CLAUDE.md`)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import tuning

#: How long a half-heard long command stays open after the pilot has heard
#: Petrovich ask for the missing part -- longer gives more time to answer,
#: shorter frees the next command sooner. User, 2026-12-17: *"keep up to 10
#: s (configurable)"*, counted *"from the time I hear 'say again'"*.
REPAIR_HOLD_S: float = tuning.real(
    "belief.voice_repair.REPAIR_HOLD_S", 10.0, lo=3.0, hi=30.0, status="agreed-guess"
)

#: Slack added to the estimated end of Petrovich's ask before the hold
#: window starts -- covers the speech-length estimate being short, which
#: happens when `SPEECH_RATE_WPS` is faster than the voice really speaks.
#: User: *"If not known exactly, estimate it and add extra buffer"*; 1.5 s
#: is a first cut, the speech rate itself being uncalibrated.
REPAIR_HEARD_BUFFER_S: float = tuning.real(
    "belief.voice_repair.REPAIR_HEARD_BUFFER_S",
    1.5,
    lo=0.0,
    hi=5.0,
    status="uncalibrated",
)

#: How many times Petrovich asks for the same missing part before giving up
#: with a plain "Say again?" -- more keeps a noisy exchange going, fewer
#: drops it sooner. User, 2026-12-17 (U2): *"3 is too many. max 2. ... this
#: kind of multiple say-again must be rare."*
REPAIR_MAX_ASKS: int = tuning.whole(
    "belief.voice_repair.REPAIR_MAX_ASKS", 2, lo=1, hi=4, status="agreed-guess"
)

#: Commands never held, guessed or repaired: their failure stays a plain
#: "Say again?" (user, 2026-12-17: *"We could set a set of commands that
#: cannot be guessed"*, list *"a good starting point"*; target selection
#: *"keep in never-guess for now"*). None is holdable today; checked anyway
#: so `[[BL-B168]]`'s target forms inherit it.
NEVER_GUESS_TOKENS: frozenset[str] = frozenset(
    {
        "i_have_controls",
        "you_have_controls",
        "engage",
        "disengage",
        "launch",
        "weapons_armed",
        "weapons_safe",
        "cbtm_break",
        "cbtm_break_away",
        "select_target",
        "drop_target",
    }
)

SlotScalar = int | str

LeadKind = Literal["word", "letter", "number", "digits", "metres"]
_LEAD_KINDS: frozenset[str] = frozenset(
    {"word", "letter", "number", "digits", "metres"}
)

#: The IRSA alphabet, letter -> word, for reading a held letter back.
_IRSA: dict[str, str] = {
    "A": "alpha",
    "B": "bravo",
    "C": "charlie",
    "D": "delta",
    "E": "echo",
    "F": "foxtrot",
    "G": "golf",
    "H": "hotel",
    "I": "india",
    "J": "juliett",
    "K": "kilo",
    "L": "lima",
    "M": "mike",
    "N": "november",
    "O": "oscar",
    "P": "papa",
    "Q": "quebec",
    "R": "romeo",
    "S": "sierra",
    "T": "tango",
    "U": "uniform",
    "V": "victor",
    "W": "whiskey",
    "X": "x-ray",
    "Y": "yankee",
    "Z": "zulu",
}


@dataclass(frozen=True)
class LeadItem:
    """One readback item from the adapter: a fixed word, or a held value
    tagged with how to say it."""

    kind: LeadKind
    text: str


@dataclass(frozen=True)
class Partial:
    """`MatchResult.partial`, validated (`body._parse_partial`)."""

    rule: str
    holdable: bool
    missing: tuple[str, ...]
    held: dict[str, SlotScalar]
    label: str
    lead: tuple[LeadItem, ...]
    garbled: tuple[str, ...]


@dataclass(frozen=True)
class Continuation:
    """One `MatchResult.continuations` entry, validated."""

    rule: str
    slots: dict[str, SlotScalar]
    covers: tuple[str, ...]
    ratio: float


@dataclass(frozen=True)
class PendingRepair:
    """A long command Petrovich is holding while he waits for its missing
    part. Replaced wholesale, never mutated."""

    rule: str
    held: dict[str, SlotScalar]
    #: Still missing, in pattern order; the first is what was asked for.
    missing: tuple[str, ...]
    label: str
    lead: tuple[LeadItem, ...]
    ask_text: str
    asks: int
    expires_sim: float


@dataclass(frozen=True)
class Merged:
    """A reply merged into the held command."""

    slots: dict[str, SlotScalar]
    missing: tuple[str, ...]
    ratio: float


AMBIGUOUS: Literal["ambiguous"] = "ambiguous"


def choose_continuation(
    pending: PendingRepair, continuations: tuple[Continuation, ...]
) -> Merged | Literal["ambiguous"] | None:
    """The one reading of a reply that fills what was asked for.

    A reading counts only if it is part of the held command and **covers
    the asked part** -- so "five three one" after "say again rest" fills
    the snail digits, never the origin index of some other command. The
    reply's values replace the held ones whole (user: *"here all the
    numbers need to be repeated"*); values after the reply's end stay.
    Two readings that would merge differently -> `AMBIGUOUS` (re-ask,
    never pick). `None` when no reading fits."""
    if not pending.missing:
        return None
    asked = pending.missing[0]
    results: dict[tuple[tuple[str, SlotScalar], ...], Merged] = {}
    for continuation in continuations:
        if continuation.rule != pending.rule or asked not in continuation.covers:
            continue
        slots = {**pending.held, **continuation.slots}
        missing = tuple(
            name for name in pending.missing if name not in continuation.covers
        )
        key = tuple(sorted(slots.items(), key=lambda kv: kv[0]))
        previous = results.get(key)
        if previous is None or continuation.ratio > previous.ratio:
            results[key] = Merged(
                slots=slots, missing=missing, ratio=continuation.ratio
            )
    if not results:
        return None
    if len(results) > 1:
        return AMBIGUOUS
    return next(iter(results.values()))


def merge_attempts(pending: PendingRepair, again: Partial) -> PendingRepair:
    """The same command half-heard a second time: keep the newer values,
    fill from the older where the newer missed (round 2: *"merge two
    attempts"*). Missing = what neither attempt heard."""
    held = {**pending.held, **again.held}
    missing = tuple(name for name in again.missing if name not in held)
    if not missing or missing[0] == again.missing[0]:
        label = again.label
    else:
        label = spoken_name(missing[0])
    return PendingRepair(
        rule=pending.rule,
        held=held,
        missing=missing,
        label=label,
        lead=again.lead,
        ask_text=pending.ask_text,
        asks=pending.asks,
        expires_sim=pending.expires_sim,
    )


def spoken_name(slot_name: str) -> str:
    """A value's name as Petrovich says it ("bearing_deg" -> "bearing")."""
    for suffix in ("_deg", "_m", "_index"):
        slot_name = slot_name.removesuffix(suffix)
    return slot_name.replace("_", " ")


def _say_number(text: str) -> str:
    return " ".join(text)


def _say_lead_item(item: LeadItem) -> str:
    if item.kind == "letter":
        return _IRSA.get(item.text.upper(), item.text)
    if item.kind == "number":
        return _say_number(item.text)
    if item.kind == "digits":
        return " ".join(ch for ch in item.text if ch.isdigit())
    if item.kind == "metres":
        metres = int(item.text)
        if metres % 1000 == 0:
            return f"{_say_number(str(metres // 1000))} kilometres"
        return f"{_say_number(item.text)} metres"
    return item.text


def render_repair_ask(lead: tuple[LeadItem, ...], label: str, holdable: bool) -> str:
    """ "Mark snail charlie uniform, say again rest." for a held command;
    "Say again heading." for a short one (Q5: the part named, the pilot
    repeats the whole short command)."""
    if not holdable or not lead:
        return f"Say again {label}."
    said = " ".join(_say_lead_item(item) for item in lead)
    said = said[:1].upper() + said[1:]
    return f"{said}, say again {label}."


def is_lead_kind(value: str) -> bool:
    return value in _LEAD_KINDS
