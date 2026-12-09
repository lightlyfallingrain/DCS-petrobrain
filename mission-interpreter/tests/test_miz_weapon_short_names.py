"""Tests for `miz.weapon_short_names.short_weapon_name` --
`plans/mi-brief-prose/plan.md` Stage 5. Every assertion reproduces one
of the explore notes' own confirmed worked examples (2026-12-08) or the
documented fallback behaviour -- no invented expected values."""

from __future__ import annotations

from miz.weapon_short_names import (
    _MISSILE_POD_RE,
    loadout_display_items,
    short_weapon_name,
    total_round_count,
)


def test_unguided_rocket_pod_drops_pod_name_and_descriptor() -> None:
    assert short_weapon_name("B_8V20A_OFP2") == "20 x S-8OFP2"


def test_smoke_rocket_keeps_colour_lowercased() -> None:
    assert short_weapon_name("B_8V20A_CM") == "20 x S-8TsM orange"
    assert short_weapon_name("B_8V20A_CM_BU") == "20 x S-8TsM blue"


def test_dispenser_pod_keeps_pod_name() -> None:
    assert (
        short_weapon_name("{96A7F676-F956-404A-AD04-F33FB2C74881}")
        == "KMGU-2, 96 x PTAB-2.5KO"
    )


def test_single_round_rocket_launcher_infers_count_one() -> None:
    assert short_weapon_name("{APU_68_S-24}") == "1 x S-24B"


def test_atgm_missile_pod_drops_nato_name_and_guidance() -> None:
    assert short_weapon_name("{2x9M120_Ataka_V}") == "2 x 9M120 Ataka"
    assert short_weapon_name("{2x9M120_Ataka_V_with_adapter}") == "2 x 9M120 Ataka"


def test_pod_prefixed_missile_pod_drops_the_pod_name_too() -> None:
    """2026-12-08 brief-route-loadout feedback: the Ka-50's APU-6 Vikhr
    launcher names its own pod before the count
    (`"APU-6 - 6 x 9M127 Vikhr - ATGM, LOSBR, Tandem HEAT/Frag"`), the
    one shape `_MISSILE_POD_RE` could not match before it was
    generalised -- it used to fall through to the long name verbatim."""
    assert (
        short_weapon_name("{A6FD14D3-6D30-4C85-88A7-8D17BEE120E2}") == "6 x 9M127 Vikhr"
    )


def test_pod_prefixed_missile_without_role_tag_drops_the_pod_name() -> None:
    """2026-12-09, user: `"9S846 Strelets - 2 x 9M39 Igla"` -> `"2 x 9M39
    Igla"`. The long name has no trailing `- AAM` tag; the same shape
    covers the Apache's M299 Hellfire racks and the Gazelle's Mistral."""
    assert short_weapon_name("{9S846_2xIGLA}") == "2 x 9M39 Igla"
    assert short_weapon_name("{M299_4xAGM_114L}") == "4 x AGM-114L Hellfire"
    assert short_weapon_name("{SA342_Mistral_L2}") == "2 x Mistral"


def test_rocket_pod_and_dispenser_still_not_taken_as_missile_pods() -> None:
    """The end-of-string alternative must not swallow shapes that continue
    past the designation."""
    assert (
        _MISSILE_POD_RE.match("KMGU-2 - 96 x PTAB-2.5KO Dispenser (CBU) HEAT AP")
        is None
    )
    assert _MISSILE_POD_RE.match("B-8V20A - 20 x UnGd Rkts, 80 mm S-8KOM") is None


def test_guv_pods_use_the_hand_curated_override() -> None:
    assert short_weapon_name("GUV_VOG") == "GUV-8700, AP-30 grenade launcher"
    assert short_weapon_name("GUV_YakB_GSHP") == "GUV-8700, 12.7 + 2 x 7.62 mm MG"


def test_unmapped_clsid_falls_back_to_itself_not_an_exception() -> None:
    assert short_weapon_name("{some-mod-store}") == "{some-mod-store}"


def test_unparseable_known_long_name_falls_back_verbatim() -> None:
    """A long name that matches none of the regexes (a Western rocket
    pod, M151/M156 designations never present in a sample Mi-24P
    loadout) falls back to the long name, never a guess."""
    assert short_weapon_name("M261_MK151") == (
        "M261 - 19 x UnGd Rkts, 70 mm Hydra 70 M151 HE"
    )


def test_total_round_count_mi24p_atgm_no_halving_csar() -> None:
    """2026-12-08 brief-route-loadout feedback, "Hardpoints, pylons,
    stations" (the final word, superseding every earlier halving
    reading): the real CSAR mission's own loadout, `{B919B0F4...}`
    ("2 x 9M114 Shturm") on 4 hardpoints (1, 2, 5, 6), is 8 missiles
    total -- no halving, for any aircraft."""
    assert total_round_count("{B919B0F4-7C25-455E-9A02-CEA51DB895E3}", 4) == 8
    assert total_round_count("{2x9M120_Ataka_V}", 4) == 8


def test_total_round_count_mi24p_atgm_no_halving_springfield() -> None:
    """The "Springfield" mission's loadout: the same Shturm launcher on
    2 hardpoints (1, 6) is 4 missiles total."""
    assert total_round_count("{B919B0F4-7C25-455E-9A02-CEA51DB895E3}", 2) == 4


def test_total_round_count_rocket_pods_scale_with_every_pylon() -> None:
    """Rockets are one launcher per pylon: 2 pylons of a 20-round pod is
    40 rounds, matching the real CSAR mission's own `{6A4B9E69...}`
    ("20 x S-8KOM") on pylons 3, 4; user's own clarification, "carrying
    4 pods gives 80 rockets", is the 4-pylon case."""
    assert total_round_count("{6A4B9E69-64FE-439a-9163-3A87FB6A4D81}", 2) == 40
    assert total_round_count("{6A4B9E69-64FE-439a-9163-3A87FB6A4D81}", 4) == 80


def test_total_round_count_ka50_vikhr() -> None:
    """2026-12-08 brief-route-loadout feedback: the Ka-50's APU-6 Vikhr
    pod on 2 pylons (1, 4) is `6 * 2 == 12` -- the Ka-50 never had a
    halving special case to begin with."""
    assert total_round_count("{A6FD14D3-6D30-4C85-88A7-8D17BEE120E2}", 2) == 12


def test_total_round_count_ub32_and_b8v20_examples() -> None:
    """The feedback doc's own worked examples: UB-32 (32 x S-5KO) on 2
    hardpoints is 64; B-8V20 (20 x S-8OFP2) on 2 hardpoints is 40."""
    assert total_round_count("{UB-32A-24}", 2) == 64
    assert total_round_count("B_8V20A_OFP2", 2) == 40


def test_total_round_count_none_for_a_store_with_no_leading_count() -> None:
    """A fixed gun (`"Kord 12.7mm HMG"`) has no "N x" count at all --
    nothing to total."""
    assert total_round_count("KORD_12_7", 2) is None


def test_total_round_count_zero_pylons_is_none_not_zero() -> None:
    assert total_round_count("B_8V20A_OFP2", 0) is None


def test_loadout_display_items_prints_the_total_not_the_bare_launcher_count() -> None:
    """The one shared formatter both the console brief and the LAN page
    use, for a non-Mi-24 (no `ownship_unit_type` given) -- pylon
    numbers unchanged, only the leading count corrected, no halving."""
    pylons = [
        "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
        "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
        "{6A4B9E69-64FE-439a-9163-3A87FB6A4D81}",
        "{6A4B9E69-64FE-439a-9163-3A87FB6A4D81}",
        "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
        "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
    ]
    stations = [1, 2, 3, 4, 5, 6]

    assert loadout_display_items(pylons, stations) == [
        "8 x 9M114 Shturm (pylons 1, 2, 5, 6)",
        "40 x S-8KOM (pylons 3, 4)",
    ]


def test_loadout_display_items_mi24_atgm_prints_missile_stations_csar() -> None:
    """2026-12-08 brief-route-loadout feedback, "Hardpoints, pylons,
    stations": gated on `ownship_unit_type` being a Mi-24, an ATGM
    launcher prints missile-station numbers, not editor pylon numbers.
    The real CSAR mission's own loadout, `{B919B0F4...}` ("2 x 9M114
    Shturm") on editor hardpoints 1, 2, 5, 6, covers every missile
    station (1, 2 from hardpoint 1; 5, 6 from hardpoint 2; 7, 8 from
    hardpoint 5; 3, 4 from hardpoint 6) -- sorted ascending."""
    pylons = ["{B919B0F4-7C25-455E-9A02-CEA51DB895E3}"] * 4
    stations = [1, 2, 5, 6]

    assert loadout_display_items(pylons, stations, "Mi-24P") == [
        "8 x 9M114 Shturm (stations 1, 2, 3, 4, 5, 6, 7, 8)",
    ]


def test_loadout_display_items_mi24_atgm_prints_missile_stations_springfield() -> None:
    """The "Springfield" mission's own loadout (1, 6) -- exactly the
    user's own worked example in the spec: "4 x 9M114 Shturm (stations
    1, 2, 3, 4)". Also exercises `"Mi-24V"`, not only `"Mi-24P"`."""
    pylons = ["{B919B0F4-7C25-455E-9A02-CEA51DB895E3}"] * 2
    stations = [1, 6]

    assert loadout_display_items(pylons, stations, "Mi-24V") == [
        "4 x 9M114 Shturm (stations 1, 2, 3, 4)",
    ]


def test_loadout_display_items_mi24_non_atgm_prints_rack_number() -> None:
    """A non-ATGM store on a Mi-24 prints its rack (pylon) number, not
    the raw editor hardpoint number -- editor hardpoints 2, 3 are racks
    1, 2."""
    pylons = ["B_8V20A_OFP2", "B_8V20A_OFP2"]
    stations = [2, 3]

    assert loadout_display_items(pylons, stations, "Mi-24P") == [
        "40 x S-8OFP2 (pylons 1, 2)",
    ]


def test_loadout_display_items_mi24_clean_wingtip_has_no_rack_number() -> None:
    """An empty `<CLEAN>` pylon on a Mi-24 is mapped the same way as any
    other non-ATGM store -- on wingtip hardpoints (1, 6), which carry no
    rack number at all, the mapped set drops to just the one hardpoint
    (5) that does have one."""
    pylons = ["<CLEAN>", "<CLEAN>"]
    stations = [5, 6]

    assert loadout_display_items(pylons, stations, "Mi-24P") == [
        "<CLEAN> (pylon 4)",
    ]


def test_loadout_display_items_mi24_wingtip_only_non_atgm_has_no_suffix() -> None:
    """A non-ATGM store carried **only** on wingtip hardpoints (1 and/or
    6) maps to an empty rack-number set -- review-round4.md's required
    fix: print the item with no pylon/station suffix at all, not a
    dangling '(pylons )'."""
    assert loadout_display_items(["<CLEAN>"], [1], "Mi-24P") == ["<CLEAN>"]
    assert loadout_display_items(["<CLEAN>"], [6], "Mi-24P") == ["<CLEAN>"]
    assert loadout_display_items(["<CLEAN>", "<CLEAN>"], [1, 6], "Mi-24P") == [
        "<CLEAN>"
    ]


def test_loadout_display_items_non_mi24_keeps_editor_pylon_numbers() -> None:
    """2026-12-08 brief-route-loadout feedback's own example: the Ka-50
    is never renumbered, Mi-24 numbering or not -- "12 x 9M127 Vikhr
    (pylons 1, 4)", using the editor's own numbers verbatim."""
    pylons = ["{A6FD14D3-6D30-4C85-88A7-8D17BEE120E2}"] * 2
    stations = [1, 4]

    assert loadout_display_items(pylons, stations, "Ka-50") == [
        "12 x 9M127 Vikhr (pylons 1, 4)",
    ]


def test_loadout_display_items_defaults_to_non_mi24_rendering() -> None:
    """`ownship_unit_type` omitted entirely (`None`) behaves like any
    other non-Mi-24 aircraft -- the existing callers that have not yet
    threaded it through keep today's output."""
    pylons = ["{B919B0F4-7C25-455E-9A02-CEA51DB895E3}"] * 2
    stations = [1, 2]

    assert loadout_display_items(pylons, stations) == [
        "4 x 9M114 Shturm (pylons 1, 2)",
    ]


def test_mi24_ataka_9m120f_and_9m220_use_missile_stations() -> None:
    """2026-12-09, user: "for ATGM (in Mi-24 *only*) list the missile
    stations, not pylons" -- a real Mi-24P loadout with 9M120F Ataka on
    editor hardpoints 1, 2, 5, 6 printed "(pylons 1, 4)". Every Ataka
    twin launcher fills the missile tubes, so it gets station numbers."""
    items = loadout_display_items(
        (
            "{2x9M120F_Ataka_V}",
            "{2x9M120F_Ataka_V_with_adapter}",
            "B_8V20A_OFP2",
            "{2x9M120F_Ataka_V_with_adapter}",
            "{2x9M120F_Ataka_V}",
            "KORD_12_7_MI24_L",
        ),
        (1, 2, 4, 5, 6, 7),
        ownship_unit_type="Mi-24P",
    )
    assert items[0] == "8 x 9M120F Ataka (stations 1, 2, 3, 4, 5, 6, 7, 8)"
    assert any(item.startswith("20 x S-8OFP2 (pylon") for item in items)

    for clsid in ("{2x9M220_Ataka_V}", "{2x9M220_Ataka_V_with_adapter}"):
        (item,) = loadout_display_items((clsid,), (2,), ownship_unit_type="Mi-24P")
        assert "(stations 5, 6)" in item
