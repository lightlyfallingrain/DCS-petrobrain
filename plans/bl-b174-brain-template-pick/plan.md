# BL-B174 — Brain small model picks the command a garbled transcript meant

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

Architect pass performed by the main loop under `/non-agentic-workflow` (2026-12-18). Inputs:
`body-layer/ROADMAP/BL-B174.md`, `BL-B173.md`, `BL-B171.md`, `BL-B166.md`, this directory's
`alignment.md` (goal check + user answers 1–4 + the Finding 1 correction).

### Goal

When steps 2–3 of `[[BL-B173]]` leave a non-wake-word clip unplaced, the audio-adapter offers a
short, filtered list of command templates (with the values step 1 read already filled in); the
brain's small model picks one line or none; body-layer acts on the picked line's own token and
values — or asks for a value that was not heard — and says "say again" only when nothing fits,
the brain is unavailable, or it takes longer than 1.5 s.

### Constraints from the goal check (user answers, 2026-12-18)

| | constraint | from |
|---|---|---|
| C1 | Verb-lost garbles (`fallthrough`, no wake word) enter step 4 too, and act | answer 1 *"yes"* — supersedes `plans/brain-tool-calls/plan.md` U1 for voice clips that carry step-4 candidates |
| C2 | The model chooses a line, never a value; values come only from step 1; an unheard value → BL-B166 "say again <part>" | answer 2 *"yes"* |
| C3 | "have controls" with I/you not heard → "say again"; the handover commands are never step-4 picks | answer 3 *"say again"* |
| C4 | Up to ~1.5 s from the transcript reaching body to the act; past that "say again" | answer 4 *"acceptable"* |
| C5 | Acts with the normal act readback, no "confirm?" | BL-B173 *"act"* |
| C6 | Unintelligible text → "say again"; "Petrovich, …" never enters | BL-B173 |
| C7 | Ties ("which one?"), partials ("say again rest"), held repairs, low-STT-confidence say-agains: unchanged, all decided before step 4 | BL-B171 U2, BL-B166 |

### Affected Modules / Files

- `audio-adapter/src/template_pick.py` (**new**) — step-4 candidate builder: the filter (length +
  step-3 scores) over rules and phrase-table templates, each candidate rendered as one line with
  heard values filled in and unheard values as `<label>` placeholders.
- `audio-adapter/src/command_matcher.py` — `MatchResult.pick_candidates`; `match_transcript`
  fills it only when nothing resolved (no token, no partial, not ambiguous, not addressed).
- `audio-adapter/src/transcript_queue.py`, `server.py` — the new field on the poll row.
- `brain-layer/src/prompts.py` — `TEMPLATE_PICK_PROMPT` (verbatim constant, D5 style).
- `brain-layer/src/decider.py` — `TemplatePicker` (Ollama) and stub; a reply `{"kind":
  "template", "choice": <offered id> | null}`.
- `brain-layer/src/server.py` / `job.py` — `mode == "template_pick"` routed to the picker
  whatever `--decider` is, in **its own job slot** (D5).
- `brain-layer/src/brain_layer/__main__.py` — build the picker beside the decider.
- `brain-layer/tools/template_pick_bench.py` (**new**, testing aid) — the logged corpus through the
  real model: pick, latency.
- `body-layer/src/body.py` — `_poll_transcripts` validates `pick_candidates` on the wire.
- `body-layer/src/belief/escalation.py` — `BrainReplyKind` gains `"template"`; payload mode
  `"template_pick"` with `candidates`.
- `body-layer/src/belief/brain_client.py`, `brain_reply.py` — parse and validate the new kind
  against the offered ids.
- `body-layer/src/belief/template_pick.py` (**new**) — `PendingPick` state and the pure "what to
  do with this reply" decision (act / ask value / say again), kept out of `crew_console.py`'s bulk.
- `body-layer/src/belief/crew_console.py` — start a pick instead of "say again" (both
  dispositions), drain its reply, expire it, drop it on a newer transcript or refusal; log rows.
- `body-layer/src/tuning.py` → `config/defaults.toml` — `TEMPLATE_PICK_TIMEOUT_S`.
- Tests in each subproject; `docs/acceptance/<date>-bl-b174-card.md` (flight card).

### Design Overview (diagrams)

**Where step 4 sits**

```mermaid
flowchart TD
  C[clip transcript] --> W{"Petrovich, ..."?}
  W -- yes --> BR2[brain conversation, unchanged]
  W -- no --> S2[step 1-2: values, exact rule/phrase]
  S2 -- match --> ACT[act + readback]
  S2 -- none --> S3[step 3: likely rule / phrase by sound]
  S3 -- match --> ACT
  S3 -- tie --> WO["which one?" unchanged]
  S3 -- partial --> SAR["say again &lt;part&gt;" unchanged]
  S3 -- nothing --> F[adapter builds step-4 candidates]
  F -- none survive filter --> SA["say again"]
  F -- 1..8 lines --> B[[brain small model: pick a line or NONE]]
  B -- line with all values --> ACT
  B -- line with unheard value --> SAR
  B -- NONE / >1.5 s / no brain --> SA
```

**Who owns what**

```mermaid
sequenceDiagram
  participant A as audio-adapter
  participant Bo as body-layer
  participant Br as brain-layer
  A->>A: steps 1-3 fail -> candidates [{id, line, token, slots, missing}]
  Bo->>A: GET /transcripts/poll
  A-->>Bo: row + pick_candidates
  Bo->>Bo: classify_response -> say_again / fallthrough-miss
  Bo->>Br: POST /escalate mode=template_pick {transcript, candidates[id, line]}
  Note over Bo: PendingPick(utterance_id, candidates, deadline = now + 1.5 s)
  Br->>Br: own job slot; model sees lines only
  Bo->>Br: GET /replies/poll
  Br-->>Bo: {kind: template, choice: id | null}
  Bo->>Bo: choice in offered ids? act(token, slots) / ask missing / say again
```

The model sees only lines of text; token, slots and missing values stay with body (the offered
set travels on the wire per call, like BR-1's `PICK` contact list — implementer memory
`project_br1_offered_vocabulary_asymmetry`).

### Decisions (architect; local and reversible unless marked U)

- **D1 — Candidates are built in audio-adapter.** It owns the rules (compiled), the phrase table,
  step 1's typed value readers and step 3's scores (`rank_sound_candidates`, `align_pattern`);
  body holds none of these (module independence; `project_voice_vocabulary_lives_in_audio_adapter`).
- **D2 — The decision to pick lives in body-layer**, at the same point that today says "say
  again": after `classify_response` returns `say_again` with `token is None`, or after a
  `fallthrough` miss in `_handle_unaddressed_miss` (C1) — and only when the row carries
  candidates. A `say_again` with a token (low STT confidence) is unchanged. Body owns timing,
  supersession and the act; the adapter cannot know the brain's state.
- **D3 — What executes is the offered candidate, not a re-matched sentence.** The user's shape is
  *"LLM to simply return matched sentence"* that is then matched like any other. The model does
  return the sentence (prompt: repeat the chosen line exactly, or `NONE`); brain-layer maps it to
  the offered id by exact comparison after normalising case/whitespace/punctuation, and anything
  else is `NONE`. Since every offered line was built from a template the matcher has, re-matching
  it would yield the same token — but re-matching a model-written line could carry a value the
  pilot never said (alignment Finding 2), so body acts on the candidate's own `token`/`slots`
  read by step 1 (C2). **Departure named:** "goes back through the exact matcher" becomes "must be
  one of the offered lines". If stage 2's bench shows the model paraphrases lines, the fallback is
  replying with the line's number — an amendment, not a redesign.
- **D4 — Filter (first cut, measured in stage 1 on the logged corpus).** From every enabled rule
  pattern (`align_pattern(..., allow_missing=True, max_misses=<all literals>)`) and every phrase
  sound template (`rank_sound_candidates`): keep a template if its word count is within
  `max(2, n // 2)` of the transcript's `n` words (values counted as heard) and its step-3 score is
  ≥ a floor; take the best `K = 8`. Scores across the two sources are not comparable, so take up
  to `K/2` from each, then fill. **Handover rules (`you_have_controls`, `i_have_controls`) are
  never candidates (C3).** Constants are plain literals in `template_pick.py`, with a note that
  they would want the tuning mechanism (audio-adapter has no loader — root `CLAUDE.md`).
  Existing constants checked: `LIKELY_SHORT_FLOOR` (0.6), `SOUND_PHRASE_FLOOR`, `SEPARATION_MIN`
  govern steps 3a/3b and are **not** reused — step 4 is by definition below them.
- **D5 — Separate job slot in brain-layer for picks.** Today one slot; a new job supersedes the
  previous. A pick must not cancel the pilot's own "Petrovich, …" question in flight, nor be
  cancelled by one. Ollama still serialises the two calls; a pick that waits behind a tool-loop
  round past 1.5 s ends in "say again" (C4) — accepted. A newer pick supersedes an older pick.
- **D6 — Brain call shape.** `generate`, `num_predict` ≈ 30 (a line is < 15 tokens), the client
  timeout ≈ 2.0 s (body's 1.5 s deadline governs what the pilot hears; brain only must not hang).
  Stub picker (`--decider stub`) returns `NONE`, so tests and the stub run are deterministic.
- **D7 — Body timing.** `TEMPLATE_PICK_TIMEOUT_S = 1.5` (tunable, `lo` 0.5, `hi` 5.0,
  `status="agreed"` — user answer 4) from `post` to reply in sim time. No "stand by" for picks
  (`STAND_BY_AFTER_S` = 2.0 is for addressed turns; a pick never lives that long). Brain
  unavailable → "say again" immediately, no post (not "Unable, no brain." — the pilot did not ask
  the brain anything).
- **D8 — Unheard value.** A picked candidate with `missing` non-empty opens BL-B166's repair
  exchange exactly as a step-3 partial would (`_ask_repair` with the candidate's partial payload,
  built by the adapter in the same shape as `rule_patterns._partial_payload`), so "say again
  heading" and the hold/merge work unchanged.
- **D9 — Logging.** Speech log: `match_step="brain"` on the act row; a `template_pick` row per
  pick with the offered lines, the choice, the outcome (`act`/`ask`/`none`/`timeout`/
  `superseded`/`no_brain`) and the wait in seconds — the data for tuning D4/D7 from flight.
- **D10 — Legacy slotted commands are left out of step 4 in this item** (see U1): `scan bearing
  NNN`, `report <clock|bearing|direction>`, `select target …`, `set identification`, `step`,
  `greeting`, `choose group` have no sound template and no rule pattern to lay over a transcript.
  44 of 69 legacy tokens are covered through the phrase sound templates; every rule is covered.
- **D11 — The pick model is loaded at take-off, not at brain startup** (added 2026-12-18, segment 3,
  user direction after the residency measurement in `performance.md`): *"Typical Petrobrain use is
  cold start missions. MI runs on ground, when aircraft has not been started. Load small model on
  take off. MI is not needed after that. For air-start missions, no special rules."* Body-layer's
  existing take-off edge (`EffectorTrigger.TAKEOFF`, already suppressed on an air start) calls
  `BrainLayerClient.warm_up()` → brain `POST /warm_up` (202, background, one at a time) →
  `TemplatePicker.warm_up()` with `PICK_KEEP_ALIVE` and a 60 s load bound. The picker's startup
  warm-up is removed. Air start: the first pick may be cold (one "say again").

### Implementation Plan

1. **Stage 1 — Candidates (audio-adapter).** `template_pick.build_candidates(text, rules)`:
   the D4 filter, rendering, handover exclusion; `MatchResult.pick_candidates` filled only on the
   nothing-resolved path; on the poll row. Tests: the BL-B171 worked cases, the December logged
   say-agains/fallthroughs (alignment.md lists them) — for each, the intended command is among the
   candidates where a human can tell what it was (record the hit rate in `implementation.md`);
   "Subs by www…", "uh", "you" give either no candidates or candidates the model can refuse; no
   value is ever filled that step 1 did not read (property test over rule candidates); no row that
   resolves today gains candidates.
2. **Stage 2 — Pick (brain-layer).** Prompt constant, `TemplatePicker` + stub, line→id mapping,
   own job slot, routing by `mode`. Tests with a fake Ollama client. Then
   `tools/template_pick_bench.py` (testing aid) runs stage 1's corpus through the real model on
   the Mac: chosen line per clip, `NONE` rate on noise, wall latency warm/cold. **Gate:** warm
   p90 ≤ 1.0 s and no paraphrased replies, else amend D3/D6 before stage 3.
3. **Stage 3 — Act (body-layer).** Wire validation in `_poll_transcripts` (memory
   `project_bl17_stage4_wire_validator_drift_speed_target`: the validator is where new fields get
   silently dropped — test through it); `PendingPick`; start at the two D2 points; reply handling
   (validate choice ∈ offered ids; act / D8 ask / say again); expiry at 1.5 s → "say again";
   supersession and refusal per the table below; D9 logs. Tests over the co-moving table.
4. **Flight card.** `#needs-flight`: the BL-B171 card's garbles plus deliberately mumbled
   commands; check speech-log `template_pick` rows afterwards.

### Co-moving Fields

New state: `CrewConsole._pending_pick: PendingPick | None` (utterance id, offered candidates,
deadline, correlation id, transcript). It moves with `_pending_repair`, `_pending_clarification`,
`_pending_confirmation` and `_brain_turns`; construction sites are only in the new start method
(grep `PendingPick(` at review).

| Transition | `_pending_pick` | others | must hold after |
|---|---|---|---|
| pick started (D2) | set (supersedes an older pick silently) | untouched; `_brain_turns` kept (D5) | brain post made *after* the field is set (same reason as `_start_brain_turn`) |
| any new transcript arrives (`handle_transcript` entry) | cleared, nothing spoken | handled as today | a later reply for the old id is discarded |
| reply `choice` valid, no missing | cleared | `handle_command` as a normal act | readback spoken; `match_step="brain"` logged |
| reply `choice` valid, missing values | cleared | `_pending_repair` opened (D8) | "say again <part>" spoken |
| reply `NONE` / invalid id | cleared | — | "say again" spoken once |
| deadline passed (drain tick) | cleared | — | "say again" spoken once; late reply discarded |
| refusal (`BL-15`) active at reply time | cleared | — | nothing acted; refusal line rules as today |
| addressed "Petrovich, …" | cleared | `_start_brain_turn` as today | pick reply discarded |

### Risks & Unknowns

- **Wrong picks act** — accepted by the user (BL-B173). Readback makes them visible; the
  `template_pick` log row makes them countable.
- **Filter quality is unmeasured**; stage 1's corpus check is its first measurement and the
  flight its second. Too wide → slower and more wrong picks on fragments; too narrow → intended
  command absent and the model says `NONE`.
- **Small-model compliance** with "repeat the line exactly" is untested for this prompt (stage 2
  gate). Measured precedent: tight one-line format held on ~20 runs for BR-1 prompts.
- **Latency** estimated, not measured, for this prompt (stage 2 gate). Ollama serialises with
  an addressed tool-loop round (`project_ollama_deliberation_chained_drops`).
- **brain-tool-calls U1 superseded for voice** — must be recorded there as "U1 REVISED for voice
  by BL-B174" at DoD (`docs/PROCESS.md`, superseding a decision), and `_handle_unaddressed_miss`'s
  docstring updated.
- **Brain not running** is common on bench runs; behaviour equals today's.

### Second-order effect

Every rule added later (BL-B172's boresight commands, BL-17 ports) becomes a step-4 candidate with
no extra work; when brain tool calling is finalised, the `template` reply is the seam that becomes
a direct command call (BL-B174 entry: *"Later … brain may directly call actions"*).

### Decisions Requiring User Input

**Answered 2026-12-18 (user, verbatim):** *"U1 - leave out for now, note down in the
conver-to-rule task to consider this item when implementing"* — noted in `[[BL-17]]` ("Left when
it resumes"). Diagram review: *"diagram ok. Go ahead"*.

- **U1: Legacy slotted commands (scan bearing NNN, report <clock/bearing>, select target,
  set identification, step) stay out of step 4 for now** — recommend: yes, out; why: they need a
  pattern to lay over a garbled transcript, which is the legacy→rules port BL-B173 left open; the
  December say-agains are mostly rule commands (marks, heading, altitude, speed), and the flight
  log will show whether these are missed.
