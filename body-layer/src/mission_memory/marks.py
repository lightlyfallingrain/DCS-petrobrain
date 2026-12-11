"""The commanded-mark path -- plan Decision 6, Stage 3; widened to five
forms by `plans/set-mark/plan.md` Stage 4 (two legacy + "mark current
position" as a fourth phrasing of the same rule, + from-mark/bearing/
distance, + snail).

Reachable by voice and by the brain tool only -- no new F10 radio-menu
entry (BL-10 carries an explicit instruction not to re-expand the F10
tree, and this module does not get to quietly overrule it).

Imports `belief` (Decision 1's one allowed direction). Calls
`store.MissionMemory.append`, never constructing `Entry` directly
(`tests/test_mission_memory_store.py`'s
`test_admission_and_marks_never_construct_entry_directly` enforces this).

**Position building is deliberately not shared with `admission.
_build_entry_position`.** That helper is keyed on a `Contact` (it reuses
`EnrichmentContext.cache.get_or_compute`'s per-contact cache and
terrain-aware lookup); a mark's subject is sometimes ownship itself, or an
already-computed offset/snail point, neither of which has a `Contact`.
The small amount of position-building logic duplicated here
(`dcs_to_wgs84`, a landmark from `semantic_facts_for`) is accepted rather
than forced into one shape no call site here actually wants -- see
`_mark_position`'s own docstring."""

from __future__ import annotations

from belief.contacts import ContactStore
from belief.enrichment import EnrichmentContext, semantic_facts_for
from dcs_coords import dcs_to_wgs84
from mission_memory.entries import (
    Entry,
    EntryPosition,
    MarkAnchor,
    MarkPayload,
    PhaseInfo,
)
from mission_memory.store import MissionMemory
from perception.geometry import GeoPosition

#: A mark's own position confidence for `semantic_facts_for`'s nearness
#: weighting -- always `1.0`. Unlike a contact's believed position, a mark
#: is set *now*, from a source (ownship telemetry, the selected target's
#: current fused belief, or an already-computed offset/snail point) with
#: no separate staleness to discount; `semantic_facts_for`'s
#: `position_conf` parameter exists to fold in a *stale look's*
#: uncertainty, which does not apply here.
_MARK_POSITION_CONFIDENCE = 1.0


def _mark_position(
    x: float,
    z: float,
    uncertainty_m: float,
    now_sim: float,
    theatre: str | None,
    enrichment: EnrichmentContext | None,
) -> EntryPosition:
    """D1 (`plans/set-mark/plan.md`): **every mark is `(x, z)` only --
    `y` is always `None`**, for every mark kind, not only "mark current
    position" -- the user's own blanket answer (2026-12-11, verbatim):
    "Marks are x,y [sic: x,z], not z[y]. No altitude." `lat`/`lon` from
    the believed `x`/`z` only, `None` for an unregistered theatre
    (caught, never raised). `landmark` from `enrichment.
    semantic_facts_for`'s own near-fact radius, `None` when no
    `EnrichmentContext` is wired or nothing is in range (Decision 9) --
    same posture as `admission._build_entry_position`, without that
    function's per-contact cache (see module docstring).

    `alt_m=0.0` passed into `GeoPosition` below is a dummy, never a
    disguised altitude: `semantic_facts_for`'s one call
    (`describe_position`) reads only `x`/`z`, never elevation."""
    lat: float | None = None
    lon: float | None = None
    if theatre is not None:
        try:
            lat, lon = dcs_to_wgs84(theatre, x, z)
        except ValueError:
            lat, lon = None, None

    landmark: str | None = None
    if enrichment is not None:
        facts = semantic_facts_for(
            enrichment.conn,
            enrichment.theatre,
            GeoPosition(x=x, z=z, alt_m=0.0),
            _MARK_POSITION_CONFIDENCE,
        )
        if facts:
            landmark = facts[0].text

    return EntryPosition(
        x=x,
        z=z,
        y=None,
        uncertainty_m=uncertainty_m,
        as_of_sim=now_sim,
        lat=lat,
        lon=lon,
        landmark=landmark,
    )


def _write_mark(
    memory: MissionMemory,
    x: float,
    z: float,
    uncertainty_m: float,
    now_sim: float,
    *,
    theatre: str | None,
    phase: PhaseInfo | None,
    enrichment: EnrichmentContext | None,
    label: str | None,
    anchor: MarkAnchor,
    belief_ref: str | None,
) -> Entry:
    """The one write every mark kind shares once its `(x, z)` is already
    resolved -- Stage 4's own instruction: "the same function serves
    both the live-poll path and the new from-mark/snail paths without
    re-deriving position twice." Never called directly from outside this
    module; each public `mark_*` function below is the one call site for
    its own `anchor`."""
    pos = _mark_position(x, z, uncertainty_m, now_sim, theatre, enrichment)
    return memory.append(
        kind="mark",
        provenance="commanded",
        t_sim=now_sim,
        phase=phase,
        pos=pos,
        seen=None,
        belief_ref=belief_ref,
        strikes=None,
        payload=MarkPayload(index=0, label=label, anchor=anchor),
    )


def mark_here(
    memory: MissionMemory,
    x: float,
    z: float,
    now_sim: float,
    *,
    theatre: str | None = None,
    phase: PhaseInfo | None = None,
    enrichment: EnrichmentContext | None = None,
    label: str | None = None,
) -> Entry:
    """Mark ownship's `(x, z)` -- already resolved by the caller (Stage
    3: the live sample, or `body.ownship_at_or_before`'s PTT-release-
    adjacent sample). Always succeeds -- there is no missing-input case
    for "where are we right now" the way there is for `mark_target`."""
    return _write_mark(
        memory,
        x,
        z,
        0.0,
        now_sim,
        theatre=theatre,
        phase=phase,
        enrichment=enrichment,
        label=label,
        anchor="ownship",
        belief_ref=None,
    )


def mark_target(
    memory: MissionMemory,
    contacts: ContactStore,
    contact_id: str,
    now_sim: float,
    *,
    theatre: str | None = None,
    phase: PhaseInfo | None = None,
    enrichment: EnrichmentContext | None = None,
    label: str | None = None,
) -> Entry | None:
    """Mark the currently selected target's believed position. Returns
    `None` for an unknown `contact_id` -- the caller
    (`rules.actions`'s `mark.target()` wrapper, via `body.py`'s
    `MarkActionOps.target` closure) is expected to have already resolved
    "the selected target" via `_active_attack_target_task`; this is the
    second, defensive check, matching every other target-keyed command's
    "unknown id" convention (`tools.describe_contact`'s own docstring:
    "callers must not invent a contact for an unknown id"). Takes
    `contact_id` rather than a raw `(x, z)` (unlike `mark_here`/
    `mark_offset`/`mark_snail` below) because it still needs the live
    `Contact` for `uncertainty_m` (`position.radius_m()`) and
    `belief_ref` -- `contact.last_alt_m` is simply never read any more
    (D1)."""
    contact = contacts.contact(contact_id)
    if contact is None:
        return None
    return _write_mark(
        memory,
        contact.position.x,
        contact.position.z,
        contact.position.radius_m(),
        now_sim,
        theatre=theatre,
        phase=phase,
        enrichment=enrichment,
        label=label,
        anchor="target",
        belief_ref=contact_id,
    )


def mark_offset(
    memory: MissionMemory,
    x: float,
    z: float,
    now_sim: float,
    *,
    theatre: str | None = None,
    phase: PhaseInfo | None = None,
    enrichment: EnrichmentContext | None = None,
    label: str | None = None,
) -> Entry:
    """Mark an origin-mark bearing/distance offset point (D4) -- `(x, z)`
    already computed by `mark_geometry.offset_from_mark`; this is the
    write half only, exactly mirroring `mark_here`'s own shape."""
    return _write_mark(
        memory,
        x,
        z,
        0.0,
        now_sim,
        theatre=theatre,
        phase=phase,
        enrichment=enrichment,
        label=label,
        anchor="offset",
        belief_ref=None,
    )


def mark_snail(
    memory: MissionMemory,
    x: float,
    z: float,
    now_sim: float,
    *,
    theatre: str | None = None,
    phase: PhaseInfo | None = None,
    enrichment: EnrichmentContext | None = None,
    label: str | None = None,
) -> Entry:
    """Mark a snail reference's cell centre (D7) -- `(x, z)` already
    computed by `mark_geometry.resolve_snail`; the write half only."""
    return _write_mark(
        memory,
        x,
        z,
        0.0,
        now_sim,
        theatre=theatre,
        phase=phase,
        enrichment=enrichment,
        label=label,
        anchor="snail",
        belief_ref=None,
    )
