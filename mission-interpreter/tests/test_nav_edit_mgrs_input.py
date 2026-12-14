"""Tests for `nav_edit.mgrs_input.complete_mgrs` (`plans/
mi-brief-nav-edit/plan.md`): the three accepted shorthand forms, context
fallback, and the refused shapes (`[[U3]]`: only 5+5-digit precision was
named -- a 4/6/8-digit form, or anything with a different shape, is
refused, never guessed-at)."""

from __future__ import annotations

from nav_edit.mgrs_input import complete_mgrs

_CONTEXT = "37S BV 51234 33456"


def test_full_form_passes_through_normalized() -> None:
    assert complete_mgrs("37S BV 51234 33456", None) == "37S BV 51234 33456"


def test_full_form_lowercase_and_extra_whitespace_normalized() -> None:
    assert complete_mgrs("37s  bv   51234  33456", None) == "37S BV 51234 33456"


def test_square_only_form_uses_context_zone_band() -> None:
    assert complete_mgrs("BV 51234 33456", _CONTEXT) == "37S BV 51234 33456"


def test_square_only_form_can_change_the_square() -> None:
    assert complete_mgrs("CW 11111 22222", _CONTEXT) == "37S CW 11111 22222"


def test_digits_only_form_uses_context_zone_band_and_square() -> None:
    assert complete_mgrs("51234 33456", _CONTEXT) == "37S BV 51234 33456"


def test_square_only_form_without_context_is_refused() -> None:
    assert complete_mgrs("BV 51234 33456", None) is None


def test_digits_only_form_without_context_is_refused() -> None:
    assert complete_mgrs("51234 33456", None) is None


def test_digits_only_form_with_malformed_context_is_refused() -> None:
    assert complete_mgrs("51234 33456", "not an mgrs string") is None


def test_four_digit_form_is_refused() -> None:
    # The F10 map's own coarser precision (goal-check answer 6 / U3) --
    # out of Stage 1's scope, refused rather than guessed at a wider box.
    assert complete_mgrs("BV 5123 3345", _CONTEXT) is None


def test_six_digit_form_is_refused() -> None:
    assert complete_mgrs("BV 512345 334567", _CONTEXT) is None


def test_eight_digit_form_is_refused() -> None:
    assert complete_mgrs("BV 51234567 33456789", _CONTEXT) is None


def test_no_space_form_is_refused() -> None:
    assert complete_mgrs("37SBV5123433456", _CONTEXT) is None


def test_garbage_is_refused() -> None:
    assert complete_mgrs("not an mgrs string at all", _CONTEXT) is None


def test_empty_string_is_refused() -> None:
    assert complete_mgrs("", _CONTEXT) is None
