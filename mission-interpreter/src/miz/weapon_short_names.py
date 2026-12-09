"""`short_weapon_name`: ordnance count and designation only, for the
pilot's brief page (`plans/mi-brief-prose/plan.md` Stage 5) -- no pod
name, NATO reporting name, guidance, or warhead descriptor (explore
notes, 2026-12-08, verbatim: `"B-8V20A, 20 x S-8OFP2" -> "20 x
S-8OFP2"`; `"2 x 9M120 Ataka (AT-9 Spiral-2) ATGM" -> "2 x 9M120
Ataka"`), except a smoke rocket's own colour, which is kept ("yes, keep
color").

**A separate module from `miz.weapon_names`, not an addition to it** --
`tools/generate_weapon_names.py` overwrites that file's *entire*
contents on every regeneration (ending right after `weapon_name()`, see
its own tail), so anything appended there would be silently destroyed
the next time someone regenerates the table (the plan's own Risks
section: "worth a note in `generate_weapon_names.py` for whoever next
regenerates that table" -- the note is this module's existence).

A documented regex parse over the existing generated long name
(`miz.weapon_names.WEAPON_NAMES`), scoped to the shapes actually present
in the explore notes' worked examples -- same "copied subset, not a
second generator pass" posture `filter.type_prior`'s own table already
established. Falls back to the long name verbatim, never a guess, when
no regex is confident -- a future regeneration that reshapes the long
text is a silent degradation to the long name, not a crash (plan Risks)."""

from __future__ import annotations

import re
from collections.abc import Sequence

from miz.weapon_names import weapon_name

#: `"<pod> - <N> x UnGd Rkts, <cal> mm <designation>[ <descriptor...>]"`
#: -- the Soviet/Russian unguided-rocket-pod shape (B-8V20A, B-8M1,
#: B-13L, UB-32A-24). Deliberately requires the designation to start
#: `S-<digit>` (the "S-8OFP2"/"S-8TsM"/"S-13OF"/"S-5KO" family) rather
#: than matching any token -- a Western pod's designation (M151, M156,
#: ...) doesn't match this prefix and falls through to the verbatim
#: fallback instead of a less-confident guess (none of those are in any
#: sample mission's Mi-24P loadout).
_ROCKET_POD_RE = re.compile(
    r"^.+ - (?P<count>\d+) x UnGd Rkts, \d+\s*mm\s+"
    r"(?P<designation>S-\d[\w.-]*)(?P<rest>.*)$"
)

#: The one single-round rocket-launcher shape in this table
#: (`{APU_68_S-24}`, APU-68UM3) -- no explicit count (one round per
#: launcher), `"<pod> - <designation> - <N>mm UnGd Rkt..."` (singular
#: "Rkt", not the pod's own plural "Rkts").
_SINGLE_ROCKET_RE = re.compile(r"^\S.* - (?P<designation>[\w-]+) - \d+\s*mm UnGd Rkt\b")

#: ATGM/AGM/AAM missile-pod shape -- `"[<pod> - ]<N> x <missile name>(
#: <NATO reporting name>)? - (ATGM|AGM|AAM), ..."`. The optional leading
#: `"<pod> - "` (2026-12-08, generalised from a bare-count-only form to
#: also cover the Ka-50's own pod-prefixed launcher, `{A6FD14D3...}`,
#: `"APU-6 - 6 x 9M127 Vikhr - ATGM, LOSBR, Tandem HEAT/Frag"` -- without
#: it this shape fell through to the long name verbatim, since every
#: other regex below also requires a different literal) covers both
#: `{2x9M120_Ataka_V}` and siblings (no pod prefix) and the Vikhr pod
#: (pod prefix present) with one rule, not a second hand-matched shape.
#: The role tag may also be absent when the name ends right after the
#: missile (2026-12-09, user: `"9S846 Strelets - 2 x 9M39 Igla"` ->
#: `"2 x 9M39 Igla"`); the end-of-string anchor keeps rocket-pod and
#: dispenser shapes, which continue past the designation, out.
_MISSILE_POD_RE = re.compile(
    r"^(?:\S.* - )?(?P<count>\d+)\s*x\s+(?P<name>[\w.-]+(?:\s+\w+)?)\s*"
    r"(?:\([^)]*\))?\s*(?:-\s*(?:ATGM|AGM|AAM)\b|$)"
)

#: Cluster-dispenser shape (`KMGU-2`) -- unlike the rocket-pod shape,
#: the pod name itself is kept (explore notes, verbatim: `"KMGU-2, 96 x
#: PTAB-2.5KO" -> ok`): `"<pod> - <N> x <designation> Dispenser ..."`.
_DISPENSER_RE = re.compile(
    r"^(?P<pod>[\w-]+) - (?P<count>\d+) x (?P<designation>\S+) Dispenser"
)

#: Trailing smoke-marker colour words -- kept, lower-cased, when a
#: rocket pod's own descriptor names one.
_SMOKE_COLORS: tuple[str, ...] = (
    "Orange",
    "Blue",
    "Green",
    "Red",
    "Violet",
    "White",
    "Yellow",
)

#: A small, hand-curated override for shapes none of the regexes above
#: can carry confidently (not count+designation-shaped at all) -- the
#: GUV pods, checked against the explore notes' own worked examples
#: (user, 2026-12-08: "GUV -> ok").
_SHORT_NAME_OVERRIDES: dict[str, str] = {
    "GUV_VOG": "GUV-8700, AP-30 grenade launcher",
    "GUV_YakB_GSHP": "GUV-8700, 12.7 + 2 x 7.62 mm MG",
}


#: A short display name's own leading "<N> x " count -- used both to
#: read the per-launcher count back out and to substitute a corrected
#: total in (`total_round_count`/`loadout_display_items` below).
_LEADING_COUNT_RE = re.compile(r"^(?P<count>\d+)\s*x\s+")

#: DCS CLSIDs for the Mi-24's own Shturm/Ataka ATGM launcher (user,
#: 2026-12-08, final "Hardpoints, pylons, stations" clarification in
#: `docs/acceptance/2026-12-08-brief-route-loadout-feedback.md`, which
#: supersedes every earlier halving reading in this module's history:
#: the `.miz`/editor "pylon" 1-6 is a **hardpoint**, and total count is
#: simply the launcher's own per-launcher count times the number of
#: hardpoints carrying it -- no halving, for any aircraft, including
#: this one). Kept as a CLSID set -- not used for counting any more --
#: only so `loadout_display_items` can tell an ATGM launcher from any
#: other store when deciding whether to print Mi-24 *missile station*
#: numbers instead of *pylon* numbers (see that function). `{B919B0F4-
#: 7C25-455E-9A02-CEA51DB895E3}` is confirmed against a real Mi-24P
#: mission's own loadout; the rest are pydcs's own Mi-24-specific
#: variants/adapters for the same two missile families, not
#: independently confirmed against real mission bytes. 2026-12-09
#: (user: "for ATGM (in Mi-24 *only*) list the missile stations, not
#: pylons", a mission carrying `{2x9M120F_Ataka_V}`): every twin launcher
#: in `miz.weapon_names` that fills the Mi-24's missile tubes is listed,
#: including the 9M120F and the anti-air 9M220O Ataka.
_MI24_ATGM_CLSIDS: frozenset[str] = frozenset(
    {
        "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
        "{2x9M114_with_adapter}",
        "{2x9M120_Ataka_V}",
        "{2x9M120_Ataka_V_with_adapter}",
        "{2x9M120F_Ataka_V}",
        "{2x9M120F_Ataka_V_with_adapter}",
        "{2x9M220_Ataka_V}",
        "{2x9M220_Ataka_V_with_adapter}",
    }
)

#: Mi-24 hardpoint-to-pylon numbering for a non-ATGM store (user,
#: 2026-12-08, "Hardpoints, pylons, stations": "left: racks 1,2 ...
#: right: racks 3,4"). **Editor hardpoint 1 is the aircraft's LEFT
#: wingtip, 6 the RIGHT wingtip -- confirmed by the user, 2026-12-08,
#: after this was flagged as unverified during implementation: "the
#: mission editor numbers the Mi-24 pylons 1-6 from left to right, with
#: 1 and 6 the outer pylons."** Hardpoints 1 and 6 (wingtips) carry no
#: rack number at all -- per the DCS guide text, missiles are the only
#: store allowed there.
_MI24_EDITOR_TO_RACK: dict[int, int] = {2: 1, 3: 2, 4: 3, 5: 4}

#: Mi-24 hardpoint-to-missile-station numbering, active only when that
#: hardpoint carries an ATGM (`_MI24_ATGM_CLSIDS`) -- same confirmed
#: editor-1-is-left-wingtip numbering as `_MI24_EDITOR_TO_RACK` above.
#: Left-to-right station order per the user's own words: "left: racks
#: 1,2 and missile stations 1,2,5,6; right: racks 3,4 and missile
#: stations 7,8,3,4" -- i.e. hardpoint 2 reuses rack 1's position for
#: stations 5,6 and hardpoint 5 reuses rack 4's position for stations
#: 7,8, rather than each hardpoint owning one fixed set of numbers
#: regardless of what it carries.
_MI24_EDITOR_TO_STATIONS: dict[int, tuple[int, int]] = {
    1: (1, 2),
    2: (5, 6),
    5: (7, 8),
    6: (3, 4),
}


def _is_mi24(ownship_unit_type: str | None) -> bool:
    """Gate per `docs/acceptance/2026-12-08-brief-route-loadout-
    feedback.md`'s own words: "this is *mi-24 specific* ... Gate this
    on the player aircraft being Mi-24." Matches `Mi-24P` (this
    project's own ownship) and `Mi-24V`, never any other airframe."""
    return isinstance(ownship_unit_type, str) and ownship_unit_type.startswith("Mi-24")


def total_round_count(clsid: str, pylon_count: int) -> int | None:
    """The total missiles/rounds across every hardpoint carrying
    `clsid`, given how many hardpoints carry it -- `None` when the
    short display name carries no leading "N x" count at all (a fixed
    gun, e.g. `KORD_12_7`, one per hardpoint, nothing to total).

    **No halving, for any aircraft, including the Mi-24P** (user,
    2026-12-08, "Hardpoints, pylons, stations", the final word on this
    after several withdrawn readings): the `.miz`/editor "pylon" 1-6 is
    itself a hardpoint, and each one carries exactly one launcher of
    the per-launcher count read off the short name -- so the total is
    simply `per_launcher * pylon_count` (confirmed worked examples: the
    Mi-24P's `{B919B0F4...}`, "2 x 9M114 Shturm", on hardpoints
    1, 2, 5, 6 is `2 * 4 == 8`; the Ka-50's `{A6FD14D3...}`, "6 x 9M127
    Vikhr", on hardpoints 1, 4 is `6 * 2 == 12`; a 20-round rocket pod
    on all 4 hardpoints is `20 * 4 == 80`)."""
    if pylon_count <= 0:
        return None
    name = short_weapon_name(clsid)
    match = _LEADING_COUNT_RE.match(name)
    if match is None:
        return None
    per_launcher = int(match["count"])
    return per_launcher * pylon_count


def loadout_display_items(
    pylons: Sequence[str],
    stations: Sequence[int | None],
    ownship_unit_type: str | None = None,
) -> list[str]:
    """One line per distinct weapon carried on `pylons` (parallel to
    `stations`, `None` where an editor pylon/hardpoint number isn't
    known): the short name with its **total** round/missile count
    (`total_round_count`, substituted for the short name's own
    per-launcher count -- the editor numbers themselves are never
    changed, only the leading count and, on a Mi-24, how those numbers
    are displayed), followed by the numbers it hangs on.

    **Mi-24-only renumbering** (`ownship_unit_type` starts with
    `"Mi-24"` -- `_is_mi24`; every other aircraft, and a Mi-24 with
    `ownship_unit_type` `None`, keeps the editor's own `pylons N, M`
    labelling unchanged): an ATGM launcher (`_MI24_ATGM_CLSIDS`) prints
    `stations <...>` -- each editor hardpoint number mapped through
    `_MI24_EDITOR_TO_STATIONS` to the *pair* of missile-station numbers
    its one launcher occupies, unioned across every hardpoint carrying
    it and sorted ascending (user, 2026-12-08: "station numbers sorted
    ascending"). Any other store (including an empty `<CLEAN>` pylon)
    prints `pylons <...>` with each editor hardpoint mapped through
    `_MI24_EDITOR_TO_RACK` to its rack number -- a wingtip hardpoint (1
    or 6) has no rack number at all, so it is dropped from that mapped
    set; if every editor hardpoint carrying the item is a wingtip, the
    mapped set is empty and the item prints with no pylon/station
    suffix at all, same as an unmapped-pylon (`stations[index] is
    None`) item.

    The one shared formatter for both the console brief
    (`service.briefing_text._loadout_lines`) and the LAN page
    (`schema.pilot_brief_page._loadout`) -- lives in `miz`, not `service`
    or `schema`, so both can import it without crossing this project's
    layering direction (same posture `miz.radio_presets` already
    established)."""
    mi24 = _is_mi24(ownship_unit_type)
    order: list[str] = []
    where: dict[str, list[int]] = {}
    clsid_for: dict[str, str] = {}
    for index, clsid in enumerate(pylons):
        clsid_str = str(clsid)
        name = short_weapon_name(clsid_str)
        if name not in where:
            order.append(name)
            where[name] = []
            clsid_for[name] = clsid_str
        station = stations[index] if index < len(stations) else None
        if isinstance(station, int) and not isinstance(station, bool):
            where[name].append(station)
    items: list[str] = []
    for name in order:
        numbers = where[name]
        clsid = clsid_for[name]
        display_name = _with_total(name, clsid, len(numbers)) if numbers else name
        if numbers:
            singular, places_numbers = (
                _mi24_numbering(numbers, clsid) if mi24 else ("pylon", sorted(numbers))
            )
            if places_numbers:
                label = singular if len(places_numbers) == 1 else f"{singular}s"
                places = ", ".join(str(n) for n in places_numbers)
                items.append(f"{display_name} ({label} {places})")
            else:
                items.append(display_name)
        else:
            items.append(display_name)
    return items


def _mi24_numbering(editor_numbers: Sequence[int], clsid: str) -> tuple[str, list[int]]:
    """The Mi-24-specific half of `loadout_display_items` -- see its
    docstring for the rule. Returns the singular label (`"pylon"` or
    `"station"`; the caller pluralises) and the sorted display numbers."""
    if clsid in _MI24_ATGM_CLSIDS:
        stations = sorted(
            {s for n in editor_numbers for s in _MI24_EDITOR_TO_STATIONS.get(n, ())}
        )
        return "station", stations
    racks = sorted(
        {_MI24_EDITOR_TO_RACK[n] for n in editor_numbers if n in _MI24_EDITOR_TO_RACK}
    )
    return "pylon", racks


def _with_total(name: str, clsid: str, pylon_count: int) -> str:
    total = total_round_count(clsid, pylon_count)
    if total is None:
        return name
    return _LEADING_COUNT_RE.sub(f"{total} x ", name, count=1)


def _trailing_smoke_colour(rest: str) -> str | None:
    for colour in _SMOKE_COLORS:
        if colour in rest:
            return colour.lower()
    return None


def short_weapon_name(clsid: str) -> str:
    """Ordnance count and designation only -- see module docstring for
    the rule and the confirmed edge cases. Falls back to `miz.
    weapon_names.weapon_name(clsid)` verbatim (never a guessed short
    form) when neither the override table nor a regex produces a
    confident result."""
    if clsid in _SHORT_NAME_OVERRIDES:
        return _SHORT_NAME_OVERRIDES[clsid]

    long_name = weapon_name(clsid)

    missile = _MISSILE_POD_RE.match(long_name)
    if missile is not None:
        return f"{missile['count']} x {missile['name'].strip()}"

    dispenser = _DISPENSER_RE.match(long_name)
    if dispenser is not None:
        return f"{dispenser['pod']}, {dispenser['count']} x {dispenser['designation']}"

    rocket_pod = _ROCKET_POD_RE.match(long_name)
    if rocket_pod is not None:
        colour = _trailing_smoke_colour(rocket_pod["rest"])
        designation = rocket_pod["designation"]
        return (
            f"{rocket_pod['count']} x {designation} {colour}"
            if colour
            else f"{rocket_pod['count']} x {designation}"
        )

    single_rocket = _SINGLE_ROCKET_RE.match(long_name)
    if single_rocket is not None:
        return f"1 x {single_rocket['designation']}"

    return long_name
