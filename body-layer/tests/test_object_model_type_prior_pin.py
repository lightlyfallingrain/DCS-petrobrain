"""Cross-subproject drift check for mission-interpreter's `type_prior.py`
identification-category copy (`plans/mi-briefing-reading/review-
stages1-4.md`, required fix 1).

`type_prior.py`'s own `_TYPE_TO_OP_CLASS` is a hand-maintained copy of
`perception.object_model.profile_for`'s result for a fixed set of real
DCS unit-type strings (module independence -- mission-interpreter does
not import body-layer). The two tables used to be pinned against *each
other* inside mission-interpreter's own test file alone, which is not a
drift guard: both "sides" of that comparison lived in the same file,
maintained by the same hand, so a real drift in either table could not
fail it.

**The fix, mirroring `mission-interpreter/tests/test_miz_mission_key.py`'s
own precedent for its shared hex constant**: one anchor table, computed
once by running `profile_for` directly against each string below
(checked 2026-12-07) and copied verbatim into *both*
`mission-interpreter/tests/test_filter_type_prior.py`
(`_PINNED_TYPE_TO_OP_CLASS`) and this file. Neither subproject imports
the other's test or source for this comparison -- each side asserts its
own real implementation against the same externally-fixed literal, so a
future change to either side's table that isn't mirrored in the other
now fails *that side's own* test, not silently. Keep both literal tuples
identical.
"""

from __future__ import annotations

from perception.object_model import DEFAULT_OP_CLASS, profile_for

#: Must stay identical to mission-interpreter's
#: `tests/test_filter_type_prior.py::_PINNED_TYPE_TO_OP_CLASS` -- see this
#: module's own docstring.
_PINNED_TYPE_TO_OP_CLASS: tuple[tuple[str, str], ...] = (
    ("T-55", "OP_ARMORED"),
    ("T-72B", "OP_ARMORED"),
    ("BMP-2", "OP_ARMORED"),
    ("BMD-1", "OP_ARMORED"),
    ("BTR-80", "OP_ARMORED"),
    ("BTR-82A", "OP_ARMORED"),
    ("BRDM-2", "OP_ARMORED"),
    ("PT_76", "OP_ARMORED"),
    ("Tigr_233036", "OP_ARMORED"),
    ("ZSU-23-4 Shilka", "OP_SPAAG"),
    ("ZU-23 Emplacement", "OP_ZU23"),
    ("tt_ZU-23", "OP_ZU23"),
    ("Ural-375 ZU-23 Insurgent", "OP_ZU23"),
    ("tt_DSHK", "OP_TRUCK"),
    ("HL_DSHK", "OP_TRUCK"),
    ("tt_KORD", "OP_TRUCK"),
    ("HL_KORD", "OP_TRUCK"),
    ("KAMAZ Truck", "OP_TRUCK"),
    ("Infantry AK", "OP_INFANTRY"),
    ("Infantry AK Ins", "OP_INFANTRY"),
    ("Soldier M4 GRG", "OP_INFANTRY"),
    ("Soldier RPG", "OP_INFANTRY"),
    ("Soldier stinger", "OP_INFANTRY"),
    ("Kub 1S91 str", "OP_MRSAM"),
    ("Kub 2P25 ln", "OP_MRSAM"),
    ("snr s-125 tr", "OP_SRSAM"),
    ("5p73 s-125 ln", "OP_SRSAM"),
    ("p-19 s-125 sr", "OP_SRSAM"),
    ("Mi-24P", DEFAULT_OP_CLASS),
    ("Mi-24V", DEFAULT_OP_CLASS),
    ("Mi-8MT", DEFAULT_OP_CLASS),
    ("MiG-21Bis", DEFAULT_OP_CLASS),
    ("L-39ZA", DEFAULT_OP_CLASS),
    ("Su-24MR", DEFAULT_OP_CLASS),
    ("Su-25", DEFAULT_OP_CLASS),
    ("UAZ-469", DEFAULT_OP_CLASS),
)


def test_profile_for_op_class_matches_the_shared_anchor_table() -> None:
    """The body-layer side of the cross-subproject drift check -- asserts
    `profile_for`'s real `op_class` result against the shared anchor, for
    every unit-type string mission-interpreter's `type_prior.py` copies.
    A future `object_model.py` table change that isn't mirrored in
    `type_prior.py` fails here; the reverse fails on the
    mission-interpreter side (see this module's own docstring)."""
    for unit_type, expected_op_class in _PINNED_TYPE_TO_OP_CLASS:
        assert profile_for(unit_type).op_class == expected_op_class, unit_type


def test_default_op_class_matches_the_shared_anchor() -> None:
    assert DEFAULT_OP_CLASS == "OP_GROUPSOMETHING"
