# BL-B174 — performance review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

**Self-review.** Performance Reviewer role performed by the main loop under
`/non-agentic-workflow`, the same session that wrote the code. Mitigation: every figure below was
measured this pass (scratch harness over the December speech logs and the shipped rules, local
Ollama), not taken from `implementation.md`; each harness carried a can-this-fail probe.

### Performance Review

Batch: stages 1–3 (built together) · `907f1294`..`d4abe3db`

Frequency: everything here runs **per garbled clip** — a clip no earlier step placed (55 of 898
December clips, ~6 %). Nothing runs per tick or per resolved clip.

### Findings

#### Candidate builder in the adapter's `/transcribe` handler
- **Location:** `audio-adapter/src/template_pick.py:build_candidates`, called last in
  `command_matcher.match_transcript`.
- **Measured** (33 rules / 38 patterns, best of 5 runs each): December garbled clips n=55, median
  **26 ms**, p90 **54 ms**, max **64 ms**; worst synthetic 12-word clip 52 ms; a 1-word clip 1.4 ms.
  Against Whisper `small.en`'s own 0.49 s median per clip
  (`audio-adapter/research/2026-11-18-whisper-model-sweep-flight-corpus.md`) that adds 5–13 %, on
  garbled clips only, and body's 1 s tick dwarfs it.
- **Resolved clips pay nothing:** 200 acted December clips through `match_transcript` → the builder
  ran **0** times (probe: the same counter counts 1 on "heading one two zero", so it can fail).
- **Threading:** `ThreadingHTTPServer`, so a slow build never holds another request.
- **Scaling:** linear in rule count — rules doubled → worst clip 52 → **101 ms**. When `[[BL-17]]`
  ports the ~25 legacy slotted commands to rules, expect ~80–100 ms worst.
- **Action:** MONITOR. If the port pushes the worst case past ~150 ms, precompute each pattern's
  literal count and word data at `compile_rules` time instead of per clip (`_rule_candidates`
  recounts literals per pattern per clip), and skip patterns outside the length window before
  `align_pattern` runs.

#### Model kept loaded for 60 min (memory)
- **Location:** `brain-layer/src/template_pick.py:PICK_KEEP_ALIVE`; loaded at take-off since D11
  (`POST /warm_up`), no longer at brain startup.
- **Measured:** Ollama's `llama-server` for qwen3:4b q4_K_M at `-c 2048` holds **2.85 GB** resident.
  It is the **same model and the same 2048-token context** the BR-1 decider and the tool loop use
  (`DEFAULT_NUM_CTX` and `TOOL_LOOP_NUM_CTX` are both 2048), so there is one runner, not a second
  copy. Cold load 9.7 s (stage 2) is what the keep-alive avoids.
- **Risk:** on the Mac, which only runs the brain, audio adapter and Ollama, 2.85 GB for the length
  of a session is the intended trade. It would matter only if another Ollama model (e.g. the
  user's other local model) were loaded alongside and memory ran short, which evicts one of them.
- **Action:** MONITOR.
- **Does not block a larger model** (user question, 2026-12-18; measured on this 32 GB Mac): with
  qwen3:4b held at `"60m"` (2.7 GB), a call to mission-interpreter's `inkling-2-mini` (20.7 GB)
  loaded and answered in 22.7 s — Ollama **evicted the idle small model** to make room; keep-alive
  is an upper bound, not a pin. The two do not fit together here. The next pick call then reloaded
  the small model in 2.4 s (from the page cache; 9.7 s fully cold) and evicted the idle big one.
  Consequences: (1) briefing analysis is never blocked; (2) the first pick after an MI run is cold
  and misses the 1.5 s window → one "say again", and that call reloads the model for the next pick;
  (3) a brain started *while* MI is running would evict MI's model between its requests (an
  in-use model is not evicted), costing MI a ~20 s reload — start the brain after the briefing
  analysis, which the compute-topology rule (model swap on the ground only) already implies.

#### Keep-alive set by one caller, not by all
- **Location:** `_build_decider` builds its `OllamaClient` without `keep_alive`; the picker's
  client sends `"60m"`.
- **Measured** against the installed Ollama (2026-12-18): after a `"60m"` request, a `/api/chat`
  or `/api/generate` request **without** `keep_alive` left the expiry at +60 min; an explicit
  `"5m"` shortened it to +5 min. So the decider's requests do not undo the pick's keep-alive today.
- **Risk:** depends on Ollama's handling of an omitted `keep_alive`; a version that applies its
  5-min default per request would make the first pick after a quiet 5 minutes cold (timeout → "say
  again", the pre-BL-B174 behaviour, not a wrong act).
- **Action:** LATER — if an Ollama upgrade shows picks timing out after "Petrovich, …" turns, give
  the decider's client the same `keep_alive`. Not done now: measured fine, and the change touches
  BR-1's client.

#### A pick queued behind a brain turn
- **Location:** brain-layer runs the pick in its own `JobSlot`, but Ollama's runner is `-np 1`, so
  a pick sent while a "Petrovich, …" turn is generating waits for it.
- **Risk:** a garbled command spoken within a second or two of a long brain turn may miss the
  1.5 s deadline and get "say again" — the same answer as before this item; never a wrong act.
- **Action:** MONITOR via the speech log's `pick_timeout` rows (they carry `wait_s`).

#### Body and wire
- Body: one `PendingPick` at most; `_expire_pick` is O(1) per tick; `_parse_pick_candidates` bounded
  by `MAX_PICK_CANDIDATES` (16) and `MAX_LINE_CHARS` (120). Brain: `offered_lines` bounded by
  `MAX_OFFERED` (16), prompt ≤ 16 lines × 120 chars + 300-char transcript, well inside 2048 tokens;
  `num_predict` 30. No finding.

### Verdict
APPROVED — MONITOR (builder cost after the BL-17 port; `pick_timeout` rows after brain turns).
