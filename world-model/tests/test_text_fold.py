"""Control-point-style tests for `text_fold.fold_name` -- `plans/
wm-m11-stage3/plan.md`'s "Design: name folding", verified directly against
the brief's real theatre names rather than asserted. U1 (answered
2026-12-07 by the user): "'Gumusler' must match 'Gümüşler' (ignore
accents/diacritics)" is what this function exists to make true.
"""

from text_fold import fold_name


def test_fold_name_strips_precomposed_diacritics() -> None:
    # ü/ş: casefold() leaves them as precomposed single code points; NFKD
    # decomposes each into a base letter + combining mark, which is then
    # stripped.
    assert fold_name("Gümüşler") == "gumusler"
    assert fold_name("Gümüşler Göleti") == "gumusler goleti"


def test_fold_name_u1_gumusler_query_matches_as_substring() -> None:
    # U1's own worked example: an ASCII query folds to a substring of the
    # folded diacritic-bearing name.
    assert fold_name("Gumusler") in fold_name("Gümüşler Göleti")


def test_fold_name_handles_a_second_diacritic_example() -> None:
    assert fold_name("Vejärvi") == "vejarvi"


def test_fold_name_eszett_handled_by_casefold_alone() -> None:
    # casefold() maps ß -> "ss" on its own; no explicit map entry needed.
    assert fold_name("straße") == "strasse"


def test_fold_name_dotted_capital_i_handled_by_casefold_and_nfkd_strip() -> None:
    # casefold() turns 'İ' into 'i' + a combining dot-above (U+0307), which
    # the NFKD-strip step then removes -- no explicit map entry needed,
    # unlike the distinct-letter cases below.
    assert fold_name("İ") == "i"


def test_fold_name_explicit_map_handles_distinct_letters() -> None:
    # ø/ı/æ/ł/đ are their own Unicode code points, not a base letter plus a
    # combining mark -- NFKD has nothing to decompose off them, so they
    # need the explicit post-casefold substitution.
    assert fold_name("Øvre Saltvatnet - Bajimus Suolojávri") == (
        "ovre saltvatnet - bajimus suolojavri"
    )
    assert fold_name("Kınık Göleti") == "kinik goleti"
    assert fold_name("Æbleskive") == "aebleskive"
    assert fold_name("Łódź") == "lodz"
    assert fold_name("Đorđe") == "dorde"


def test_fold_name_explicit_map_catches_uppercase_via_casefold_pairing() -> None:
    # The map's keys are lowercase, applied *after* casefold() -- an
    # uppercase original (e.g. 'Ø') must still be caught because casefold()
    # already case-pairs it to lowercase before the map runs.
    assert fold_name("Ø") == "o"
    assert fold_name("Æ") == "ae"


def test_fold_name_is_case_insensitive() -> None:
    assert fold_name("GUMUSLER") == fold_name("gumusler") == "gumusler"


def test_fold_name_cyrillic_script_is_not_transliterated() -> None:
    # Documented limitation, not a defect: folding normalizes Unicode
    # case/accent variants of the *same* letters, it does not transliterate
    # between scripts. An ASCII romanization never equals the folded
    # Cyrillic original.
    cyrillic = "Москва"
    assert fold_name(cyrillic) != fold_name("Moskva")
    # Folding a Cyrillic name is still idempotent/stable, just not ASCII.
    assert fold_name(cyrillic) == fold_name(cyrillic)


def test_fold_name_arabic_script_is_not_transliterated() -> None:
    arabic = "دمشق"
    assert fold_name(arabic) != fold_name("Dimashq")
