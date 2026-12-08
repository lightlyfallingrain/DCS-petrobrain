"""MI-5 entry point (`plans/mi5-player-questions/plan.md`, Implementation
Plan stage 4): wires MI-1 through MI-5 into one script -- parse a `.miz`,
filter author-only knowledge, enrich against world-model, build the
mechanical `MissionUnderstanding`, synthesize the briefing narrative
against a local Ollama daemon, run the player-question console over real
stdin/stdout, and print the final `MissionUnderstanding` as JSON.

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
geometry once and joins it to the pilot's legend answers after the
console finishes (Stage 6, U5). The old threat-signal mechanism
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
additive: after `console.run(...)`, if given, the full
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
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from filter.crew_available import filter_crew_available
from filter.type_prior import derive_type_priors
from miz.reader import read_miz
from player_intent.console import PlayerIntentConsole
from runtime.compile import compile_current_mission
from schema.briefing_facts import build_briefing_facts
from schema.build import (
    OwnshipMatch,
    build_mission_understanding,
    find_ownship,
    find_ownship_side,
)
from schema.tags import Tagged
from schema.territory import (
    LEGEND_QUESTION_ID_PREFIX,
    LegendColourCandidate,
    candidate_legend_colours,
    extract_territory,
    join_legend_answers,
)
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

#: Player questions are switched off until something consumes the answers
#: (user, 2026-12-08: *"Temporarily disable the questions until a consumer
#: is built."*). Today nothing downstream reads them: body-layer takes only
#: route/phases/theatre, and the brief page reads the pre-answer narrative.
#: The console, detection and legend join stay intact; flip this back (and
#: build the consumer) per `mission-interpreter/ROADMAP/MI-B7.md`.
ASK_PLAYER_QUESTIONS = False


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
    console: PlayerIntentConsole,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    stop_event: threading.Event | None = None,
    on_question_count: Callable[[int], None] | None = None,
    ask_questions: bool = ASK_PLAYER_QUESTIONS,
) -> MissionUnderstanding:
    """MI-1 through MI-5 over one `.miz`, end to end -- parse, filter
    author-only knowledge, enrich against world-model, build the
    mechanical `MissionUnderstanding`, synthesize the briefing narrative,
    then run `console` over whatever questions remain (including the
    legend question, Stage 6), and join the territory legend answers in.
    **Questions are off by default** (`ASK_PLAYER_QUESTIONS`, MI-B7):
    with `ask_questions=False` the console is never run, no answer is
    recorded, territory keeps `legend=None`, and `on_question_count(0)`
    is still called once.
    `stop_event`/`on_question_count` (the MI service's own seams, Stage 2)
    are forwarded to `console.run` unchanged; the CLI's own call passes
    neither, so only true EOF can end its console session early
    (`console.py`'s own docstring)."""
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

    # Stage 6 (U5): geometry is extracted once, independently of the
    # console (`legend` left `None` on every area); the legend question
    # is asked alongside the rest, and the two are joined only after the
    # console finishes -- see `schema.territory`'s module docstring.
    legend_candidates = tuple(
        _with_mgrs(candidate, world_client)
        for candidate in candidate_legend_colours(raw, own_side)
    )
    territory_pending = extract_territory(raw, own_side)

    if ask_questions:
        with _stage("questions"):
            understanding = console.run(
                understanding,
                stop_event,
                on_question_count,
                legend_candidates=legend_candidates,
            )
    elif on_question_count is not None:
        # Same contract `console.run` keeps: always called, `0` when there
        # is nothing to ask -- the service then reports "questions: none".
        on_question_count(0)

    legend_answers = {
        answer.question_id[len(LEGEND_QUESTION_ID_PREFIX) :]: answer.parsed
        for tagged in understanding.player_intent
        for answer in (tagged.value,)
        if answer.question_id.startswith(LEGEND_QUESTION_ID_PREFIX)
        and isinstance(answer.parsed, str)
    }
    territory = join_legend_answers(territory_pending, legend_answers)
    understanding = dataclasses.replace(
        understanding,
        territory=Tagged(
            value=territory,
            epistemic_status="FACT",
            basis=(
                ("miz:mission.drawings.layers", "player:console")
                if legend_answers
                else ("miz:mission.drawings.layers",)
            ),
        ),
    )

    return understanding


def _with_mgrs(
    candidate: LegendColourCandidate, world_client: WorldModelClient
) -> LegendColourCandidate:
    """The legend question's location: the area's own MGRS, from the
    world-model (the one place coordinate math lives). Left `None` when the
    area has no readable outline or the world-model is an older build
    without the `mgrs` field -- the question then names the label only."""
    if candidate.anchor is None:
        return candidate
    position = world_client.get_describe_position(*candidate.anchor)
    mgrs = position.get("mgrs")
    if not isinstance(mgrs, str) or not mgrs:
        return candidate
    return dataclasses.replace(candidate, mgrs=mgrs)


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

    console = PlayerIntentConsole(input_=sys.stdin, output=sys.stdout)
    understanding = interpret(
        args.miz_path,
        world_model_url=args.world_model_url,
        ollama_model=args.ollama_model,
        ollama_url=args.ollama_url,
        console=console,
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
