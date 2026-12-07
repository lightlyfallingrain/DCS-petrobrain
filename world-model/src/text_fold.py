"""`fold_name()`: the single accent-/case-folding function shared by build
time (`store.writer.insert_features`, which computes and stores
`feature.name_ascii`) and query time (`query.search.find_place_by_name`,
which folds the caller's search text into the same space) -- a stored name
and a search string are then always compared in identical terms, never a
mix of folded and unfolded text.

`U1` (`plans/wm-m11-stage3/plan.md`, answered 2026-12-07 by the user,
verbatim: *"'Gumusler' must match 'Gümüşler' (ignore accents/
diacritics)"*) requires an ASCII query to match a name that differs from it
only by case or by diacritics. `casefold()` alone folds case and a few
ligatures (`ß` -> `ss`) but leaves precomposed accented letters (`ü`, `ş`,
`ä`, ...) untouched; NFKD-decomposing a casefolded string splits each of
those into a base ASCII letter plus a separate combining-mark character,
which this function then strips. Five letters are distinct Unicode code
points rather than a base letter plus a combining mark, so NFKD has
nothing to decompose off them -- `ø`/`ı`/`æ`/`ł`/`đ` get an explicit
post-casefold substitution instead (verified directly against each of
these, not asserted; see the plan's "Design: name folding"):

    'Gümüşler'.casefold()          -> 'gümüşler'   (already case-folded)
    NFKD + strip combining marks   -> 'gumusler'    (ü, ş decompose)
    'straße'.casefold()            -> 'strasse'     (casefold alone, no map)
    'İ'.casefold()                 -> 'i' + U+0307   (combining dot above,
                                                        stripped by NFKD+strip)
    'Ø'.casefold()                 -> 'ø'            (case-pair, then mapped)
    'ø' (lowercase already)        -> stays 'ø'      (map catches it too)

**What this does not cover, stated plainly**: Cyrillic and Arabic names
cannot match an ASCII query under any folding scheme -- folding normalizes
Unicode case/accent variants of the *same* letters, it does not
transliterate between scripts. See the plan's "Design: name folding" for
why that gap is accepted rather than built here, and
`tests/test_text_fold.py` for a Cyrillic negative case that documents it
rather than silently assuming it.

**Residual risk**: `_EXPLICIT_FOLD_MAP` and the algorithm below live in
code, but `feature.name_ascii` is *stored*, computed once at build time
(`store.writer.insert_features`). Changing this function later does not
retroactively re-fold an existing store's stored values -- there is no
separate version counter for this content alone. If this function ever
changes, `store.schema.SCHEMA_VERSION` must be bumped by hand to force a
rebuild (see that module's version-4 note).
"""

import unicodedata

#: Letters that are their own distinct Unicode code points, not a base
#: letter plus a combining mark -- so NFKD decomposition has nothing to
#: strip off them, unlike ü/ş/ä/ß/İ, which `casefold()` and NFKD already
#: handle correctly on their own (see the module docstring). Applied
#: *after* `casefold()`, so each lowercase key also catches the uppercase
#: original (`casefold()` already lowered/case-paired it, e.g. 'Ø' -> 'ø').
#: Icelandic þ/ð are the same category and deliberately left unmapped -- no
#: current DCS theatre uses them; adding them later is a one-line change.
_EXPLICIT_FOLD_MAP: dict[str, str] = {
    "ø": "o",
    "ı": "i",
    "æ": "ae",
    "ł": "l",
    "đ": "d",
}


def fold_name(text: str) -> str:
    """Fold `text` into an accent-/case-insensitive ASCII-ish comparison
    space: `casefold()`, then `_EXPLICIT_FOLD_MAP` substitution, then NFKD
    normalization with combining marks stripped. Used identically at build
    time (on `feature.name`, stored as `feature.name_ascii`) and at query
    time (on the caller's search text) -- never call this on one side only,
    or the two will compare in different spaces."""
    folded = text.casefold()
    for letter, replacement in _EXPLICIT_FOLD_MAP.items():
        folded = folded.replace(letter, replacement)
    decomposed = unicodedata.normalize("NFKD", folded)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))
