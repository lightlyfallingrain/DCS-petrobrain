"""`Tagged[T]`: the one epistemic-tagging mechanism every `MissionUnderstanding`
field (and every `mission_phases`/`important_locations` list item) uses to
carry provenance alongside its value -- chosen over a per-field-name
dict-map (world-model's `StoredFeature` precedent) because
`MissionUnderstanding` is a nested tree whose *list items* (not just its
top-level fields) need independent epistemic status, which a flat
`dict[str, str]` keyed by field name cannot express.

`FACT`/`OBSERVATION` are given pre-mission meanings here, a deliberate,
stated broadening of `PETROBRAIN_SYSTEM.md`'s "observation == perceived
during the mission" wording (mission interpretation runs entirely
pre-mission) -- see `understanding.py`'s module docstring. `INFERENCE`/
`ASSUMPTION` are what the model may produce; deterministic mapping never
produces them -- see `tests/test_schema_understanding.py`'s invariant
test.

`confidence` is a separate axis from `epistemic_status`:
`epistemic_status` says *how* a value was arrived at (mechanically mapped
vs. model-inferred), `confidence` says *how sure* the model was, and only
ever means anything once a model -- not a deterministic mapping --
produced the value. Defaults to `None` so a deterministic
`FACT`/`OBSERVATION` `Tagged` value carries no confidence judgment that
was never asked of it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Generic, Literal, TypeVar

EpistemicStatus = Literal["FACT", "OBSERVATION", "INFERENCE", "ASSUMPTION", "UNKNOWN"]
Confidence = Literal["low", "medium", "high"]

#: A leading epistemic tag the model copied into its own text, with its
#: separator -- "INFERENCE: ...", "FACT - ...", "(ASSUMPTION) ...". Case-
#: sensitive, so a Title-Case word that happens to spell one is kept.
_EPISTEMIC_TAG_PREFIX_RE = re.compile(
    r"^\s*\(?\s*(?:FACT|OBSERVATION|INFERENCE|ASSUMPTION|UNKNOWN)\s*\)?\s*"
    r"(?:[:\-–—]\s*|\s+(?=\S))"
)


def strip_epistemic_tag(line: str) -> str:
    """`line` without a leading epistemic tag -- the model sometimes
    writes the tag it was asked to put in the `epistemic_status` field
    into the text itself (navaid and comms names starting "INFERENCE").
    Shared by every reader that shows narrative
    text: the LAN brief page and the console brief."""
    return _EPISTEMIC_TAG_PREFIX_RE.sub("", line, count=1)


T = TypeVar("T")


@dataclass(frozen=True, slots=True)
class Tagged(Generic[T]):
    """Wraps one value with how it was arrived at.

    `basis` is a short, human-readable provenance trail (e.g.
    `("miz:unit.skill",)`, `("world_model:find_place_by_name",)`) -- always
    non-empty for anything deterministic mapping populates, since "how do you know" should
    never be silently blank even at the FACT tier.

    Round-trips through `dataclasses.asdict()` -> `json.dumps` the same way
    world-model's `src/api/server.py` `asdict()`-only convention does:
    `asdict` recurses through nested dataclasses regardless of `Generic`,
    since the wrapped `value` is still a concrete dataclass/primitive/tuple
    at runtime -- no custom `to_dict` needed.
    """

    value: T
    epistemic_status: EpistemicStatus
    basis: tuple[str, ...] = field(default=())
    confidence: Confidence | None = None
