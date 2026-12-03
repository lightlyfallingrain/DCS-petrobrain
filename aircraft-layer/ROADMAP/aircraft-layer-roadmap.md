# Aircraft Layer — Roadmap

Live, LAN-reachable DCS I/O pipeline: `Export.lua` → Windows collector → LAN API, plus one narrow
write-back channel (`POST /text/push`) for in-cockpit text display. See `CLAUDE.md` for stack/API
details and `WORKFLOW.md` for the cross-machine deploy/run workflow. Full design/stage history:
`plans/aircraft-layer/plan.md`, `plans/aircraft-layer/implementation.md`.

This is the pointer's index — see `docs/DOC_CONVENTIONS.md` for the directory layout, ID scheme
and link form it follows. The index carries links and titles only; status lives on each entry.
Cross-subproject links resolve too, now that every subproject is split: the whole repo is one
Obsidian vault, so a wikilink here reaches `body-layer/ROADMAP/` and `todo/` entries as readily as
this directory's own.

**Status entries mint into the bare `AC-<n>` space, not `AC-W<n>`.** aircraft-layer has no
declared milestone series consuming the bare space — no `plans/*/plan.md` §6 equivalent, no
forward-numbered sequence — so per `docs/DOC_CONVENTIONS.md` its own entries take `AC-1`…`AC-8`
directly, the same rule audio-adapter's `AA-1`…`AA-5` follow. Backlog items keep `AC-B<n>` and
share this directory, distinguished only by the `-B` in their ID.

## Status

- [[AC-1]] — Core telemetry pipeline
- [[AC-2]] — `/world_objects/latest`
- [[AC-3]] — `/petrovich_indication/latest`
- [[AC-4]] — Text-overlay write channel
- [[AC-5]] — F10 command inbound channel
- [[AC-6]] — Unit-velocity channel
- [[AC-7]] — Hardening — bounded audio queue and a guarded collector `accept()`
- [[AC-8]] — DCS-driven line of sight, Stages 1-3 — **OPEN**, its own merge/flight claim disagrees — **DONE 2026-10-16**: user adjudicated the contradiction with `WM-W2`; merged and flown
  with [[WM-W2]]; see the entry

## Backlog

Items here are `AC-B<n>`. A new one takes the next unused number; numbers are never reused or
renumbered, `[x]` items included (root `CLAUDE.md`, "Backlog Management").

- [[AC-B1]] — Push-to-talk channel
- [[AC-B2]] — Regenerate the command-surface reference with a raw-table parser
- [[AC-B3]] — Split the export throttle
- [[AC-B4]] — Measure `LoGetWorldObjects` FPS cost live
- [[AC-B5]] — A probe Hook left deployed taxes every sortie
- [[AC-B6]] — report when audio playback has actually stopped
- [[AC-B7]] — per-unit life on the existing mission-scripting bridge
- [[AC-B8]] — a production firing-event channel over the mission-scripting bridge
- [[AC-B9]] — three Hook scripts failed to load, and nothing downstream could tell
- [[AC-B10]] — a dead Hook and an empty scene are indistinguishable downstream
- [[AC-B11]] — unbounded `Content-Length` read on every `TelemetryAPIServer` POST handler
- [[AC-B12]] — split Export.lua into loaded modules (Lua's 200-local ceiling), and read only what
  Petrobrain needs; before BL-16 Stage P2
- [[AC-B13]] — `LuaExportStop` does not release an open AI-pilot-wheel press (low/low; fold into
  AC-B12)
- [[AC-B14]] — `handle_ai_pilot_goal_command` skips the Lua-side enum/bound check its siblings
  have (low/low; `cockpit_switch` precedent already accepts a broader version of this exposure)
- [[AC-B15]] — `json_escape_string` escapes only `\`/`"`/`\n`, not the rest of JSON's required
  control-character set (REJECTED 2026-11-18, user: extremely unlikely)
- [[AC-B16]] — false AI-wheel park signal for a few frames on pilot→operator seat swap (DCS's
  unstow animation lagging the camera-derived seat read); 0.5 s settle window, fixed
- [[AC-B17]] — `law_update` copies the whole ~25-key law state with `pairs()` every active frame
- [[AC-B18]] — Per-frame `GetDevice(0)` lookups keep growing across `Export.lua` modules (18+ now)
- [[AC-B19]] — Flight-control command channel jams at `fc_last_cmd_seq` = 2^31-1 for the DCS session
- [[AC-B20]] — `arm_lease_s` 10 s ceiling is declared in three places with no parity test
- [[AC-B21]] — `_FLIGHT_CONTROL_LIMITS_BOUNDS` silently drops unknown `limits` keys
- [[AC-B22]] — `ai_pilot_cbtm_last_sent_seq` has no reconciliation against Lua's echoed `apw_cbtm_seq` (closed 2026-11-27: already fixed by the body-layer-start reset)
- [[AC-B23]] — `POST /command/reset` unauthenticated, forces an uncommanded control release (rejected 2026-11-27, non-issue)
- [[AC-B24]] — a non-finite collective rate passes `law_clamp` into `u_c`

## Keeping this current

Same discipline as the sibling subprojects: this index is the source of truth for this
subproject's milestone status, and a merge is not finished until it reflects what merged (see
`.claude/skills/merge/SKILL.md` and the root `ROADMAP.md`). Status lives on each entry file, not
here — update the entry, not this list, when a milestone's state changes; this file only needs a
new row when an entry is added or removed.
