"""BL-B12 Stage 9 -- a believed enemy joins the exact-location looks
(`plans/bl-b12-iff/plan.md`; DCS World video game add-on, simulated units)."""

from __future__ import annotations

from test_callouts import _observation, _xz_for_clock

from belief.contacts import ContactStore
from belief.optic_policy import (
    EXACT_LOCATION_MIN_GAIN_M,
    LookTarget,
    _glass_can_improve,
    choose_glass_look,
)
from body import _look_targets
from perception.source import OwnshipState


def _identified(
    cid: str, *, gain: float, watched: bool = False, enemy: bool = False
) -> LookTarget:
    # Type level: nothing left to classify, so only the location clause
    # can admit it.
    return LookTarget(
        contact_id=cid,
        azimuth_deg=0.0,
        elevation_deg=0.0,
        range_m=2000.0,
        object_type="T-72",
        current_level="type",
        watched=watched,
        location_gain_m=gain,
        believed_enemy=enemy,
    )


def test_believed_enemy_is_admitted_for_an_exact_location_look() -> None:
    gain = EXACT_LOCATION_MIN_GAIN_M + 10.0
    assert not _glass_can_improve(_identified("C1", gain=gain))
    assert _glass_can_improve(_identified("C1", gain=gain, enemy=True))
    assert _glass_can_improve(_identified("C1", gain=gain, watched=True))
    # Below the gain floor a look would not tighten anything: not admitted.
    small = EXACT_LOCATION_MIN_GAIN_M - 1.0
    assert not _glass_can_improve(_identified("C1", gain=small, enemy=True))


def test_exact_location_stays_last_in_the_glass_order() -> None:
    enemy = _identified("C1", gain=EXACT_LOCATION_MIN_GAIN_M + 10.0, enemy=True)
    to_classify = LookTarget(
        contact_id="C2",
        azimuth_deg=0.0,
        elevation_deg=0.0,
        range_m=1000.0,
        object_type="T-72",
        current_level="presence",
    )
    assert choose_glass_look([enemy, to_classify]) is to_classify


def test_look_targets_carry_the_enemy_verdict_from_this_polls_facts() -> None:
    ox, oz = _xz_for_clock(2, 3000.0)
    store = ContactStore()
    store.ingest(
        [
            _observation(
                obs_id="OBS_1",
                t_sim=0.0,
                classification_raw="OP_TRUCK",
                classification_level=2,
                ownship_x=ox,
                ownship_z=oz,
            )
        ],
        now_sim=0.0,
    )
    store.tick(now_sim=0.0)
    (contact,) = store.contacts
    ownship = OwnshipState(
        t_sim=0.0, x=ox, z=oz, alt_m=100.0, alt_agl_m=100.0, heading_true_deg=0.0
    )
    assert not _look_targets(store, ownship)[0].believed_enemy
    for verdict, expected in (("enemy", True), ("friendly", False)):
        facts = {contact.id: {"verdict": verdict, "strength": "suspected"}}
        assert _look_targets(store, ownship, facts)[0].believed_enemy is expected
