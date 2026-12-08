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
_MISSILE_POD_RE = re.compile(
    r"^(?:\S.* - )?(?P<count>\d+)\s*x\s+(?P<name>[\w.-]+(?:\s+\w+)?)\s*"
    r"(?:\([^)]*\))?\s*-\s*(?:ATGM|AGM|AAM)\b"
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

#: DCS CLSIDs for the Mi-24P's own paired Shturm/Ataka ATGM rack (user,
#: 2026-12-08, final clarification in `docs/acceptance/2026-12-08-brief-
#: route-loadout-feedback.md`, superseding an earlier "drop the halving
#: entirely" reading that was itself withdrawn the same day): on the
#: Mi-24P, one physical hardpoint carries one launcher with *two*
#: missiles, mapped to *two* DCS pylon numbers (one per tube) -- so
#: `pylon_count` must be halved to the hardpoint count before
#: multiplying by the launcher's own per-launcher count. **Keyed on
#: these specific CLSIDs, never on a generic "ATGM" name/family match**
#: -- the Ka-50's Vikhr pod (`{A6FD14D3...}`) is also an ATGM launcher
#: but has no separate pylon concept on that airframe (pylon ==
#: hardpoint there), so a name-based "ATGM" or "Shturm"/"Ataka" test
#: alone would wrongly halve it too. `{B919B0F4-7C25-455E-9A02-
#: CEA51DB895E3}` is confirmed against a real Mi-24P mission's own
#: loadout ("2 x 9M114 Shturm" on pylons 1, 2, 5, 6); the
#: `_with_adapter` CLSIDs are pydcs's own Mi-24P-specific variants (an
#: adapter rack exists because Ataka/Shturm are not native to this
#: airframe's pylon); `{2x9M120_Ataka_V}` (no adapter suffix) is kept
#: for the same family since an existing test already covers it, but is
#: not independently confirmed against a real Mi-24P Ataka loadout --
#: flag this if a future mission's real bytes disagree.
_MI24P_PAIRED_ATGM_CLSIDS: frozenset[str] = frozenset(
    {
        "{B919B0F4-7C25-455E-9A02-CEA51DB895E3}",
        "{2x9M114_with_adapter}",
        "{2x9M120_Ataka_V}",
        "{2x9M120_Ataka_V_with_adapter}",
    }
)


def total_round_count(clsid: str, pylon_count: int) -> int | None:
    """The total missiles/rounds across every pylon carrying `clsid`,
    given how many pylons carry it -- `None` when the short display name
    carries no leading "N x" count at all (a fixed gun, e.g. `KORD_12_7`,
    one per pylon, nothing to total).

    **The Mi-24P's own paired ATGM rack (`_MI24P_PAIRED_ATGM_CLSIDS`) is
    halved first**: a physical Mi-24P ATGM hardpoint occupies two DCS
    pylon numbers, one per missile tube (user, 2026-12-08 -- the real
    CSAR mission's own loadout: `{B919B0F4...}`, "2 x 9M114 Shturm", on
    pylons 1, 2, 5, 6 is 4 missiles total, not 8 -- `2 x (4 // 2) == 4`),
    so `pylon_count` is first halved to the number of physical
    hardpoints. **Every other counted store** -- rockets, dispensers,
    bombs, and every other aircraft's ATGM pod including the Ka-50's
    Vikhr (`{A6FD14D3...}`, "6 x 9M127 Vikhr" on pylons 1, 4 is
    `6 * 2 == 12`, pylon == hardpoint there) -- is one launcher per
    pylon, so its own "N x" count is simply multiplied by `pylon_count`
    (confirmed: `{6A4B9E69...}`, "20 x S-8KOM", on pylons 3, 4 is
    `20 * 2 == 40` rounds)."""
    if pylon_count <= 0:
        return None
    name = short_weapon_name(clsid)
    match = _LEADING_COUNT_RE.match(name)
    if match is None:
        return None
    per_launcher = int(match["count"])
    # `loadout`'s one call site (`schema.briefing_facts._build_loadout`)
    # is reachable from any aircraft's own loadout, not only the
    # Mi-24P's -- the Convoy Hunt mission's own Ka-50 ownship is the
    # confirmed counter-example (2026-12-08). The halving above is
    # therefore keyed on specific CLSIDs, not an airframe assumption.
    hardpoints = pylon_count // 2 if clsid in _MI24P_PAIRED_ATGM_CLSIDS else pylon_count
    if hardpoints <= 0:
        return None
    return per_launcher * hardpoints


def loadout_display_items(
    pylons: Sequence[str], stations: Sequence[int | None]
) -> list[str]:
    """One line per distinct weapon carried on `pylons` (parallel to
    `stations`, `None` where a station number isn't known): the short
    name with its **total** round/missile count (`total_round_count`,
    substituted for the short name's own per-launcher count -- the pylon
    numbers printed are never changed, only the leading count), followed
    by the pylon numbers it hangs on, in first-pylon order.

    The one shared formatter for both the console brief
    (`service.briefing_text._loadout_lines`) and the LAN page
    (`schema.pilot_brief_page._loadout`) -- lives in `miz`, not `service`
    or `schema`, so both can import it without crossing this project's
    layering direction (same posture `miz.radio_presets` already
    established)."""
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
        display_name = (
            _with_total(name, clsid_for[name], len(numbers)) if numbers else name
        )
        if numbers:
            label = "pylon" if len(numbers) == 1 else "pylons"
            places = ", ".join(str(n) for n in numbers)
            items.append(f"{display_name} ({label} {places})")
        else:
            items.append(display_name)
    return items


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
