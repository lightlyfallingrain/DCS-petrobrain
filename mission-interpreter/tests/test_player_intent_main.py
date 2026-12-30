"""Test for `player_intent.main`'s `--emit-compact` flag.

`main()` itself constructs real `WorldModelClient`/`OllamaClient` instances
against live network endpoints with no injection point -- exercising it
end to end would need a live world-model server and Ollama daemon (see
`tests/test_synth_live_ollama.py`'s skip-guarded precedent for that class
of test). `write_compact` is factored out specifically so the
`--emit-compact` behavior itself -- compiling a `MissionUnderstanding` and
writing it as JSON -- is testable without either dependency; this is a
light integration check, built understanding-first rather than by
shelling out to `main()`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fixtures.synthetic_mission import write_synthetic_miz

from dcs_coords.projections import TmercParams
from player_intent.main import write_compact
from schema.tags import Tagged
from schema.understanding import SCHEMA_VERSION, MissionUnderstanding, Ownship
from world_enrich.world_model_client import WorldModelClientError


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


def test_no_questions_flag_is_gone() -> None:
    """There is no console: no `--no-questions` flag, and `interpret()`
    takes no console."""
    import inspect

    from player_intent import main as mi_main

    params = inspect.signature(mi_main.interpret).parameters
    assert "console" not in params and "ask_questions" not in params
    with pytest.raises(SystemExit):
        mi_main._parse_args(["x.miz", "--no-questions"])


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

    def get_projection(self) -> TmercParams:
        """The synthetic theatre has none (WM-M17's fetch fails loud)."""
        raise WorldModelClientError("no projection")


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


def test_interpret_runs_end_to_end_without_asking_anything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The real `interpret()` over the committed synthetic `.miz`, only the
    two network seams faked: it finishes with no answers recorded and the
    drawn territory unlabelled (the brief page labels it)."""
    from player_intent import main as mi_main

    miz_path = write_synthetic_miz(tmp_path / "synthetic.miz")
    monkeypatch.setattr(
        mi_main, "WorldModelClient", lambda **_kwargs: _FakeWorldModelClient()
    )
    monkeypatch.setattr(mi_main, "OllamaClient", lambda **_kwargs: _FakeOllamaClient())

    understanding = mi_main.interpret(
        miz_path, world_model_url="unused", ollama_model="unused"
    )

    assert understanding.player_intent == ()
    assert understanding.territory is not None
    assert all(area.legend is None for area in understanding.territory.value.areas)
