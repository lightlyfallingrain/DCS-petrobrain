"""MI-5 entry point (`plans/mi5-player-questions/plan.md`, Implementation
Plan stage 4): wires MI-1 through MI-5 into one script -- parse a `.miz`,
filter author-only knowledge, enrich against world-model, build the
mechanical `MissionUnderstanding`, synthesize the briefing narrative
against a local Ollama daemon, and print the final `MissionUnderstanding`
as JSON. **The player-question console is gone** (BL-B12, user 2026-12-16:
*"all interaction is to be via briefing page"*): the pilot answers on the
brief page's questions box (`service.areas`), not in a terminal.

**`plans/mi-briefing-reading/plan.md` Stages 1-6** resolve the player's
own side once (`schema.build.find_ownship_side`) and thread it through:
`filter.crew_available.filter_crew_available` is now side-aware (an
own-side hidden/hiddenOnPlanner/hiddenOnMFD group is "known," any other
side's group is excluded regardless of its flags); `filter.type_prior`
derives the per-coalition unit-type identification prior (every group,
every side, deliberately past every author-only marker); `schema.
briefing_facts` builds the pilot's printed-brief facts from the resolved
ownship group; `synth.synthesize` produces one `BriefingNarrative`
(Stage 5, replacing the original `purpose`/`task` fields) from the
own side's own text only; `schema.territory` extracts the drawing
geometry (Stage 6, U5; the legend is now chosen per drawn colour on the
brief page, BL-B12, so `legend` stays `None` here). The old threat-signal mechanism
(`filter.threat_signals`, `known_threats`) was removed by Stage 1 -- the
own-side-hidden-units-as-threats defect, E3.

No committed MI-3->MI-4->MI-5 CLI chain existed before this stage
(`mission-interpreter/ROADMAP.md`), so this follows the exact same
construction sequence `tests/test_synth_live_ollama.py` already uses end
to end, rather than inventing a second loading convention -- a script,
not a new subcommand framework, per the plan's own framing.

**`interpret()` is the one pipeline, shared by this CLI and the MI service**
(`plans/bl15-mission-start/plan-stage2.md` Stage 2: "the pipeline body
moves into one function both the CLI and the service call ...; no second
pipeline"). It derives `theatre` from the parsed mission file itself
(`RawMission.theatre`) rather than taking it as a parameter -- "the
theatre taken from the .miz and passed to the world-model API (validated
there)," the same plan section -- so `--theatre` is no longer a CLI flag:
the theatre a mission declares is a mission fact, not something to also
hand-type on the command line and risk disagreeing with. A mismatch with
whatever the world-model API is actually serving (single-theatre mode:
its own bound theatre; Stage 3's multi-theatre mode: an unbuilt/unknown
theatre) is a `WorldModelClientError` the caller sees, same as any other
world-model failure -- not a second check duplicated here.

`--emit-compact PATH` (MI-6, `plans/mi6-runtime-compilation/plan.md`) is
additive: if given, the full
`MissionUnderstanding` is also compiled into the compact
`RuntimeMissionUnderstanding` and written to that path as JSON. The
existing unconditional stdout dump of the full `MissionUnderstanding` is
unchanged by this flag.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from filter.crew_available import filter_crew_available
from filter.type_prior import derive_type_priors
from miz.reader import read_miz
from runtime.compile import compile_current_mission
from schema.briefing_facts import build_briefing_facts
from schema.build import (
    OwnshipMatch,
    build_mission_understanding,
    find_ownship,
    find_ownship_side,
)
from schema.tags import Tagged
from schema.territory import extract_territory
from schema.understanding import MissionUnderstanding
from synth.ollama_client import OllamaClient
from synth.synthesize import synthesize_mission_understanding
from world_enrich.enrich import enrich_mission
from world_enrich.schema import EnrichedGroup, EnrichedMission
from world_enrich.world_model_client import WorldModelClient

DEFAULT_WORLD_MODEL_URL = "http://127.0.0.1:7792"
#: Mirrors `synth.ollama_client`'s own (private) `_DEFAULT_BASE_URL` --
#: duplicated rather than imported so a test (or the MI service, Stage 2)
#: can override it without reaching into that module's privates; `OllamaClient`
#: itself is still the single source of truth for what it talks to when
#: this default is passed through unchanged.
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
#: inkling-2-mini replaced qwen3:14b on 2026-12-04 (user: "MI is better off on inkling").
DEFAULT_OLLAMA_MODEL = "inkling-2-mini:latest"


logger = logging.getLogger(__name__)


@contextmanager
def _stage(name: str) -> Iterator[None]:
    """One line when a run stage starts and one when it ends, with its
    duration -- a run is minutes of otherwise silent work, and the
    person at the MI console needs to see it progress (user,
    2026-12-07: "it's good to see what it is doing, how it progresses")."""
    logger.info("MI run: %s ...", name)
    started = time.monotonic()
    yield
    logger.info("MI run: %s done (%.1f s)", name, time.monotonic() - started)


def interpret(
    miz_path: str | Path,
    *,
    world_model_url: str,
    ollama_model: str,
    ollama_url: str = DEFAULT_OLLAMA_URL,
) -> MissionUnderstanding:
    """MI-1 through MI-4 over one `.miz`, end to end -- parse, filter
    author-only knowledge, enrich against world-model, build the
    mechanical `MissionUnderstanding`, synthesize the briefing narrative,
    and extract the drawn territory geometry. No questions are asked
    (BL-B12: the brief page carries them)."""
    with _stage(f"reading mission file {Path(miz_path).name}"):
        raw = read_miz(miz_path)
    own_side = find_ownship_side(raw)
    crew_available = filter_crew_available(raw, own_side)

    world_client = WorldModelClient(base_url=world_model_url, theatre=raw.theatre)
    with _stage("world-model lookups (route, places)"):
        enriched = enrich_mission(crew_available, world_client)
    understanding = build_mission_understanding(enriched)

    type_priors = derive_type_priors(raw)
    understanding = dataclasses.replace(
        understanding,
        type_prior=tuple(
            Tagged(
                value=prior,
                epistemic_status="FACT",
                basis=("miz:coalition.country.*.group[*].units[*].type",),
            )
            for prior in type_priors
        ),
    )

    ownship_match, ownship_group = _resolve_ownship_group(enriched)
    with _stage("briefing facts"):
        briefing_facts = build_briefing_facts(
            raw,
            enriched,
            own_side,
            ownship_group,
            ownship_match.unit_type if ownship_match is not None else None,
            world_client,
        )
    understanding = dataclasses.replace(
        understanding,
        briefing_facts=Tagged(
            value=briefing_facts, epistemic_status="FACT", basis=("miz:mission",)
        ),
    )

    ollama_client = OllamaClient(model=ollama_model, base_url=ollama_url)
    with _stage(f"model reading the briefing text ({ollama_model})"):
        understanding = synthesize_mission_understanding(
            understanding, raw.briefing, ollama_client, own_side
        )

    understanding = dataclasses.replace(
        understanding,
        territory=Tagged(
            value=extract_territory(raw, own_side),
            epistemic_status="FACT",
            basis=("miz:mission.drawings.layers",),
        ),
    )

    return understanding


def _resolve_ownship_group(
    enriched: EnrichedMission,
) -> tuple[OwnshipMatch | None, EnrichedGroup | None]:
    """Resolves the ownship group among `enriched`'s own groups via
    `schema.build.find_ownship` -- the exact same resolver `schema.build.
    build_mission_understanding` uses internally, called again here
    rather than threaded through its return value, mirroring `runtime.
    route_read`'s own precedent for an independent caller of this public
    resolver. `schema.briefing_facts` deliberately does not import
    `schema.build` (circular import -- see that module's own docstring),
    so this resolution happens here, in the one caller both modules
    share."""
    groups = [
        group
        for coalition in enriched.coalitions
        for country in coalition.countries
        for group in country.groups
    ]
    match, _ = find_ownship(group.group for group in groups)
    if match is None:
        return None, None
    resolved = next((g for g in groups if g.group is match.group), None)
    return match, resolved


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)

    understanding = interpret(
        args.miz_path,
        world_model_url=args.world_model_url,
        ollama_model=args.ollama_model,
        ollama_url=args.ollama_url,
    )

    json.dump(dataclasses.asdict(understanding), sys.stdout, indent=2)
    sys.stdout.write("\n")

    if args.emit_compact is not None:
        write_compact(understanding, args.emit_compact)


def write_compact(understanding: MissionUnderstanding, path: Path) -> None:
    """Compiles `understanding` into a `RuntimeMissionUnderstanding` and
    writes it to `path` as JSON -- the `--emit-compact` flag's behavior,
    factored out so it's testable without a live Ollama/world-model pair
    (see `tests/test_player_intent_main.py`)."""
    compact = compile_current_mission(understanding)
    path.write_text(json.dumps(dataclasses.asdict(compact), indent=2))


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run MI-1 through MI-5 over a .miz file and print the "
        "resulting MissionUnderstanding as JSON."
    )
    parser.add_argument("miz_path", help="Path to the .miz mission file")
    parser.add_argument(
        "--world-model-url",
        default=DEFAULT_WORLD_MODEL_URL,
        help=f"world-model API base URL (default: {DEFAULT_WORLD_MODEL_URL})",
    )
    parser.add_argument(
        "--ollama-model",
        default=DEFAULT_OLLAMA_MODEL,
        help=f"Ollama model name (default: {DEFAULT_OLLAMA_MODEL})",
    )
    parser.add_argument(
        "--ollama-url",
        default=DEFAULT_OLLAMA_URL,
        help=f"Ollama daemon base URL (default: {DEFAULT_OLLAMA_URL})",
    )
    parser.add_argument(
        "--emit-compact",
        type=Path,
        default=None,
        help="If given, also compile the runtime-facing "
        "RuntimeMissionUnderstanding and write it as JSON to this path.",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    main()
