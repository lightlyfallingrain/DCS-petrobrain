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

#: ATGM/AGM/AAM missile-pod shape (`{2x9M120_Ataka_V}` and siblings) --
#: `"<N> x <missile name>( <NATO reporting name>)? - (ATGM|AGM|AAM), ..."`.
_MISSILE_POD_RE = re.compile(
    r"^(?P<count>\d+)\s*x\s+(?P<name>[\w.-]+(?:\s+\w+)?)\s*"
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
