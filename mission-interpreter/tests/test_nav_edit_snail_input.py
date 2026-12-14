"""`nav_edit.snail_input.complete_snail` (user, 2026-12-11)."""

import pytest

from nav_edit.snail_input import complete_snail

_CONTEXT = "37S CU 72728 21106"


@pytest.mark.parametrize(
    ("raw", "full"),
    [
        ("37S CU 5-8-2", "37S CU 5-8-2"),
        ("CU 5-8-2", "37S CU 5-8-2"),
        ("cu 5 - 8 - 2", "37S CU 5-8-2"),
        ("DU 9", "37S DU 9"),
        ("CU 1-2-3-4-5-6-7-8-9-1", "37S CU 1-2-3-4-5-6-7-8-9-1"),
    ],
)
def test_accepted_forms(raw: str, full: str) -> None:
    assert complete_snail(raw, _CONTEXT) == full


@pytest.mark.parametrize(
    "raw",
    ["", "5-8-2", "CU", "CU 0-1", "CU 5-8-2-1-1-1-1-1-1-1-1", "37S CU 72728 21106"],
)
def test_refused_forms(raw: str) -> None:
    assert complete_snail(raw, _CONTEXT) is None


def test_short_form_needs_context() -> None:
    assert complete_snail("CU 5-8-2", None) is None
