# BL-B174 — implementation

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Implementer role performed by the main loop under `/non-agentic-workflow`, 2026-12-18, all three
plan stages in one batch.

### Implementation Summary

Step 4 of `[[BL-B173]]` across three subprojects, as planned: audio-adapter offers candidate lines
on the poll row; body-layer posts them to brain-layer instead of saying "say again" (both the
`say_again` disposition with no token and the `fallthrough` miss); the brain's small model copies
one line or says NONE; body acts on that candidate's own token and heard values, asks for an
unheard value, or says "say again" on NONE / unoffered id / 1.5 s timeout / no brain.

### Files Changed

- `audio-adapter/src/template_pick.py` (new) — `build_candidates`, `to_wire`, the D4 filter.
- `audio-adapter/src/command_matcher.py` — `MatchResult.pick_candidates`; filled at the end of
  `match_transcript` (function-level import: `template_pick` builds on this module's ranking);
  `_sound_score`/`rank_sound_candidates` gain `require_anchor` (default unchanged).
- `audio-adapter/src/transcript_queue.py`, `server.py` — field on the row, both push sites.
- `brain-layer/src/template_pick.py` (new) — `TemplatePicker`, `StubTemplatePicker`,
  `offered_lines`, `parse_pick_reply`, constants.
- `brain-layer/src/prompts.py` — `TEMPLATE_PICK_PROMPT`.
- `brain-layer/src/server.py` — `mode == "template_pick"` routed to the picker in its own
  `JobSlot`; `BrainLayerServer(picker=...)`, default stub.
- `brain-layer/src/brain_layer/__main__.py` — `_build_picker`: real picker with any non-stub
  decider; warms the model with keep-alive at startup.
- `brain-layer/src/ollama_client.py` — optional `keep_alive` field, sent on `generate`.
- `brain-layer/tools/template_pick_bench.py` (new, testing aid) — the stage 2 gate.
- `body-layer/src/belief/template_pick.py` (new) — `PickCandidate`, `PickRequest`, `PendingPick`,
  `resolve_pick`, `offered_on_wire`, tunable `TEMPLATE_PICK_TIMEOUT_S`.
- `body-layer/src/belief/escalation.py` — reply kind `template` + `BrainReply.choice`; payload mode
  `template_pick` + `candidates`.
- `body-layer/src/belief/brain_client.py` — candidates on the wire, `template` reply parse,
  **separate pending slot for picks** (the client's single slot would let a pick overwrite a
  not-yet-posted "Petrovich, …" escalation — found while wiring, same D5 reason).
- `body-layer/src/body.py` — `_parse_pick_candidates` (all or nothing; a malformed `partial`
  drops the list, so an unheard value can never read as heard).
- `body-layer/src/belief/crew_console.py` — `_pending_pick`; `_start_pick`, `_drop_pick`,
  `_expire_pick`, `_handle_pick_reply`, `_log_pick`; start at the two D2 points; `handle_line` /
  `_handle_utterance` / `_handle_unaddressed_miss` carry an optional `pick`; drain and refusal.
- `body-layer/config/defaults.toml` — regenerated (`TEMPLATE_PICK_TIMEOUT_S`).
- `audio-adapter/CLAUDE.md`, `brain-layer/CLAUDE.md` — Structure entries.
- `plans/brain-tool-calls/plan.md` — "U1 REVISED for voice by BL-B174".
- `body-layer/ROADMAP/BL-17.md` — U1 note for the legacy→rules port (user, 2026-12-18).

### Tests Added

- `audio-adapter/tests/test_template_pick.py` (26) — heading without its verb, values only as
  heard, handover never offered, noise offers nothing, clock without hour, only-when-unresolved,
  wire ids, poll row.
- `brain-layer/tests/test_template_pick.py` (29) — exact-copy parse, model-written values and
  paraphrases → NONE, malformed payloads (no model call), Ollama down, stub, own slot vs a brain
  turn, newer pick supersedes older, keep-alive on the wire.
- `body-layer/tests/test_template_pick.py` (32) — every Co-moving Fields row, wire parse,
  poll row → pick, brain client slot and reply parse.
- **Counterfactuals run** (absence tests): handover exclusion off → 3 red; shared brain slot → the
  own-slot test red; supersede-clear removed → newer-transcript test red; client single slot →
  queued-turn test red. Each restored by checksum.

### Checks

- audio-adapter: ruff format/check pass, mypy pass, fast set 695 passed, 1 skipped.
- brain-layer: ruff format/check pass, mypy pass, fast set 121 passed.
- body-layer: ruff format/check pass, mypy pass, fast set 3447 passed, 4 xfailed.

### Measurements

**Stage 1 corpus** — December speech logs, 55 non-act clips (47 say_again + 8 fallthrough), real
shipped rules (33): the commands a reader can tell the pilot meant get a candidate, e.g. "heading
one two zero" ×4 → *fly/turn heading 120* first; "flight heading three zero zero" → *heading 300*;
"IE hitting zero nine five" → *heading 95*; "altitude k zero" → *altitude <altitude m>* (asks).
Noise ("Subs by www…", "uh", "you", "hit", "save") offers nothing. Builder cost 2–62 ms per
unplaced clip (none on resolved clips).

**Stage 2 gate** (`tools/template_pick_bench.py`, qwen3:4b-instruct-2507-q4_K_M, this Mac, 18
distinct clips × 2): **warm median 0.11 s, p90 0.20 s, max 0.26 s; every reply an exact offered
line or NONE — no paraphrase.** Gate met. **Cold load 9.7 s** → `PICK_KEEP_ALIVE = "60m"` and a
startup warm-up. Picks: plausible on the heading/altitude clips; the model seldom says NONE
("the weather is nice today" → *where is target*; "option one" → *speed 1*), which the user
accepted (BL-B173: wrong picks over say-again loops). Every clip is keyed crew speech, so free
chatter is not a live case.

### Accepted decisions ledger

- **U1** (legacy slotted commands out of step 4) — built as decided: no candidates for them;
  noted in `[[BL-17]]`.

### Notable Discoveries

- **An opening word set the clip lost** (`<verb:turn|fly> heading …`) excluded the command the
  pilot most often meant; the plan's D4 did not foresee it. Built: one line per alternative for an
  *opening* word set only (the command word itself); an opening typed value or IRSA letter still
  gives no candidate (C2). Other unheard values are asked for.
- **Timing in practice:** body polls transcripts and brain replies on its 1 s tick, so a pick acts
  about 1 s after body sees the clip, and a missed pick says "say again" at the 2 s tick (the
  1.5 s deadline is checked on ticks).
- Comments pruned: none; the `_handle_unaddressed_miss` docstring gained the BL-B174 revision.
- Behaviour constants outside body-layer (audio-adapter `MAX_CANDIDATES`, `RULE_FLOOR`,
  `PHRASE_FLOOR`, `ONE_WORD_PHRASE_FLOOR`, `MAX_WORDS`; brain-layer `PICK_*`) are plain literals —
  they would want the tuning mechanism if those subprojects grow one.

### Segment 3 change — take-off warm-up (D11, user direction 2026-12-18)

- `brain-layer/src/template_pick.py` — `TemplatePicker.warm_up()` (`PICK_WARM_TIMEOUT_S` 60 s,
  never raises); `__main__._build_picker` no longer warms at startup; `server.py` `POST /warm_up`
  (202, background thread, a lock keeps it to one at a time, no-op without a real picker).
- `body-layer/src/belief/brain_client.py` — `warm_up()` on the same background worker
  (`_pending_warm`, posted before a queued pick/turn); `_post_escalate` generalised to `_post(path, …)`.
- `body-layer/src/body.py` — `_warm_brain_on_takeoff` on the existing take-off edge (HTTP client only).
- Tests: brain `TestWarmUp` (4); body client warm-up ordering (1); body poll-loop test — air start
  asks nothing, a later real take-off asks once. Counterfactual: take-off call removed → loop test red.
- Checks: brain 125 passed, body 3450 passed / 4 xfailed; ruff/mypy clean in both.
