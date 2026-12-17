"""`[[BL-B166]]` Amendment 2 (`plans/bl-b166-command-repair/plan.md`): IRSA
letters read by sound wherever a letter is expected.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware."""

from __future__ import annotations

import pytest
from test_likely_template import RULES

from command_matcher import match_transcript
from rule_patterns import match_pattern, parse_pattern, resolve_irsa
from vocabulary import normalize_for_match


def _words(text: str) -> list[str]:
    return normalize_for_match(text).split()


@pytest.mark.parametrize(
    ("heard", "irsa"),
    [
        ("bravo", "bravo"),
        ("alfa", "alpha"),
        ("gulf", "golf"),
        ("mic", "mike"),
        ("juliet", "juliett"),
        ("whisky", "whiskey"),
        ("charly", "charlie"),
        ("leema", "lima"),
        ("yanky", "yankee"),
        ("keylo", "kilo"),
        ("kebec", "quebec"),
        ("siera", "sierra"),
        ("zoolu", "zulu"),
        ("novembre", "november"),
    ],
)
def test_sounds_like_a_letter(heard: str, irsa: str) -> None:
    found = resolve_irsa([heard], 0)
    assert found is not None and found[0] == irsa


@pytest.mark.parametrize(
    "heard",
    ["bearing", "heading", "mark", "from", "the", "and", "five", "to", "distance"],
)
def test_not_a_letter(heard: str) -> None:
    """Measured: no command word and no digit reads as a letter (spelling
    alone scored "bearing"/"tango" 0.5, at the old word-set floor)."""
    assert resolve_irsa([heard], 0) is None


@pytest.mark.parametrize(
    ("heard", "irsa"), [("x-ray", "xray"), ("fox trot", "foxtrot")]
)
def test_two_word_forms(heard: str, irsa: str) -> None:
    found = resolve_irsa(_words(heard), 0)
    assert found == (irsa, 1.0, 2)


def test_stop_word_is_not_read() -> None:
    assert resolve_irsa(["leema"], 0) is not None
    assert resolve_irsa(["leema"], 0, frozenset({"leema"})) is None


def test_snail_with_misheard_letters() -> None:
    elements = parse_pattern(
        "set mark snail <letter1:IRSA> <letter2:IRSA> <digits:snail_digits>"
    )
    assert match_pattern(elements, _words("set mark snail x-ray yanky two nine")) == {
        "letter1": "X",
        "letter2": "Y",
        "digits": "2-9",
    }


def test_bearing_reply_never_sets_a_letter_on_the_exact_path() -> None:
    elements = parse_pattern("snail <letter:IRSA> <digits:snail_digits>")
    assert match_pattern(elements, _words("snail bearing three")) is None


def test_misheard_letter_inside_a_likely_match() -> None:
    result = match_transcript("set mark snake leema victor two nine", RULES)
    assert result.token == "set_mark_snail"
    assert result.slots == {"letter1": "L", "letter2": "V", "digits": "2-9"}
