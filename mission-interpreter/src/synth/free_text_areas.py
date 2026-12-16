"""The brief page's "Anything else" box, read by the model into the same
entries the typed boxes take -- `plans/bl-b12-iff/plan.md` Stage 3
(BL-B12). DCS World video game add-on; the areas are simulated mission
ground.

**The model only rewrites; code decides.** The model turns the pilot's
own words (*"CU 5 is friendly, CU 6-1-3 has enemy units"*, user, explore
round 6) into entry lines per box, in the syntax the typed boxes use
(`line(...)`, `polygon(...)`, `area(...)`, a bare snail square, a point
for a known enemy location). Then two checks, both code:

1. every grid reference in an entry must appear in the pilot's text
   (spaces and case aside) -- the model may not invent or "correct" a
   place (root `CLAUDE.md`: *"models interpret facts, they never invent
   them"*);
2. the surviving entries go through `schema.area_picture.parse_box` like
   any typed entry, so a reference that does not resolve is refused there.

Nothing here draws on the map (user, U13 correction, 2026-12-16).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from typing import Any

from schema.area_picture import BOXES
from synth.ollama_client import OllamaClient

logger = logging.getLogger(__name__)

#: Bounds on the model's answer -- it is untrusted output.
MAX_ENTRIES_PER_BOX = 20
MAX_ENTRY_CHARS = 400

_SHAPE_RE = re.compile(r"^\s*(line|polygon|area)\s*\((.*)\)\s*$", re.IGNORECASE)

_SYSTEM = (
    "You are the copilot of a Mi-24P helicopter in the DCS World flight "
    "simulator video game, reading a note the pilot typed before the "
    "flight. Rewrite every statement in it about where the frontline, "
    "friendly ground, enemy ground, known enemy positions or neutral "
    "ground are, as entry lines in these boxes:\n"
    "- frontline: line(<point>, <point>, ...) through the given points, "
    "in order\n"
    "- friendly, enemy, neutral: a grid square alone, area(<square>, "
    "<square>, ...), or polygon(<point>, <point>, <point>, ...)\n"
    "- known_enemy: as an area, or a single point where enemy units are "
    "known to be\n"
    "'enemy' is ground suspected to hold enemy units; 'known_enemy' is "
    "where enemy units are known to be.\n"
    "Copy every grid reference exactly as the pilot wrote it. Never "
    "invent, complete or correct a reference. Leave out anything you are "
    "unsure of. Return empty lists when the note says nothing about areas."
)

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        box: {"type": "array", "items": {"type": "string"}} for box in BOXES
    },
    "required": list(BOXES),
}


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text).upper()


def _written(reference: str, source: str) -> bool:
    """`reference` appears whole in the pilot's `source`, spaces and case
    aside: "CU6-1-3" is written in "CU 6-1-3 has", but "CU 5" is not
    written in "CU 5-2" -- that would widen the pilot's square."""
    squashed = _squash(reference)
    if not squashed:
        return False
    body = r"\s*".join(re.escape(char) for char in squashed)
    pattern = r"(?<![A-Z0-9-])" + body + r"(?![0-9-])"
    return re.search(pattern, source.upper()) is not None


def _references(entry: str) -> list[str]:
    match = _SHAPE_RE.match(entry)
    inner = match.group(2) if match is not None else entry
    return [part.strip() for part in inner.split(",") if part.strip()]


def verified_entries(
    raw: Mapping[str, Any], free_text: str
) -> tuple[dict[str, list[str]], list[dict[str, str]]]:
    """The model's answer, bounded and checked against `free_text`:
    `(entries per box, refusals)`. An entry naming a reference the pilot
    did not write is refused with that reason; it is never repaired."""
    source = free_text
    entries: dict[str, list[str]] = {}
    refusals: list[dict[str, str]] = []
    for box in BOXES:
        items = raw.get(box)
        if not isinstance(items, list):
            continue
        for item in items[:MAX_ENTRIES_PER_BOX]:
            if not isinstance(item, str) or not item.strip():
                continue
            entry = item.strip()[:MAX_ENTRY_CHARS]
            references = _references(entry)
            invented = [ref for ref in references if not _written(ref, source)]
            if not references or invented:
                refusals.append(
                    {
                        "box": box,
                        "text": entry,
                        "reason": "not in your text: " + ", ".join(invented)
                        if invented
                        else "no grid reference",
                    }
                )
                continue
            entries.setdefault(box, []).append(entry)
    return entries, refusals


def read_free_text(
    free_text: str, client: OllamaClient
) -> tuple[dict[str, list[str]], list[dict[str, str]]]:
    """Asks the model; raises `OllamaClientError` when it cannot answer
    (the caller says "not read" and counts nothing from the text)."""
    messages = [
        {"role": "system", "content": _SYSTEM},
        {"role": "user", "content": free_text},
    ]
    raw = client.chat_json(messages, RESPONSE_SCHEMA)
    return verified_entries(raw, free_text)
