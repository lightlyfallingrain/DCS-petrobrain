"""The model synthesis stage. Fills in `MissionUnderstanding.narrative`
using a local Ollama model over the own side's briefing text + an
`EnrichedMission`'s already-established facts.

`ollama_client.py` -- stdlib-`urllib.request`-only HTTP client for a local
Ollama daemon's `/api/chat` endpoint, mirroring `world_enrich.
world_model_client`'s shape.
`prompts.py` -- builds the request messages and the structured-output JSON
schema.
`synthesize.py` -- `synthesize_mission_understanding`, the entry point that
calls the client and parses its response into `Tagged[...]` values.
"""

from __future__ import annotations
