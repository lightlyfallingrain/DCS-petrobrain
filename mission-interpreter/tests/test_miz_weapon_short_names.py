"""Tests for `miz.weapon_short_names.short_weapon_name` --
`plans/mi-brief-prose/plan.md` Stage 5. Every assertion reproduces one
of the explore notes' own confirmed worked examples (2026-12-08) or the
documented fallback behaviour -- no invented expected values."""

from __future__ import annotations

from miz.weapon_short_names import short_weapon_name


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
