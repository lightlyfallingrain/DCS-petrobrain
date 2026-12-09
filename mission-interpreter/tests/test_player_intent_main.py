"""Test for `player_intent.main`'s `--emit-compact` flag (MI-6,
`plans/mi6-runtime-compilation/plan.md`, Implementation Plan stage 4).

`main()` itself constructs real `WorldModelClient`/`OllamaClient` instances
against live network endpoints with no injection point -- exercising it
end to end would need a live world-model server and Ollama daemon (see
`tests/test_synth_live_ollama.py`'s skip-guarded precedent for that class
of test). `write_compact` is factored out specifically so the
`--emit-compact` behavior itself -- compiling a `MissionUnderstanding` and
writing it as JSON -- is testable without either dependency; this is that
"light integration check" (plan stage 4), just built understanding-first
rather than by shelling out to `main()`.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest
from fixtures.synthetic_mission import write_synthetic_miz

from player_intent.console import PlayerIntentConsole
from player_intent.main import write_compact
from schema.tags import Tagged
from schema.understanding import SCHEMA_VERSION, MissionUnderstanding, Ownship


def _understanding() -> MissionUnderstanding:
    return MissionUnderstanding(
        schema_version=SCHEMA_VERSION,
        theatre=Tagged(
            value="Caucasus", epistemic_status="FACT", basis=("miz:mission.theatre",)
        ),
        ownship=Tagged(
            value=Ownship(aircraft="Mi-24P", flight="Hip-1", role=None),
            epistemic_status="FACT",
            basis=("miz:unit.skill",),
        ),
        route=Tagged(value=(), epistemic_status="FACT", basis=("miz:group.route",)),
    )


def test_emit_compact_writes_parseable_round_tripping_json(tmp_path: Path) -> None:
    understanding = _understanding()
    output_path = tmp_path / "compact.json"

    write_compact(understanding, output_path)

    parsed = json.loads(output_path.read_text())
    assert parsed["schema_version"] == SCHEMA_VERSION
    assert parsed["theatre"]["value"] == "Caucasus"
    assert parsed["ownship"]["value"] == "Mi-24P (Hip-1)"
    assert parsed["narrative"]["value"] is None
    assert parsed["route"] == []


def test_no_questions_flag_turns_questions_off() -> None:
    """MI-B7 (user, 2026-12-08: "command line arg to disable questions"):
    questions are asked by default; `--no-questions` switches them off."""
    import inspect

    from player_intent import main as mi_main

    default = inspect.signature(mi_main.interpret).parameters["ask_questions"].default
    assert default is True
    assert mi_main._parse_args(["x.miz"]).no_questions is False
    assert mi_main._parse_args(["x.miz", "--no-questions"]).no_questions is True


class _FakeWorldModelClient:
    """Minimal double for `interpret()`'s own world-model calls (route/
    place lookups during enrichment and briefing-facts building) --
    same shape as `test_enrich.py`'s `FakeWorldModelClient`/
    `test_schema_briefing_facts.py`'s `_FakeWorldModelClient`, just
    local to this one test rather than imported, since `interpret()`
    constructs its own client from a module-level name
    (`player_intent.main.WorldModelClient`) that this test replaces."""

    def get_describe_position(self, x: float, z: float) -> dict[str, Any]:
        return {"x": x, "z": z, "nearest_settlement": None}

    def get_find_place_by_name(
        self, text: str, kinds: list[str] | None = None
    ) -> list[dict[str, Any]]:
        return []


class _FakeOllamaClient:
    """Minimal double for `interpret()`'s own synthesis call -- same
    canned happy response shape as `test_synth_synthesize.py`'s
    `_HAPPY_RESPONSE`/`_FakeOllamaClient`, local to this test for the
    same reason as `_FakeWorldModelClient` above."""

    def chat_json(
        self, messages: list[dict[str, str]], json_schema: dict[str, Any]
    ) -> dict[str, Any]:
        return {
            "narrative": {
                "value": {
                    "mission_summary": "Test mission.",
                    "threat": "",
                    "support": [],
                    "friendly_operations": [],
                },
                "epistemic_status": "INFERENCE",
                "basis": "briefing text",
                "confidence": "medium",
            },
        }


def test_no_questions_flag_actually_skips_console_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The review-round4.md optional item: `test_no_questions_flag_turns_
    questions_off` above only checks the signature default and CLI arg
    parsing; `test_run_forwards_no_questions_to_interpret`
    (`test_service_runs.py`) only checks that `RunManager` forwards the
    kwarg, via a fake `interpret` that raises before reaching the real
    branch. Neither proves `interpret()`'s own `if ask_questions: ...
    else: on_question_count(0)` branch actually skips `console.run` and
    actually calls `on_question_count(0)`.

    Exercised against the real `interpret()` over the committed
    synthetic `.miz` fixture, with only the two network seams
    (`WorldModelClient`, `OllamaClient` -- both module-level names
    `player_intent.main` constructs itself) replaced by minimal fakes;
    every other pipeline stage (`read_miz`, the filter/enrich/build/
    synthesize/territory calls) runs for real. `PlayerIntentConsole.run`
    is patched to raise, so a regression that calls it anyway fails loud
    rather than passing by accident."""
    from player_intent import main as mi_main

    miz_path = write_synthetic_miz(tmp_path / "synthetic.miz")

    monkeypatch.setattr(
        mi_main, "WorldModelClient", lambda **_kwargs: _FakeWorldModelClient()
    )
    monkeypatch.setattr(mi_main, "OllamaClient", lambda **_kwargs: _FakeOllamaClient())

    def _run_must_not_be_called(
        self: PlayerIntentConsole, *_args: object, **_kwargs: object
    ) -> MissionUnderstanding:
        raise AssertionError("console.run must not be called when ask_questions=False")

    monkeypatch.setattr(PlayerIntentConsole, "run", _run_must_not_be_called)

    question_counts: list[int] = []
    console = PlayerIntentConsole(input_=io.StringIO(), output=io.StringIO())

    mi_main.interpret(
        miz_path,
        world_model_url="unused",
        ollama_model="unused",
        console=console,
        ask_questions=False,
        on_question_count=question_counts.append,
    )

    assert question_counts == [0]
