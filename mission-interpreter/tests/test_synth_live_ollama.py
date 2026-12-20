"""Real integration test: runs `synthesize_mission_understanding` against
the real sample mission end-to-end, using an actual local Ollama daemon.

Skip-guarded by a quick reachability probe -- mirrors this codebase's
`REAL_SAMPLE_MIZ_PATH.exists()` skip convention (`conftest.py`), adapted to
"can we reach Ollama, and is `_MODEL` present" instead of "does this
file exist".

This test only asserts the call completes and produces a plausible
non-empty result -- output *quality* judgment (does the narrative
actually match the real briefing) is a human pass, not something this
test asserts.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

import pytest
from conftest import REAL_SAMPLE_MIZ_PATH

from filter.crew_available import filter_crew_available
from miz.reader import read_miz
from schema.build import build_mission_understanding, find_ownship_side
from synth.ollama_client import OllamaClient
from synth.synthesize import synthesize_mission_understanding
from world_enrich.enrich import enrich_mission

_MODEL = "inkling-2-mini:latest"  # the default model
_OLLAMA_BASE_URL = "http://127.0.0.1:11434"


class _FakeWorldModelClient:
    """No real world-model instance is required for this test -- it's
    exercising the Ollama seam, not the world-model seam. Same canned-data
    double as `test_enrich.py`/`test_schema_understanding.py`."""

    def get_describe_position(self, x: float, z: float) -> dict[str, Any]:
        return {"x": x, "z": z, "nearest_settlement": None}

    def get_find_place_by_name(
        self, text: str, kinds: list[str] | None = None
    ) -> list[dict[str, Any]]:
        return [{"name": text, "kind": "settlement", "x": 0.0, "z": 0.0}]


def _ollama_has_model(model: str) -> bool:
    try:
        with urllib.request.urlopen(
            f"{_OLLAMA_BASE_URL}/api/tags", timeout=2.0
        ) as response:
            body = json.loads(response.read())
    except (urllib.error.URLError, OSError, json.JSONDecodeError):
        return False
    models = body.get("models", []) if isinstance(body, dict) else []
    return any(
        isinstance(entry, dict) and entry.get("name") == model for entry in models
    )


@pytest.mark.skipif(
    not REAL_SAMPLE_MIZ_PATH.exists(),
    reason="real sample mission not present locally (gitignored, see conftest.py)",
)
@pytest.mark.skipif(
    not _ollama_has_model(_MODEL),
    reason=f"Ollama unreachable or {_MODEL!r} not pulled locally "
    f"(run `ollama pull {_MODEL}` to enable this test)",
)
def test_synthesize_against_real_sample_mission_and_live_model() -> None:
    raw = read_miz(REAL_SAMPLE_MIZ_PATH)
    own_side = find_ownship_side(raw)
    crew_available = filter_crew_available(raw, own_side)
    world_client = _FakeWorldModelClient()
    enriched = enrich_mission(crew_available, world_client)
    understanding = build_mission_understanding(enriched)

    ollama_client = OllamaClient(model=_MODEL)

    result = synthesize_mission_understanding(
        understanding, raw.briefing, ollama_client, own_side
    )

    assert result.narrative is not None
    assert result.narrative.value.mission_summary.strip() != ""
    assert result.narrative.epistemic_status in ("INFERENCE", "ASSUMPTION")
