"""The deliberate look on new contacts (`[[BL-B186]]`). DCS World video
game add-on; the contacts are simulated mission units.

User's rule: when Petrovich sees contacts he first says *"Contacts, 2
o'clock, looking"*, pauses his scan and keeps the binoculars on that area
until the group is resolved, then reports it whole -- never line by line.

- **State**: `MappingLook`, at most one, owned by
  `belief.callouts.CalloutScheduler` (it decides what has been said).
- **What it covers**: `covered_contact_ids` -- the anchor contact and, once
  it belongs to a `belief.groups.Group`, every current member. Contacts
  that join the group while the look runs are covered too.
- **When it ends**: `look_resolved` -- nothing covered is left worth a
  binocular look (`belief.optic_policy.deliberate_look_pending`, supplied
  by the poll loop), every covered contact is lost, or `LOOK_CAP_S` passed.

Pure state and queries; the scheduler speaks and the optic policy looks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

import tuning
from belief.decay import certainty_of

if TYPE_CHECKING:
    from belief.contacts import ContactStore

#: User's choice (BL-B186 U1): if the look never resolves, he reports what
#: he has after this long. `lo` is one binocular look (`belief.optic_policy.
#: MAX_LOOK_S`, 6 s); `hi` caps how long the scan may stay paused.
LOOK_CAP_S: Final[float] = tuning.real(
    "belief.mapping_look.LOOK_CAP_S",
    15.0,
    lo=6.0,
    hi=30.0,
    status="judgement",
)


@dataclass(frozen=True, slots=True)
class MappingLook:
    """One open deliberate look, from its "looking" line to its report."""

    anchor_contact_id: str
    opened_sim: float


def covered_contact_ids(
    store: ContactStore, look: MappingLook, now_sim: float
) -> frozenset[str]:
    """The live (not `lost`) contacts the look covers: the anchor, or its
    group's current members once it has one."""
    group = store.group_for_contact(look.anchor_contact_id)
    candidates = (
        group.member_contact_ids | {look.anchor_contact_id}
        if group is not None
        else frozenset({look.anchor_contact_id})
    )
    covered: set[str] = set()
    for contact_id in candidates:
        contact = store.contact(contact_id)
        if contact is not None and certainty_of(contact, now_sim) != "lost":
            covered.add(contact_id)
    return frozenset(covered)


def look_resolved(
    look: MappingLook,
    covered: frozenset[str],
    pending: frozenset[str] | None,
    now_sim: float,
) -> bool:
    """Whether the look is over. `pending` is what the optics have not
    finished with; `None` means the caller has no optics (replay, tests,
    a console without perception), and the look ends at once."""
    if not covered or now_sim - look.opened_sim >= LOOK_CAP_S:
        return True
    return pending is None or not (covered & pending)
