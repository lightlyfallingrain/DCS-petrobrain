"""Target selection: group first, then the believed most dangerous unit;
the "Which one?" question and "group N"; the mark frame, the spoken range,
the asks.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; targets are simulated mission units.

The console tests stub the store, the scope and `describe_contact`: what is
under test is the choice and the dialogue, not perception or grouping."""

from __future__ import annotations

import io
import math
from collections.abc import Mapping
from types import SimpleNamespace
from typing import Any

import pytest
from shipped_rules import install_rules

import belief.crew_console as crew_console_module
from belief.contacts import ContactStore
from belief.crew_console import CrewConsole, ReportScope
from belief.target_choice import (
    MAX_OPTIONS,
    TARGET_MARK_RADIUS_M,
    Candidate,
    Choice,
    Selected,
    choose,
    iff_rank,
)
from belief.tasks import TaskStore


def _cand(
    cid: str, group: str, near: float, danger: float = 0.0, iff: int = 2
) -> Candidate:
    return Candidate(cid, group, iff, danger, near)


class TestRanking:
    def test_most_dangerous_unit_in_the_group_not_the_nearest(self) -> None:
        """Goal check finding 1: the truck in front of the Shilka."""
        outcome = choose(
            [_cand("truck", "g", 1600.0), _cand("zsu", "g", 1700.0, 2500.0)]
        )
        assert outcome == Selected("zsu")

    def test_iff_order(self) -> None:
        def facts(verdict: str | None, hostile: bool = False) -> dict[str, object]:
            return (
                {}
                if verdict is None
                else {"iff": {"verdict": verdict, "hostile": hostile}}
            )

        ranks = [
            iff_rank(facts("enemy", hostile=True)),
            iff_rank(facts("enemy")),
            iff_rank(facts(None)),
            iff_rank(facts("neutral")),
            iff_rank(facts("friendly")),
        ]
        assert ranks == sorted(ranks)
        assert len(set(ranks)) == 5

    def test_a_better_iff_rank_decides_without_asking(self) -> None:
        """An enemy truck group beats a no-verdict ZSU group outright."""
        outcome = choose(
            [
                _cand("truck", "a", 3000.0, iff=1),
                _cand("zsu", "b", 1000.0, 2500.0, iff=2),
            ]
        )
        assert outcome == Selected("truck")

    def test_friendly_only_when_nothing_else(self) -> None:
        assert choose([_cand("friend", "a", 500.0, iff=4)]) == Selected("friend")
        assert choose(
            [_cand("friend", "a", 500.0, iff=4), _cand("neutral", "b", 9000.0, iff=3)]
        ) == Selected("neutral")

    def test_nobody_dangerous_falls_back_to_nearest(self) -> None:
        """Q5: nearest member, no question."""
        outcome = choose([_cand("far", "a", 4000.0), _cand("near", "b", 1000.0)])
        assert outcome == Selected("near")

    def test_dangerous_but_farther_asks_most_dangerous_first(self) -> None:
        """Q6: "which one?" when the top group is not the nearest."""
        outcome = choose(
            [_cand("trucks", "a", 1000.0), _cand("zsu", "b", 2500.0, 2500.0)]
        )
        assert outcome == Choice(("zsu", "trucks"))

    def test_at_most_three_options_and_the_nearest_is_among_them(self) -> None:
        candidates = [
            _cand("sam", "a", 5000.0, 10000.0),
            _cand("zsu", "b", 4000.0, 2500.0),
            _cand("shilka2", "c", 4500.0, 2000.0),
            _cand("ifv", "d", 3500.0, 1000.0),
            _cand("trucks", "e", 800.0),
        ]
        outcome = choose(candidates)
        assert isinstance(outcome, Choice)
        assert len(outcome.contact_ids) == MAX_OPTIONS
        assert outcome.contact_ids[:2] == ("sam", "zsu")
        assert outcome.contact_ids[-1] == "trucks"

    def test_nothing_fits(self) -> None:
        assert choose([]) is None


# --- console glue ---------------------------------------------------------


def _facts(
    cid: str,
    range_m: float,
    xz: tuple[float, float] = (0.0, 0.0),
    value: str = "OP_TRUCK",
    iff: Mapping[str, object] | None = None,
) -> dict[str, object]:
    facts: dict[str, object] = {
        "id": cid,
        "relative_now": {"range_m": range_m, "bearing_deg": 0.0, "clock_position": 12},
        "position": {"dcs": {"x": xz[0], "z": xz[1]}},
        "classification": {"value": value, "level": "class"},
    }
    if iff is not None:
        facts["iff"] = dict(iff)
    return facts


class _Console(CrewConsole):
    def __init__(
        self,
        facts: list[dict[str, object]],
        groups: Mapping[str, str],
        danger: Mapping[str, float],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        store = ContactStore()
        super().__init__(store=store, tasks=TaskStore())
        self.output = io.StringIO()
        self.enrichment = SimpleNamespace()  # type: ignore[assignment]
        self._test_facts = facts
        self.selected: list[str] = []
        by_id = {str(f["id"]): f for f in facts}
        monkeypatch.setattr(
            store,
            "group_for_contact",
            lambda cid: SimpleNamespace(id=groups[cid]) if cid in groups else None,
        )
        monkeypatch.setattr(
            store, "contact", lambda cid: SimpleNamespace(classification=cid)
        )
        monkeypatch.setattr(
            crew_console_module,
            "_envelope_for",
            lambda classification: (
                SimpleNamespace(range_max_m=danger[classification])
                if danger.get(classification)
                else None
            ),
        )
        monkeypatch.setattr(
            crew_console_module,
            "describe_contact",
            lambda store, cid, now, enrichment=None: {"facts": by_id[cid]},
        )

    def _report_scope(self, now_sim: float, **_: Any) -> ReportScope:  # type: ignore[override]
        return ReportScope(
            facts=list(self._test_facts), direction_label=None, rear_hemisphere=False
        )

    def _select_contact(  # type: ignore[override]
        self,
        now_sim: float,
        contact_id: str,
        descriptor: str | None,
        correlation_id: str | None,
    ) -> list[str]:
        self.selected.append(contact_id)
        return [f"Target {contact_id}."]


def _mixed(monkeypatch: pytest.MonkeyPatch) -> _Console:
    """Trucks near (group a), a ZSU at mid distance (group b), no verdicts."""
    return _Console(
        [_facts("trucks", 1000.0), _facts("zsu", 2500.0, value="ZSU-23-4 Shilka")],
        {"trucks": "a", "zsu": "b"},
        {"zsu": 2500.0},
        monkeypatch,
    )


class TestQuestion:
    def test_asks_and_group_n_selects(self, monkeypatch: pytest.MonkeyPatch) -> None:
        console = _mixed(monkeypatch)
        install_rules(console)
        lines = console.handle_command("select_target", 10.0, slots={"clock": 12})
        assert lines[0].startswith("Which one? Group 1, ")
        assert (
            "mid distance" in lines[0] and "Group 2" in lines[0] and "near" in lines[0]
        )
        assert console.selected == []
        assert console.handle_command("choose_group", 12.0, slots={"option": 2}) == [
            "Target trucks."
        ]
        assert console._pending_target_choice is None

    def test_option_not_offered_keeps_the_question(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        console = _mixed(monkeypatch)
        install_rules(console)
        console.handle_command("select_target", 10.0, slots={"clock": 12})
        assert console.handle_command("choose_group", 12.0, slots={"option": 3}) == [
            "Say again?"
        ]
        assert console._pending_target_choice is not None
        assert console.handle_command("choose_group", 13.0, slots={"option": 1}) == [
            "Target zsu."
        ]

    def test_group_n_with_no_question(self, monkeypatch: pytest.MonkeyPatch) -> None:
        console = _mixed(monkeypatch)
        install_rules(console)
        assert console.handle_command("choose_group", 1.0, slots={"option": 1}) == [
            "Say again?"
        ]

    def test_other_command_drops_it(self, monkeypatch: pytest.MonkeyPatch) -> None:
        console = _mixed(monkeypatch)
        install_rules(console)
        console.handle_command("select_target", 10.0, slots={"clock": 12})
        console.handle_command("report_all", 11.0)
        assert console._pending_target_choice is None

    def test_expiry_is_silent(self, monkeypatch: pytest.MonkeyPatch) -> None:
        console = _mixed(monkeypatch)
        install_rules(console)
        console.handle_command("select_target", 10.0, slots={"clock": 12})
        pending = console._pending_target_choice
        assert pending is not None
        late = pending.expires_sim + 0.1
        assert console.handle_command("choose_group", late, slots={"option": 1}) == [
            "Say again?"
        ]
        assert console.selected == []

    def test_say_again_repeats_and_restarts(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        console = _mixed(monkeypatch)
        install_rules(console)
        question = console.handle_command("select_target", 10.0, slots={"clock": 12})
        first = console._pending_target_choice
        assert first is not None
        assert console.handle_command("say_again", 15.0) == question
        second = console._pending_target_choice
        assert second is not None and second.expires_sim > first.expires_sim

    def test_disregard_drops_it(self, monkeypatch: pytest.MonkeyPatch) -> None:
        console = _mixed(monkeypatch)
        install_rules(console)
        console.handle_command("select_target", 10.0, slots={"clock": 12})
        lines = console.handle_transcript(
            "disregard", 0.9, "cancel_nevermind", 1.0, True, False, 12.0
        )
        assert lines == ["Copy."]
        assert console._pending_target_choice is None

    def test_no_question_when_the_nearest_is_also_the_most_dangerous(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        console = _Console(
            [_facts("zsu", 1000.0), _facts("trucks", 2500.0)],
            {"trucks": "a", "zsu": "b"},
            {"zsu": 2500.0},
            monkeypatch,
        )
        install_rules(console)
        assert console.handle_command("select_target", 10.0, slots={"clock": 12}) == [
            "Target zsu."
        ]


class TestWhere:
    def test_spoken_range_keeps_units_within_tolerance(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        console = _Console(
            [_facts("near", 900.0), _facts("fits", 2300.0), _facts("far", 3500.0)],
            {"near": "a", "fits": "b", "far": "c"},
            {},
            monkeypatch,
        )
        install_rules(console)
        assert console.handle_command(
            "select_target", 10.0, slots={"clock": 12, "range_km": 2}
        ) == ["Target fits."]

    def test_spoken_range_with_nothing_inside(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        console = _Console([_facts("far", 9000.0)], {}, {}, monkeypatch)
        install_rules(console)
        lines = console.handle_command(
            "select_target", 10.0, slots={"clock": 12, "range_km": 2}
        )
        assert console.selected == []
        assert lines and "Target" not in lines[0]

    def test_mark_frame(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """North east of mark 3 (at 0, 0; DCS x north, z east), within 5 km."""
        d = 2000.0 / math.sqrt(2.0)
        console = _Console(
            [
                _facts("ne", 6000.0, xz=(d, d)),
                _facts("sw", 1000.0, xz=(-d, -d)),
                _facts(
                    "ne_far", 9000.0, xz=(TARGET_MARK_RADIUS_M, TARGET_MARK_RADIUS_M)
                ),
            ],
            {},
            {},
            monkeypatch,
        )
        install_rules(console)
        console.mark_position = lambda n: (0.0, 0.0) if n == 3 else None
        assert console.handle_command(
            "select_target", 10.0, slots={"mark": 3, "mark_sector": "northeast"}
        ) == ["Target ne."]

    def test_unknown_mark(self, monkeypatch: pytest.MonkeyPatch) -> None:
        console = _Console([_facts("ne", 6000.0)], {}, {}, monkeypatch)
        install_rules(console)
        console.mark_position = lambda n: None
        assert console.handle_command(
            "select_target", 10.0, slots={"mark": 7, "mark_sector": "northeast"}
        ) == ["Unable, no mark 7."]


class TestAsks:
    @pytest.mark.parametrize(
        ("unheard", "line"),
        [("where", "Say again where."), ("class", "Say again class.")],
    )
    def test_misheard_part(
        self, unheard: str, line: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        console = _mixed(monkeypatch)
        install_rules(console)
        assert console.handle_command(
            "select_target", 10.0, slots={"clock": 12, "unheard": unheard}
        ) == [line]
        assert console.selected == []


def test_question_and_readback_are_each_spoken_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review of the glue: `handle_command`'s tail speaks what a handler
    returns -- the question must not be spoken twice, and the readback after
    "group N" must be spoken at all."""
    console = _mixed(monkeypatch)
    install_rules(console)
    question = console.handle_command("select_target", 10.0, slots={"clock": 12})[0]
    console.handle_command("choose_group", 12.0, slots={"option": 2})
    assert isinstance(console.output, io.StringIO)
    spoken = console.output.getvalue().splitlines()
    assert spoken.count(question) == 1
    assert spoken.count("Target trucks.") == 1
