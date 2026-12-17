"""`[[BL-B168]]` -- which unit a target command selects (`plans/
bl-b168-target-selection/plan.md`, "Ranking key", Amendment 1). Pure: state
params over contact facts, no console state, no speech.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; targets are simulated mission units.

**Group first, then the unit inside it** (user, 2026-12-17: *"By defaulting
to most dangerous target in the group, by what player specified, it's most
probably the correct one."*). Groups and units are ranked by one key, in the
user's order (Q2, and *"put unknown above neutral"*):

1. **IFF** -- hostile, enemy, no verdict, neutral, friendly;
2. **danger** -- the widest engagement envelope Petrovich *believes* the unit
   has (`belief.threat.envelope_for`, the group readout's *"Danger, {type}"*
   rule); none = least dangerous;
3. **near** -- distance to the reference the pilot gave (his spoken range,
   a mark, or ownship).

A group takes its best member's IFF and danger and its nearest member's
distance. **When the top group is not also the nearest within the same IFF
rank, the pilot is asked** (Q6, user: *"which one? group 1, trucks, near.
group 2, ZSU, mid distance."*): at most three groups, most dangerous first,
the nearest always among them (Amendment 1, item 2 REVISED)."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

import tuning

#: How far from a mark a group may lie and still count for "<compass> of
#: mark N" -- larger reaches groups well past the mark. User, 2026-12-17:
#: *"up to 5 km (configurable)"*.
TARGET_MARK_RADIUS_M: float = tuning.real(
    "belief.target_choice.TARGET_MARK_RADIUS_M",
    5000.0,
    lo=500.0,
    hi=20000.0,
    status="agreed-guess",
)

#: How far off the pilot's spoken range ("2 km") a unit may be, as a
#: fraction of it -- 0.5 accepts 1-3 km for "2 km"; smaller answers "no
#: contact" more often. User, 2026-12-17 (U2): yes to +/-50 %.
TARGET_RANGE_TOLERANCE_FRAC: float = tuning.real(
    "belief.target_choice.TARGET_RANGE_TOLERANCE_FRAC",
    0.5,
    lo=0.1,
    hi=1.0,
    status="agreed-guess",
)

#: Lower is chosen first. `None` is "no verdict" (`belief.iff`: unknown is
#: never a value).
_IFF_ORDER: dict[str | None, int] = {
    "hostile": 0,
    "enemy": 1,
    None: 2,
    "neutral": 3,
    "friendly": 4,
}

#: The question offers at most this many groups (user: *"limit to three
#: options"*).
MAX_OPTIONS = 3


@dataclass(frozen=True)
class Candidate:
    """One unit that fits what the pilot said."""

    contact_id: str
    #: The group it belongs to (`Group.id`), or its own id when ungrouped.
    group_key: str
    iff_rank: int
    #: Believed engagement reach in metres; 0.0 when none is believed.
    danger_m: float
    #: Distance to the pilot's reference, metres.
    near_m: float


@dataclass(frozen=True)
class Selected:
    contact_id: str


@dataclass(frozen=True)
class Choice:
    """Ask the pilot: one representative unit per offered group, in the
    order they are numbered (1 first)."""

    contact_ids: tuple[str, ...]


@dataclass(frozen=True)
class PendingTargetChoice:
    """The open "Which one?" question: the offered units in number order.
    Replaced wholesale, never mutated."""

    contact_ids: tuple[str, ...]
    descriptor: str | None
    question_text: str
    #: When the question was raised -- `handle_command`'s tail attaches it
    #: to the spoken message only on that same dispatch (the confirm
    #: precedent, `[[BL-B157]]` D3).
    asked_sim: float
    expires_sim: float


def iff_rank(facts: Mapping[str, object]) -> int:
    """`_IFF_ORDER` position of a contact's believed side."""
    iff = facts.get("iff")
    if not isinstance(iff, Mapping):
        return _IFF_ORDER[None]
    verdict = iff.get("verdict")
    if verdict == "enemy" and iff.get("hostile") is True:
        return _IFF_ORDER["hostile"]
    if isinstance(verdict, str) and verdict in _IFF_ORDER:
        return _IFF_ORDER[verdict]
    return _IFF_ORDER[None]


def _unit_key(candidate: Candidate) -> tuple[int, float, float, str]:
    return (
        candidate.iff_rank,
        -candidate.danger_m,
        candidate.near_m,
        candidate.contact_id,
    )


@dataclass(frozen=True)
class _GroupView:
    key: str
    best: Candidate
    iff_rank: int
    danger_m: float
    near_m: float

    def rank(self) -> tuple[int, float, float, str]:
        return (self.iff_rank, -self.danger_m, self.near_m, self.key)


def _groups(candidates: Sequence[Candidate]) -> list[_GroupView]:
    by_group: dict[str, list[Candidate]] = {}
    for candidate in candidates:
        by_group.setdefault(candidate.group_key, []).append(candidate)
    views = []
    for key, members in by_group.items():
        best = min(members, key=_unit_key)
        views.append(
            _GroupView(
                key=key,
                best=best,
                iff_rank=min(m.iff_rank for m in members),
                danger_m=max(m.danger_m for m in members),
                near_m=min(m.near_m for m in members),
            )
        )
    views.sort(key=lambda view: view.rank())
    return views


def choose(candidates: Sequence[Candidate]) -> Selected | Choice | None:
    """The unit to select, the question to ask, or `None` when nothing fits."""
    if not candidates:
        return None
    groups = _groups(candidates)
    top = groups[0]
    tier = [g for g in groups if g.iff_rank == top.iff_rank]
    nearest = min(tier, key=lambda g: (g.near_m, g.key))
    if nearest.key == top.key:
        return Selected(top.best.contact_id)
    offered = tier[:MAX_OPTIONS]
    if nearest not in offered:
        offered = [*offered[: MAX_OPTIONS - 1], nearest]
    return Choice(tuple(g.best.contact_id for g in offered))


def candidates_from(
    facts_list: Sequence[Mapping[str, object]],
    group_key: Callable[[str], str],
    danger_m: Callable[[str], float],
    near_m: Callable[[Mapping[str, object]], float],
) -> list[Candidate]:
    """Build `Candidate`s from contact facts; the three callables keep this
    module free of the store and the threat table."""
    out: list[Candidate] = []
    for facts in facts_list:
        contact_id = facts.get("id")
        if not isinstance(contact_id, str):
            continue
        out.append(
            Candidate(
                contact_id=contact_id,
                group_key=group_key(contact_id),
                iff_rank=iff_rank(facts),
                danger_m=danger_m(contact_id),
                near_m=near_m(facts),
            )
        )
    return out
