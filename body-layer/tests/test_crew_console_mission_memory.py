"""`CrewConsole`'s `mark_here`/`mark_target` dispatch -- BL-8 Stage 3,
ported onto Lua rules + `rules.actions.MarkActionOps` by `plans/
set-mark/plan.md` Stage 5. `mark_here_fn`/`mark_target_fn` (plain
injected closures) are gone; both tokens now reach `handle_command`
through `enabled_rule_ids` like every other ported command
(`turn_heading_relative`'s own precedent), so these tests fake
`console.rule_runner` the same way `test_crew_console_rules.py` does --
a real Lua sandbox belongs to `test_rules_mark_action.py` instead.
`tests/test_mission_memory_marks.py` covers the write path's own real
logic; `tests/test_mark_fn_theatre.py` covers `body._mark_ops_fn`'s live
`runner.theatre` read."""

from __future__ import annotations

from belief.contacts import ContactStore
from belief.crew_console import CrewConsole
from belief.tasks import TaskStore


def _console_with_mark_rule(
    rule_runner: object, *, tasks: TaskStore | None = None
) -> CrewConsole:
    console = CrewConsole(store=ContactStore(), tasks=tasks)
    console.rule_runner = rule_runner  # type: ignore[assignment]
    console.set_enabled_rule_ids(frozenset({"mark_here", "mark_target"}))
    return console


def test_mark_here_dispatches_through_the_rule_runner() -> None:
    calls: list[float] = []

    def rule_runner(
        token: str, slots: dict[str, int | str] | None
    ) -> tuple[list[str], bool]:
        assert token == "mark_here"
        calls.append(0.0)
        return (["mark 1."], False)

    console = _console_with_mark_rule(rule_runner)
    lines = console.handle_command("mark_here", now_sim=5.0)
    assert lines == ["mark 1."]
    assert calls == [0.0]


def test_mark_here_unrecognised_rule_id_is_not_dispatched() -> None:
    """`mark_here` with no rule enabled at all (e.g. a load failure) is
    the generic "no dispatch behaviour" case, not a bespoke mission-
    memory message -- `CrewConsole` no longer knows anything about
    mission memory directly (Decision 1)."""
    console = CrewConsole(store=ContactStore())
    lines = console.handle_command("mark_here", now_sim=0.0)
    assert lines == []


def test_mark_target_dispatches_through_the_rule_runner() -> None:
    tasks = TaskStore()
    tasks.create(
        kind="attack_target",
        area=None,
        created_sim=0.0,
        deadline_sim=1e9,
        reason="test",
        contact_id="CONTACT_7",
    )
    calls: list[tuple[str, float]] = []

    def rule_runner(
        token: str, slots: dict[str, int | str] | None
    ) -> tuple[list[str], bool]:
        assert token == "mark_target"
        calls.append(("CONTACT_7", 3.0))
        return (["mark 1."], False)

    console = _console_with_mark_rule(rule_runner, tasks=tasks)
    lines = console.handle_command("mark_target", now_sim=3.0)
    assert lines == ["mark 1."]
    assert calls == [("CONTACT_7", 3.0)]


def test_mark_rule_dispatch_is_not_deferred_by_the_busy_channel() -> None:
    """**Known, flagged behaviour change** (`plans/set-mark/plan.md`
    Stage 5 implementation report): before this plan, `mark_target`'s
    own readback was explicitly deferred through `_speak_or_defer` while
    `CalloutScheduler.busy_until_sim` modeled the channel busy --
    `body-layer/CLAUDE.md`'s "Every positional readback is deferred..."
    paragraph names it by name, alongside `select_target`/`step`/
    `follow`/`watch_nearest`/the `report` family. The Lua-rule dispatch
    path (`handle_command`'s `elif token in self.enabled_rule_ids`
    branch) has no equivalent generic deferral for an `"always"`-
    category rule -- only `flight_control*` categories get one, through
    a different mechanism (`pending_flight_readback_lines`). This test
    pins that `lines` are spoken immediately regardless of
    `scheduler.busy_until_sim`, so a future change to add deferral here
    is a deliberate decision, not an accidental revert of this pin."""

    def rule_runner(
        token: str, slots: dict[str, int | str] | None
    ) -> tuple[list[str], bool]:
        return (["mark 1."], False)

    console = _console_with_mark_rule(rule_runner)
    console.scheduler.busy_until_sim = 1000.0
    lines = console.handle_command("mark_here", now_sim=5.0)
    assert lines == ["mark 1."]
    assert console._pending_positional_replies == []
