# Petrobrain — Roadmap

## Goal

Make DCS World Mi-24P/Petrovich operations feel like a real crew, not disconnected game systems.
Petrovich must never be omniscient — his knowledge is bounded by what he could actually perceive.
Guiding principle: **code owns truth, models own interpretation and language.** Full rationale:
`docs/concept/PETROBRAIN_SYSTEM.md`.

## Architecture

Three layers, each a separate subproject with an explicit interface:

1. **World Model** (`world-model/`) — persistent geographic knowledge of a DCS theatre (roads,
   settlements, terrain, elevation), built offline from DCS-derived data + external DEM/OSM
   augmentation. DCS geometry is always authoritative.
2. **Mission Interpreter** (`mission-interpreter/`) — understands one specific mission (`.miz` +
   briefing + world model + player intent), offline/pre-mission. MI-0–MI-6 done, the last planned
   stage; no BL-7 consumer wired up yet.
3. **Body Layer** (`body-layer/`, fed by `aircraft-layer/`) — low-latency runtime crew cognition:
   perception, episodic/working memory, attention, dialogue. Memory is explicit application
   state, never LLM chat history. Talks to the brain (below) as an HTTP peer, never an in-process
   import — the same module-independence rule every other subproject boundary here follows.
4. **Brain Layer** (`brain-layer/`, new 2026-09-25) — the model-backed decision process behind a
   free-text utterance body-layer cannot resolve on its own: `POST /escalate` /
   `GET /replies/poll` over HTTP, asynchronous by design (the plan's own constraint: "the brain
   cannot block anything"). BR-1 Stage 1 wires only `StubDecider`, a configurable-delay stand-in
   with no model behind it, proving the async wire itself — non-blocking handoff, stand-by,
   staleness revalidation, newest-wins — with zero model risk. A plain HTTP peer of body-layer,
   not pinned to any particular machine; only `aircraft-layer` is pinned, because it needs the
   DCS installation.

Plus one supporting sibling, added 2026-09-17: **Audio Adapter** (`audio-adapter/`) — everything
audio. Text-to-speech, delivery to a playback target, and (next) injection into DCS-SRS's
intercom. It exists so neither the body layer nor the aircraft layer grows a TTS dependency:
body and brain deal in text only and never see audio bytes. Renamed from `srs-adapter` on
2026-09-20 once DCS-SRS was dropped as a planned dependency — see `audio-adapter/CLAUDE.md`'s
"Renamed from srs-adapter" note.

And one standalone tool, added 2026-11-16: **Raster Chart Viewer** (`raster-chart-viewer/`) — the
installed terrains' DCS RasterCharts as a pan/zoom map in a browser on the LAN, served from the
Windows DCS machine. A crew reference (the paper chart on a tablet); no Petrovich behaviour depends
on it, and it imports nothing from any other subproject.

And one helper, added 2026-11-19: **Launcher** (`launcher/`) — a text UI that starts, stops and
watches the services on one machine, over the existing `run-scripts/run-*.sh`. Tracked as
`todo/backlog/X-B40.md`, not a roadmap of its own (user direction).

Planned, roadmap only (2026-11-19): **Wingbrain** (`wingbrain/`) — control of the player's DCS AI
wingmen, commanded over a simulated radio; concept `docs/concept/wingbrain.md`. Whether it becomes
its own service or lives inside body-layer is open (`wingbrain/ROADMAP/`, decision D1).

Per-layer design docs (status: draft/provisional): `docs/concept/WORLD_MODEL_BUILDER.md`,
`docs/concept/MISSION_INTERPRETER.md`, `docs/concept/PETROBRAIN_RUNTIME.md`.

## Priority order

**Read `todo/todo/X-T33.md` first (2026-12-18):** X-T32 (voice command recognition) → BL-17
(in-code commands to Lua rules; BL-B160 rejected 2026-12-18) → BR-2 on the Lua rules → X-T29; BL-B144 hover
commands as Lua rules and WB-1 on Windows run in parallel when the user picks them.

**The user's earlier standing priority order lives in `todo/todo/X-T29.md`** (given 2026-11-17,
superseding `X-T27`): `BL-17` (spoken commands as Lua rules), then `BL-16`'s raw-axes flight in
`BL-17`'s config style, the pilot/copilot seats (`BL-B123`), light and weather on perception
(`BL-B124`), offset marks (`BL-17`'s marks stage), the launcher (`X-B40`), Mi-24P gating
(`BL-18`), Mission Interpreter wiring (`BL-15` Stage 2) and wingman recon (`X-B41`). Bugs the
user brings back from flying keep `X-T27`'s rule: each is triaged by judgement, not all explored
by default.

## Status by subproject

One line per subproject, fixed shape: **phase · last milestone done (date) · next · index**.
Updated on **every** merge that changes a milestone's status (`push-roadmap-gate.sh` blocks a
push that marks a milestone done without touching this file). Narrative lives on the entry files,
not here; the rows that used to carry it were replaced 2026-12-02 (`git log -p -- ROADMAP.md`).
Rows come from `.claude/scripts/subprojects.sh --roadmaps`, plus any `--code` subproject that
has no roadmap (Launcher).

| Subproject | Phase | Last milestone done | Next | Roadmap |
|---|---|---|---|---|
| World Model | Query surfaces serving MI over HTTP; maintenance | WM-M10 road junctions (2026-09-13) | WM-M11 Stage 5 items 1 and 4 (`.routes` plausibility fallback, `--srtm-grid-spacing-m` validation); items 2+3 done 2026-12-16 (merged `ad4a1cd2`, unreviewed by user direction) | [`world-model/ROADMAP/`](world-model/ROADMAP/world-model-roadmap.md) |
| Aircraft Layer | DCS I/O core done; backlog only | AC-8 DCS-driven line of sight (2026-10-16) | No milestone open; 13 open `AC-B` items | [`aircraft-layer/ROADMAP/`](aircraft-layer/ROADMAP/aircraft-layer-roadmap.md) |
| Body Layer | Active: Petrovich flies, perceives, speaks | `[[BL-B172]]` scan/target/engage boresight — pilot points with the nose, measured ASP-17 HUD box, BL-B168 ranking inside it, exact-engage never guesses (2026-12-18, merged `dd9de9d7`, `#needs-flight`); `[[BL-B174]]` garbled commands picked by the brain's small model from offered lines, acts on heard values only; model loads at take-off (2026-12-18, `#needs-flight`); `[[BL-B171]]` garbled short commands act on the likely match — one word off, by sound, hour by ear; "which one?"; "mark them" (2026-12-17, `#needs-flight`); `[[BL-B130]]` whisper prompt fitted inside its token budget — "scan" back in, overflow spoken (2026-12-17, `#needs-flight`); `[[BL-B169]]` one scan drives every optic — 9K113 on a scanned mark, eyes until gyros align, "Recommend observ on" (2026-12-17, `#needs-flight`); `[[BL-B168]]` target selection — group first then most dangerous unit, range/mark forms, "which one?" question (2026-12-17, `#needs-flight`); `[[BL-B166]]` voice command repair — digits/IRSA by sound, misheard long commands match, half-heard ones held and completed (2026-12-17, `#needs-flight`); `[[BL-B12]]` IFF done, both batches — pilot-given areas, perceived verdicts, silent hostile, voice set identification (2026-12-16, `#needs-flight`); `[[BL-B154]]` one flight law, Stage 8 removal of the second law (2026-12-15, `#needs-flight`) | Voice: fly `main` (BL-B171 + BL-B174 cards), then `[[BL-B175]]`; WM-M11 Stage 5 items 1 and 4 (items 2+3 done 2026-12-16), then mode-1 hover commands (`[[BL-B144]]`, now unblocked), other mode-1 follow-ups, then `X-T29` order; `[[BL-B162]]` (remove the one law's stage switches, filed 2026-12-15) queued behind those; BL-B123 seats done, `#needs-flight` (pilot/copilot swap; rear-seat mask measured 2026-12-13); BL-20 done 2026-12-17 (fly to mark `#needs-flight`, scan mark; 9K113 on the mark → `[[BL-B169]]`, done); BL-19 done for its three scoped forms, `#needs-flight`, map-feature form unbuilt/untracked; BL-15 Stage 2 `#needs-flight` (code-side done, no sortie yet), BL-8 deferred, BL-17 parked, BL-18 open (now has a worked optic-clamp precedent from BL-B123) | [`body-layer/ROADMAP/`](body-layer/ROADMAP/body-layer-roadmap.md) |
| Brain Layer | Async free-text path with a local model; unflown | BR-1.2 `OllamaDecider` (2026-09-25) | BR-2 tool dispatcher for `TOOL_SET` (open) | [`brain-layer/ROADMAP/`](brain-layer/ROADMAP/brain-layer-roadmap.md) |
| Audio Adapter | TTS + intercom on Mac and Windows (Piper) | AA-6 OS-independent adapter (2026-10-20) | AA-4.7 press-to-readback latency (open) | [`audio-adapter/ROADMAP/`](audio-adapter/ROADMAP/audio-adapter-roadmap.md) |
| Mission Interpreter | Pilot's brief served on the LAN, editable, edits shared across devices | BL-B12's MI half: brief-page questions card (front/areas, Send, Draw on map), console retired, MI-B7 closed (2026-12-16, `#needs-flight`); MI-10 kneeboard sync (2026-12-15, `#needs-flight`) | No milestone open. Open backlog: MI-B8 (navaid MGRS awaiting a world-model frequency lookup), MI-B11 (no socket read timeout); MI-7, MI-8, MI-9 (+ Send) and the MI-B5/MI-B6 read-guard fix `#needs-flight`; `type_prior`/`territory` now consumed by BL-B12's IFF | [`mission-interpreter/ROADMAP/`](mission-interpreter/ROADMAP/mission-interpreter-roadmap.md) |
| Raster Chart Viewer | Accepted standalone tool | RC-5 kneeboard sync, Stages 1-4 (2026-12-15, merged `bd795f3d`): mission chart layers/drawings and HQ sheets shared across devices via `?mission=<key>` | RC-5 Stage 6 (two-device LAN acceptance) `#needs-flight` -- flown with MI-10's card (brief Map tab now passes `?mission=`, 2026-12-15). RC-B13 (no cap on distinct mission-key stores, low-medium risk) open, on the user's word. RC-B15 (a fit test assumed a case-sensitive filesystem) fixed 2026-12-16. HQ sheets gained `fill: backdrop` (MI-B12, 2026-12-16). RC-B5 Caucasus, RC-B6 Afghanistan and RC-B7 Kola 32m fits done 2026-12-15/16 (DCS terrain area, desk-checked) -- all four terrains in the user's order now fitted. Also `#needs-flight` on `main` from RC-4: chart/top bar from URL (U56), MGRS grid overlay (U50-U55), snail grid (U57-U59), two-finger touch and harppi scale arc/head (U60-U61), map buttons removed (U49), ruler MGRS-grid scale check, tier-gating reappear | [`raster-chart-viewer/ROADMAP/`](raster-chart-viewer/ROADMAP/raster-chart-viewer-roadmap.md) |
| Wingbrain | Roadmap only, no code | — | WB-1 wingman-control recon (last in `X-T29`) | [`wingbrain/ROADMAP/`](wingbrain/ROADMAP/wingbrain-roadmap.md) |
| Launcher | Done helper; no roadmap of its own (user direction) | `X-B40` text-UI launcher | — | [`todo/backlog/X-B40.md`](todo/backlog/X-B40.md) |
| dcs-coords | New shared library (2026-12-11); no roadmap of its own, scoped by `raster-chart-viewer`'s RC-4 plan | world-model/body-layer/mission-interpreter all migrated off their own coordinate math onto it (`refactor/dcs-coords`, DoD'd against tip `2259f527`) | Nothing open; RC-4's Syria fit uses it (merged `7d07564f`) | [`plans/dcs-coords-refactor/review.md`](plans/dcs-coords-refactor/review.md) |

## Visual status

A rendered view of everything below — subsystem status, the milestone dependency graph, open work,
and what is currently blocked on hardware — lives at `docs/status/`, published as a private
artifact. It is **derived**, never authoritative: if it disagrees with a roadmap file, the page is
the thing that is wrong. See `docs/status/README.md` for how and when to regenerate it.

## Keeping this current

Each subproject's `ROADMAP/` directory is the source of truth for that subproject's milestone
status — one file per entry, indexed by `<subproject>/ROADMAP/<subproject>-roadmap.md`, with
`<subproject>/ROADMAP.md` left behind as a four-line pointer. **This file is the only roadmap in the
repo that is not split**, so it is the one to edit directly; everywhere else, write to the entry
file. `.claude/scripts/roadmap-source.sh <path>` resolves a pointer and passes a non-pointer
through. `todo/` no longer duplicates milestone narrative; it holds only items that don't yet belong
to one subproject's roadmap (cross-cutting backlog in `todo/backlog/`, session-scoped notes and User
priority tasks in `todo/todo/`).

The `/merge` skill (`.claude/skills/merge/SKILL.md`) and the DoD agent (`.claude/agents/dod.md`) both
require the relevant roadmap entry (and, when a milestone's status changes, its row in this file) to be updated
*in the same push* as any merge — a roadmap update is part of finishing a merge, not a follow-up
task. **Writing that update into a `ROADMAP.md` pointer satisfies `push-roadmap-gate.sh` while
changing nothing a reader or a `grep` will find**, so the entry file is where it has to land. If a
roadmap entry and `todo/`/another roadmap ever disagree, treat that as a bug in
the update discipline, not as ambiguity to guess through — fix the stale one immediately.
