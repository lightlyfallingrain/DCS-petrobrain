"""`[[BL-B166]]` Stage 3 (`plans/bl-b166-command-repair/plan.md`): the repair
hold. Every arrow of the plan's "The hold, as the pilot meets it" diagram,
plus the pure choice/merge/wording in `belief.voice_repair`.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; Petrovich is a simulated crew member.

`partial`/`continuations` here are built by hand in the shape
`audio-adapter`'s `rule_patterns.partial_match`/`continuation_matches`
produce (module independence: body-layer cannot import them)."""

from __future__ import annotations

import io

from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.voice_repair import (
    AMBIGUOUS,
    REPAIR_HEARD_BUFFER_S,
    REPAIR_HOLD_S,
    REPAIR_MAX_ASKS,
    Continuation,
    LeadItem,
    Merged,
    Partial,
    PendingRepair,
    choose_continuation,
    render_repair_ask,
    spoken_name,
)

SNAIL_PARTIAL = Partial(
    rule="set_mark_snail",
    holdable=True,
    missing=("digits",),
    held={"letter1": "C", "letter2": "U"},
    label="rest",
    lead=(
        LeadItem("word", "mark"),
        LeadItem("word", "snail"),
        LeadItem("letter", "C"),
        LeadItem("letter", "U"),
    ),
    garbled=("five", "banana", "won"),
)

FROM_PARTIAL = Partial(
    rule="set_mark_from",
    holdable=True,
    missing=("bearing_deg", "distance"),
    held={"origin_kind": "waypoint", "origin_index": 2, "anchor": "bearing"},
    label="bearing",
    lead=(
        LeadItem("word", "mark"),
        LeadItem("word", "from"),
        LeadItem("word", "waypoint"),
        LeadItem("number", "2"),
    ),
    garbled=("banana",),
)


def _digits(value: str) -> Continuation:
    return Continuation("set_mark_snail", {"digits": value}, ("digits",), 1.0)


class _Console(CrewConsole):
    """Records dispatched commands instead of running rule handlers."""

    def __init__(self) -> None:
        super().__init__(store=ContactStore())
        self.output = io.StringIO()
        self.dispatched: list[tuple[str, dict[str, int | str] | None]] = []
        self.rows: list[dict[str, object]] = []
        self.transcript_log = self.rows.append

    def handle_command(  # type: ignore[override]
        self,
        token: str,
        now_sim: float,
        slots: dict[str, int | str] | None = None,
        correlation_id: str | None = None,
        ptt_release_wall: float | None = None,
    ) -> list[str]:
        if token == "say_again":
            return super().handle_command(token, now_sim, slots, correlation_id)
        self.dispatched.append((token, slots))
        return ["Mark 4."]


def _say(
    console: _Console,
    text: str,
    now: float,
    *,
    token: str | None = None,
    partial: Partial | None = None,
    continuations: tuple[Continuation, ...] = (),
    addressed: bool = False,
    confidence: float = 0.85,
) -> list[str]:
    return console.handle_transcript(
        text,
        confidence,
        token,
        1.0 if token else 0.0,
        token is not None or partial is not None,
        False,
        now,
        addressed=addressed,
        partial=partial,
        continuations=continuations,
    )


def _held(now: float = 10.0) -> _Console:
    console = _Console()
    lines = _say(
        console,
        "set mark snail charlie uniform five banana won",
        now,
        partial=SNAIL_PARTIAL,
    )
    assert lines == ["Mark snail charlie uniform, say again rest."]
    return console


class TestPure:
    def test_ask_wording(self) -> None:
        assert render_repair_ask(SNAIL_PARTIAL.lead, "rest", True) == (
            "Mark snail charlie uniform, say again rest."
        )
        assert render_repair_ask(FROM_PARTIAL.lead, "bearing", True) == (
            "Mark from waypoint 2, say again bearing."
        )
        assert render_repair_ask((), "heading", False) == "Say again heading."

    def test_metres_and_digits_read_back(self) -> None:
        lead = (LeadItem("metres", "2000"), LeadItem("digits", "5-3"))
        assert render_repair_ask(lead, "rest", True) == (
            "2 kilometres 5 3, say again rest."
        )

    def test_spoken_name(self) -> None:
        assert spoken_name("bearing_deg") == "bearing"
        assert spoken_name("origin_index") == "origin"

    def test_group_replaced_whole(self) -> None:
        """E3: "5 3 1" after "C U 5 … say again rest" is C U 5-3-1, never
        C U 5-5-3-1."""
        pending = PendingRepair(
            "set_mark_snail",
            {"letter1": "C", "letter2": "U"},
            ("digits",),
            "rest",
            (),
            "",
            1,
            99.0,
        )
        merged = choose_continuation(pending, (_digits("5-3-1"),))
        assert isinstance(merged, Merged)
        assert merged.slots == {"letter1": "C", "letter2": "U", "digits": "5-3-1"}
        assert merged.missing == ()

    def test_reply_must_cover_the_asked_part(self) -> None:
        pending = PendingRepair(
            "set_mark_from",
            dict(FROM_PARTIAL.held),
            ("bearing_deg", "distance"),
            "bearing",
            (),
            "",
            1,
            99.0,
        )
        origin_only = Continuation(
            "set_mark_from", {"origin_index": 315}, ("origin_index",), 1.0
        )
        assert choose_continuation(pending, (origin_only,)) is None
        other_rule = Continuation("orbit", {"bearing_deg": 315}, ("bearing_deg",), 1.0)
        assert choose_continuation(pending, (other_rule,)) is None

    def test_later_values_are_kept(self) -> None:
        """User's "bearing 3 1 5" reply keeps the held distance."""
        pending = PendingRepair(
            "set_mark_from",
            {**FROM_PARTIAL.held, "distance": 2000},
            ("bearing_deg",),
            "bearing",
            (),
            "",
            1,
            99.0,
        )
        reply = Continuation(
            "set_mark_from",
            {"anchor": "bearing", "bearing_deg": 315},
            ("anchor", "bearing_deg"),
            1.0,
        )
        merged = choose_continuation(pending, (reply,))
        assert isinstance(merged, Merged)
        assert merged.slots["distance"] == 2000
        assert merged.slots["bearing_deg"] == 315

    def test_two_readings_is_ambiguous(self) -> None:
        pending = PendingRepair(
            "set_mark_snail",
            {"letter1": "C"},
            ("letter2", "digits"),
            "rest",
            (),
            "",
            1,
            99.0,
        )
        a = Continuation(
            "set_mark_snail",
            {"letter2": "U", "digits": "5"},
            ("letter2", "digits"),
            1.0,
        )
        b = Continuation(
            "set_mark_snail",
            {"letter2": "V", "digits": "5"},
            ("letter2", "digits"),
            1.0,
        )
        assert choose_continuation(pending, (a, b)) == AMBIGUOUS


class TestTheHold:
    def test_bare_digits_complete_the_command(self) -> None:
        console = _held()
        lines = _say(console, "five three one", 12.0, continuations=(_digits("5-3-1"),))
        assert lines == ["Mark 4."]
        assert console.dispatched == [
            ("set_mark_snail", {"letter1": "C", "letter2": "U", "digits": "5-3-1"})
        ]
        assert console._pending_repair is None

    def test_reply_also_read_as_another_command_still_fills(self) -> None:
        """ "three one five" also resolves to a legacy scan; inside a hold,
        filling the asked part wins."""
        console = _held()
        _say(
            console,
            "three one five",
            12.0,
            token="scan_bearing_deg",
            continuations=(_digits("3-1-5"),),
        )
        assert console.dispatched[0][0] == "set_mark_snail"

    def test_window_counts_from_the_heard_ask(self) -> None:
        console = _held(now=10.0)
        pending = console._pending_repair
        assert pending is not None
        assert pending.expires_sim == (
            console.scheduler.busy_until_sim + REPAIR_HEARD_BUFFER_S + REPAIR_HOLD_S
        )
        assert pending.expires_sim > 10.0 + REPAIR_HOLD_S

    def test_expired_hold_drops_silently(self) -> None:
        console = _held()
        pending = console._pending_repair
        assert pending is not None
        late = pending.expires_sim + 0.1
        lines = _say(console, "five three one", late, continuations=(_digits("5-3-1"),))
        assert console.dispatched == []
        assert console._pending_repair is None
        assert lines == ["Say again?"]  # an orphan reply, today's answer
        assert any(r.get("reason") == "expired" for r in console.rows)

    def test_still_missing_asks_for_what_is_left(self) -> None:
        console = _Console()
        _say(
            console,
            "set mark from waypoint two bearing banana",
            10.0,
            partial=FROM_PARTIAL,
        )
        reply = Continuation(
            "set_mark_from",
            {"anchor": "bearing", "bearing_deg": 315},
            ("anchor", "bearing_deg"),
            1.0,
        )
        lines = _say(console, "bearing three one five", 12.0, continuations=(reply,))
        assert lines == ["Mark from waypoint 2, say again distance."]
        pending = console._pending_repair
        assert pending is not None and pending.missing == ("distance",)
        assert pending.asks == 1  # progress, not a failed ask

    def test_unrecognised_reply_reasks_then_gives_up(self) -> None:
        console = _held()
        assert _say(console, "subs by www", 12.0) == [
            "Mark snail charlie uniform, say again rest."
        ]
        assert REPAIR_MAX_ASKS == 2
        assert _say(console, "fight tree run", 14.0) == ["Say again?"]
        assert console._pending_repair is None

    def test_other_command_ends_the_hold(self) -> None:
        """Q2: "speed 200" during a hold ends it and is handled normally."""
        console = _held()
        lines = _say(console, "speed two hundred", 12.0, token="set_speed")
        assert console._pending_repair is None
        assert console.dispatched == [("set_speed", None)]
        assert lines == ["Mark 4."]

    def test_addressed_ends_the_hold(self) -> None:
        console = _held()
        _say(console, "petrovich what is that", 12.0, addressed=True)
        assert console._pending_repair is None

    def test_disregard_drops_only_the_hold(self) -> None:
        console = _held()
        lines = _say(console, "disregard", 12.0, token="cancel_nevermind")
        assert lines == ["Copy."]
        assert console._pending_repair is None
        assert console.dispatched == []

    def test_bare_cancel_drops_only_the_hold(self) -> None:
        """U4: bare "cancel" is `cancel_task` today; in a hold it must not
        also stop a running task."""
        console = _held()
        lines = _say(console, "Cancel.", 12.0, token="cancel_task")
        assert lines == ["Copy."]
        assert console.dispatched == []

    def test_pilot_say_again_repeats_ask_and_restarts_window(self) -> None:
        console = _held(now=10.0)
        first = console._pending_repair
        assert first is not None
        lines = _say(console, "say again", 15.0, token="say_again")
        assert lines == ["Mark snail charlie uniform, say again rest."]
        second = console._pending_repair
        assert second is not None
        assert second.expires_sim > first.expires_sim
        assert second.asks == first.asks

    def test_same_command_again_merges_attempts(self) -> None:
        console = _held()
        again = Partial(
            rule="set_mark_snail",
            holdable=True,
            missing=("letter2", "digits"),
            held={"letter1": "C", "digits": "5-3-1"},
            label="rest",
            lead=SNAIL_PARTIAL.lead,
            garbled=(),
        )
        lines = _say(
            console, "set mark snail charlie banana five three one", 12.0, partial=again
        )
        assert lines == ["Mark 4."]
        assert console.dispatched == [
            ("set_mark_snail", {"letter1": "C", "letter2": "U", "digits": "5-3-1"})
        ]


class TestNoHoldOpen:
    def test_short_rule_names_the_part(self) -> None:
        console = _Console()
        short = Partial(
            "turn_heading",
            False,
            ("heading_deg",),
            {"verb": "turn"},
            "heading",
            (),
            ("tree",),
        )
        assert _say(console, "turn heading tree", 10.0, partial=short) == [
            "Say again heading."
        ]
        assert console._pending_repair is None

    def test_never_guess_keeps_say_again(self) -> None:
        console = _Console()
        partial = Partial("select_target", True, ("clock",), {}, "target", (), ())
        assert _say(console, "select target banana", 10.0, partial=partial) == [
            "Say again?"
        ]
        assert console._pending_repair is None

    def test_low_confidence_keeps_say_again(self) -> None:
        console = _Console()
        lines = _say(
            console,
            "set mark snail charlie uniform",
            10.0,
            partial=SNAIL_PARTIAL,
            confidence=0.1,
        )
        assert lines == ["Say again?"]
        assert console._pending_repair is None

    def test_ask_is_logged_with_the_garbled_words(self) -> None:
        console = _held()
        row = next(r for r in console.rows if r["disposition"] == "repair_ask")
        assert row["garbled"] == ["five", "banana", "won"]
        assert row["rule"] == "set_mark_snail"


class TestWireParse:
    """`body._parse_partial`/`_parse_continuations` -- the boundary checks."""

    def test_good_partial(self) -> None:
        from body import _parse_partial

        parsed = _parse_partial(
            {
                "rule": "set_mark_snail",
                "holdable": True,
                "missing": ["digits"],
                "held": {"letter1": "C"},
                "label": "rest",
                "lead": [{"kind": "letter", "text": "C"}],
                "garbled": ["banana"],
            }
        )
        assert parsed is not None
        assert parsed.lead == (LeadItem("letter", "C"),)

    def test_malformed_partial_is_dropped(self) -> None:
        from body import _parse_partial

        base: dict[str, object] = {
            "rule": "r",
            "holdable": True,
            "missing": ["x"],
            "held": {},
            "label": "x",
            "lead": [],
        }
        assert _parse_partial(base) is not None
        for key, bad in (
            ("holdable", "yes"),
            ("missing", []),
            ("held", {"a": [1]}),
            ("held", {"a": True}),
            ("label", "x" * 500),
            ("lead", [{"kind": "html", "text": "x"}]),
            ("lead", [{"kind": "number", "text": "12a"}]),
        ):
            assert _parse_partial({**base, key: bad}) is None, key
        assert _parse_partial("nope") is None

    def test_non_finite_ratio_is_skipped(self) -> None:
        from body import _parse_continuations

        good = {"rule": "r", "slots": {"d": "5"}, "covers": ["d"], "ratio": 1.0}
        parsed = _parse_continuations(
            [
                good,
                {**good, "ratio": float("nan")},
                {**good, "ratio": float("inf")},
                {**good, "ratio": float("-inf")},
                {**good, "ratio": 2.0},
                {**good, "covers": []},
                "junk",
            ]
        )
        assert len(parsed) == 1
        assert _parse_continuations(None) == ()


class TestReviewRound1:
    def test_faint_completing_reply_keeps_the_hold(self) -> None:
        """Review fix 1 (E8): a reply under `CONFIRM_FLOOR` that would
        complete the command is not acted on and does not drop the hold."""
        console = _held()
        lines = _say(
            console,
            "five three one",
            12.0,
            continuations=(_digits("5-3-1"),),
            confidence=0.1,
        )
        assert lines == ["Mark snail charlie uniform, say again rest."]
        assert console.dispatched == []
        pending = console._pending_repair
        assert pending is not None and pending.asks == 2

    def test_merge_into_confirm_band_carries_merged_slots(self) -> None:
        """Co-moving row: confirm band after a merge -> pending confirmation
        with the *merged* slots, hold cleared."""
        console = _held()
        lines = _say(
            console,
            "five three one",
            12.0,
            continuations=(_digits("5-3-1"),),
            confidence=0.35,
        )
        assert lines[0].endswith("confirm?")
        assert console._pending_repair is None
        confirmation = console._pending_confirmation
        assert confirmation is not None
        assert confirmation.token == "set_mark_snail"
        assert confirmation.slots == {"letter1": "C", "letter2": "U", "digits": "5-3-1"}

    def test_faint_partial_reply_fills_nothing(self) -> None:
        """Review round 2: a faint reply that would fill only part of the
        command is not stored either."""
        console = _Console()
        _say(
            console,
            "set mark from waypoint two bearing banana",
            10.0,
            partial=FROM_PARTIAL,
        )
        reply = Continuation(
            "set_mark_from",
            {"anchor": "bearing", "bearing_deg": 315},
            ("anchor", "bearing_deg"),
            1.0,
        )
        _say(
            console,
            "bearing three one five",
            12.0,
            continuations=(reply,),
            confidence=0.1,
        )
        pending = console._pending_repair
        assert pending is not None
        assert "bearing_deg" not in pending.held
        assert pending.missing == ("bearing_deg", "distance")
