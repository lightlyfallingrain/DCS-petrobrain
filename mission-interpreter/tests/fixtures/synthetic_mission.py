"""A small, hand-authored `.miz`-shaped fixture, committed to the repo (not
gitignored) so parser/filter tests run in any checkout -- unlike
`mission-interpreter/research/samples/Mission 02-Bagram.miz`, which is
real third-party campaign content and gitignored (see the repo root
`.gitignore`).

Mirrors `body-layer/tests/fixtures/`'s convention: a committed synthetic
fixture standing in for real captured data, built to exercise every code
path the tests need without depending on anything not licensed for
redistribution.

Deliberately hand-typed Lua text (not built via the vendored
`_vendor.dcs_lua.serialize.dumps`) so this fixture stays readable as a
reference for the real schema shape (`mission-interpreter/research/
2026-09-12-miz-validation-against-real-sample.md`), independent of whatever
the vendored serializer happens to produce.

Exercises: DictKey resolution (briefing fields + one trigger-action text),
a visible group, one group for each of the four author-only markers
(`hidden`/`hiddenOnPlanner`/`hiddenOnMFD`/`lateActivation` -- `hiddenOnMFD`
is not exercised by the real sample at all, see the validation note, so
this fixture is its only test coverage), a circle and a polygon trigger
zone (the polygon using the real, misspelled `"verticies"` key), one
`trigrules` rule, and a kneeboard image path.

The visible group's unit carries `skill = "Player"` (MI-3's ownship happy
path) and its route has three waypoints with real-bytes-confirmed `type`
values (`"TakeOffGround"`, `"Turning Point"`, `"Land"`) at distinct `x`/`y`
so `mission_phases` mapping tests aren't coincidental (see
`mission-interpreter/research/2026-09-12-player-slot-skill-field.md` and
the miz validation note).
"""

from __future__ import annotations

import zipfile
from pathlib import Path

THEATRE_NAME = "TestTheatre"

VISIBLE_GROUP_NAME = "Visible Group"
HIDDEN_GROUP_NAME = "Hidden Group"
PLANNER_HIDDEN_GROUP_NAME = "Planner Hidden Group"
MFD_HIDDEN_GROUP_NAME = "MFD Hidden Group"
LATE_ACTIVATION_GROUP_NAME = "Late Activation Group"

KNEEBOARD_IMAGE_PATH = "KNEEBOARD/IMAGES/page1.png"

_MISSION_LUA = """
mission =
{
    ["theatre"] = "TestTheatre",
    ["date"] = { ["Year"] = 2024, ["Month"] = 1, ["Day"] = 1 },
    ["weather"] = {},
    ["descriptionText"] = "DictKey_descriptionText_1",
    ["descriptionBlueTask"] = "DictKey_descriptionBlueTask_2",
    ["descriptionRedTask"] = "",
    ["descriptionNeutralsTask"] = "",
    ["sortie"] = "DictKey_sortie_3",
    ["trig"] = {},
    ["triggers"] =
    {
        ["zones"] =
        {
            [1] =
            {
                ["zoneId"] = 1,
                ["name"] = "Zone-Circle",
                ["type"] = 0,
                ["x"] = 100,
                ["y"] = 200,
                ["radius"] = 50,
                ["hidden"] = false,
            },
            [2] =
            {
                ["zoneId"] = 2,
                ["name"] = "Zone-Poly",
                ["type"] = 2,
                ["x"] = 300,
                ["y"] = 400,
                ["hidden"] = false,
                ["verticies"] =
                {
                    [1] = { ["x"] = 1, ["y"] = 2 },
                    [2] = { ["x"] = 3, ["y"] = 4 },
                },
            },
        },
    },
    ["trigrules"] =
    {
        [1] =
        {
            ["predicate"] = "triggerStart",
            ["comment"] = "test rule",
            ["eventlist"] = "",
            ["rules"] = {},
            ["actions"] =
            {
                [1] = { ["predicate"] = "a_out_text_delay", ["text"] = "DictKey_ActionText_9" },
            },
        },
    },
    ["coalition"] =
    {
        ["blue"] =
        {
            ["country"] =
            {
                [1] =
                {
                    ["id"] = 1,
                    ["name"] = "USA",
                    ["helicopter"] =
                    {
                        ["group"] =
                        {
                            [1] =
                            {
                                ["groupId"] = 1,
                                ["name"] = "Visible Group",
                                ["hidden"] = false,
                                ["hiddenOnPlanner"] = false,
                                ["hiddenOnMFD"] = false,
                                ["lateActivation"] = false,
                                ["route"] =
                                {
                                    ["points"] =
                                    {
                                        [1] =
                                        {
                                            ["x"] = 10,
                                            ["y"] = 20,
                                            ["alt"] = 500,
                                            ["alt_type"] = "BARO",
                                            ["speed"] = 50,
                                            ["type"] = "TakeOffGround",
                                            ["action"] = "From Ground Area",
                                            ["ETA"] = 0,
                                            ["ETA_locked"] = true,
                                        },
                                        [2] =
                                        {
                                            ["x"] = 15,
                                            ["y"] = 25,
                                            ["alt"] = 500,
                                            ["alt_type"] = "BARO",
                                            ["speed"] = 50,
                                            ["type"] = "Turning Point",
                                            ["action"] = "Turning Point",
                                            ["ETA"] = 0,
                                            ["ETA_locked"] = true,
                                        },
                                        [3] =
                                        {
                                            ["x"] = 30,
                                            ["y"] = 40,
                                            ["alt"] = 0,
                                            ["alt_type"] = "BARO",
                                            ["speed"] = 50,
                                            ["type"] = "Land",
                                            ["action"] = "Landing",
                                            ["ETA"] = 0,
                                            ["ETA_locked"] = true,
                                        },
                                    },
                                },
                                ["units"] =
                                {
                                    [1] = { ["unitId"] = 1, ["name"] = "Unit1", ["type"] = "Mi-24P", ["x"] = 10, ["y"] = 20, ["skill"] = "Player" },
                                },
                            },
                            [2] =
                            {
                                ["groupId"] = 2,
                                ["name"] = "Hidden Group",
                                ["hidden"] = true,
                                ["hiddenOnPlanner"] = false,
                                ["hiddenOnMFD"] = false,
                                ["lateActivation"] = false,
                                ["units"] = { [1] = { ["unitId"] = 2, ["name"] = "HiddenUnit", ["type"] = "T-72", ["x"] = 1, ["y"] = 1, ["skill"] = "Average" } },
                            },
                            [3] =
                            {
                                ["groupId"] = 3,
                                ["name"] = "Planner Hidden Group",
                                ["hidden"] = false,
                                ["hiddenOnPlanner"] = true,
                                ["hiddenOnMFD"] = false,
                                ["lateActivation"] = false,
                                ["units"] = { [1] = { ["unitId"] = 3, ["name"] = "PlannerHiddenUnit", ["type"] = "T-72", ["x"] = 2, ["y"] = 2, ["skill"] = "Average" } },
                            },
                            [4] =
                            {
                                ["groupId"] = 4,
                                ["name"] = "MFD Hidden Group",
                                ["hidden"] = false,
                                ["hiddenOnPlanner"] = false,
                                ["hiddenOnMFD"] = true,
                                ["lateActivation"] = false,
                                ["units"] = { [1] = { ["unitId"] = 4, ["name"] = "MFDHiddenUnit", ["type"] = "T-72", ["x"] = 3, ["y"] = 3, ["skill"] = "Average" } },
                            },
                            [5] =
                            {
                                ["groupId"] = 5,
                                ["name"] = "Late Activation Group",
                                ["hidden"] = false,
                                ["hiddenOnPlanner"] = false,
                                ["hiddenOnMFD"] = false,
                                ["lateActivation"] = true,
                                ["units"] = { [1] = { ["unitId"] = 5, ["name"] = "LateUnit", ["type"] = "T-72", ["x"] = 4, ["y"] = 4, ["skill"] = "Average" } },
                            },
                        },
                    },
                },
            },
        },
        ["red"] = { ["country"] = {} },
        ["neutrals"] = { ["country"] = {} },
    },
}
"""

_DICTIONARY_LUA = """
dictionary =
{
    ["DictKey_descriptionText_1"] = "Test briefing text.",
    ["DictKey_descriptionBlueTask_2"] = "Escort the convoy.",
    ["DictKey_sortie_3"] = "Test Sortie",
    ["DictKey_ActionText_9"] = "Radio call text",
}
"""


#: `plans/mi-brief-prose/plan.md` Stage 1 -- the `ResKey`/filename pair
#: `include_briefing_images=True` adds, for the test exercising a
#: non-empty `pictureFileNameR`/`mapResource` pair without depending on
#: the gitignored real sample. Not added to `_MISSION_LUA`/the archive by
#: default: `mission_key.mission_key` hashes `l10n/DEFAULT/mapResource`
#: when present (`tests/test_miz_mission_key.py`'s own pinned hash is
#: over the *default* `write_synthetic_miz()` output), so adding this
#: member unconditionally would silently change that pinned value.
BRIEFING_IMAGE_RES_KEY = "ResKey_ImageBriefing_1"
BRIEFING_IMAGE_FILENAME = "briefing1.png"


def write_synthetic_miz(
    path: Path,
    first_point_type: str = "TakeOffGround",
    include_briefing_images: bool = False,
    theatre: str = THEATRE_NAME,
) -> Path:
    """Write the synthetic fixture as a real `.miz` (zip) file at `path`
    and return it, so tests can pass it straight to `miz.reader.read_miz`.

    `first_point_type` (BL-15 Stage 1, `plans/bl15-mission-start/
    plan-stage2.md`) overrides the ownship route's first waypoint `type` --
    the field `runtime.route_read._classify_start` reads to tell cold/hot/
    air starts apart (U2). Defaults to the original fixture's own
    `"TakeOffGround"` so every existing call site is unaffected.

    `include_briefing_images` (Stage 1 above) adds a red-side
    `pictureFileNameR` entry plus the matching `l10n/DEFAULT/mapResource`
    zip member -- defaults to `False` so `test_miz_mission_key.py`'s
    pinned hash (computed over the default output) is unaffected.

    `theatre` (BL-B12) names a theatre `dcs_coords` registers, for tests
    that convert grid references; the default keeps the pinned hash."""
    mission_lua = _MISSION_LUA.replace('"TakeOffGround"', f'"{first_point_type}"', 1)
    mission_lua = mission_lua.replace(f'"{THEATRE_NAME}"', f'"{theatre}"', 1)
    if include_briefing_images:
        mission_lua = mission_lua.replace(
            '["weather"] = {},',
            '["weather"] = {},\n    ["pictureFileNameR"] = { [1] = "'
            + BRIEFING_IMAGE_RES_KEY
            + '" },\n    ["pictureFileNameB"] = {},',
            1,
        )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("mission", mission_lua)
        archive.writestr("l10n/DEFAULT/dictionary", _DICTIONARY_LUA)
        archive.writestr("theatre", theatre)
        archive.writestr(KNEEBOARD_IMAGE_PATH, b"\x89PNG\r\n\x1a\nfake-png-bytes")
        if include_briefing_images:
            archive.writestr(
                "l10n/DEFAULT/mapResource",
                'mapResource = { ["'
                + BRIEFING_IMAGE_RES_KEY
                + '"] = "'
                + BRIEFING_IMAGE_FILENAME
                + '" }',
            )
            # The resolved image file itself -- `plans/mi-brief-prose/
            # plan.md` Stage 6's `GET /brief/{key}/images/{n}.png` opens
            # this zip member on demand; a fake PNG byte string is
            # enough (never decoded by this subproject, see `miz/
            # reader.py`'s own docstring on kneeboard images).
            archive.writestr(
                f"l10n/DEFAULT/{BRIEFING_IMAGE_FILENAME}",
                b"\x89PNG\r\n\x1a\nfake-briefing-png-bytes",
            )
    return path
