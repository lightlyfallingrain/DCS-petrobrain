"""Tests for `miz.weapon_short_names.short_weapon_name` --
`plans/mi-brief-prose/plan.md` Stage 5. Every assertion reproduces one
of the explore notes' own confirmed worked examples (2026-12-08) or the
documented fallback behaviour -- no invented expected values."""

from __future__ import annotations

from miz.weapon_short_names import (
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


def test_total_round_count_halves_paired_atgm_pylons() -> None:
    """2026-12-08 brief-page feedback, item 2, the real CSAR mission's
    own loadout verbatim: 4 pylons of `{B919B0F4...}` ("2 x 9M114
    Shturm") is 4 missiles total, not 8 -- a physical Mi-24P ATGM
    hardpoint occupies two DCS pylon numbers."""
    assert total_round_count("{B919B0F4-7C25-455E-9A02-CEA51DB895E3}", 4) == 4
    assert total_round_count("{2x9M120_Ataka_V}", 4) == 4


def test_total_round_count_does_not_halve_rocket_pods() -> None:
    """Rockets are one launcher per pylon: 2 pylons of a 20-round pod is
    40 rounds, matching the real CSAR mission's own `{6A4B9E69...}`
    ("20 x S-8KOM") on pylons 3, 4."""
    assert total_round_count("{6A4B9E69-64FE-439a-9163-3A87FB6A4D81}", 2) == 40


def test_total_round_count_rocket_pods_scale_with_every_pylon() -> None:
    """2026-12-08 brief-route-loadout feedback, user's own clarification:
    "carrying 4 pods gives 80 rockets" -- a 20-round pod on all 4 pylons
    is 80, not just the 2-pylon case."""
    assert total_round_count("{6A4B9E69-64FE-439a-9163-3A87FB6A4D81}", 4) == 80


def test_total_round_count_ka50_vikhr_is_not_halved() -> None:
    """2026-12-08 brief-route-loadout feedback, user's own clarification:
    the Ka-50 has no separate pylon concept (pylon == hardpoint), so the
    APU-6 Vikhr pod on 2 pylons is `6 * 2 == 12`, not halved like the
    Mi-24P's own paired ATGM rack. `_MI24P_PAIRED_ATGM_CLSIDS` is keyed
    on specific CLSIDs for exactly this reason -- a generic "ATGM" name
    match would have halved this too."""
    assert total_round_count("{A6FD14D3-6D30-4C85-88A7-8D17BEE120E2}", 2) == 12


def test_total_round_count_none_for_a_store_with_no_leading_count() -> None:
    """A fixed gun (`"Kord 12.7mm HMG"`) has no "N x" count at all --
    nothing to total."""
    assert total_round_count("KORD_12_7", 2) is None


def test_total_round_count_zero_pylons_is_none_not_zero() -> None:
    assert total_round_count("B_8V20A_OFP2", 0) is None


def test_loadout_display_items_prints_the_total_not_the_bare_launcher_count() -> None:
    """The one shared formatter both the console brief and the LAN page
    use -- pylon numbers unchanged, only the leading count corrected."""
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
        "4 x 9M114 Shturm (pylons 1, 2, 5, 6)",
        "40 x S-8KOM (pylons 3, 4)",
    ]
