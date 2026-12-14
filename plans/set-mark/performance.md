### Performance Review

Batch: BL-19 Set Mark, Stages 1-6 + fix rounds (Amendment 1, Amendment 2, review-fix round) ·
`f0ef35e7`..`1a754ccc`

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; marks are in-game map positions spoken to a simulated Mi-24P crew member, nothing here
touches real hardware.

### Method

Measured directly against the real shipped code, not estimated:

- `audio-adapter/src/rule_patterns.py`'s `compile_rules` run against the real, full shipped rule
  set (`body-layer/config/rules/*.lua` — `flight.lua`, `fence.lua`, `briefing.lua`, `marks.lua`),
  29 rules total, extracted by parsing each `when.speech(...)` call's own pattern text out of the
  real `.lua` source (no `lupa` dependency needed for this — `compile_rules` itself takes plain
  `(id, patterns)` tuples).
- `audio-adapter/src/command_matcher.py`'s `match_transcript` against those same 29 compiled
  rules, for the new `set_mark_snail` command (the 26-letter-word-set x2 pattern) and others.
- `body-layer/src/mission_memory/mark_geometry.py`'s `resolve_snail`/`offset_from_mark` directly,
  using a fresh `body-layer` venv (`/opt/homebrew/bin/python3.14 -m venv`, `pip install pyproj
  numpy`) — no issues building it.
- **Can-this-harness-fail probe** (per this role's own standing rule): wrapped `parse_pattern` to
  add a 1 ms sleep per pattern call inside `compile_rules` and confirmed the measured wall time
  rose by the expected amount (16.9 ms -> 62.0 ms for 34 patterns, i.e. ~1 ms/pattern as injected)
  before trusting the baseline number below. The harness is sensitive to real cost, not reporting
  a zero.

### Findings

#### `compile_rules`'s 26-letter-word-set x2 pattern (`set_mark_snail`)

- **Location:** `audio-adapter/src/rule_patterns.py::compile_rules`, triggered by `PUT /rules`
  on every mission (re)start and rule-version mismatch retry.
- **Risk flagged in the plan (R2):** the phonetic-alphabet word-set (26 alternatives) is far
  larger than any existing word-set slot, and `[[bl17-multi-pattern-cost-shape]]`'s own prior
  measurement shows `compile_rules`'s rule x rule collision pass scaling ~O(n²·p²) in rule count
  and patterns/rule — a large word-set inside one pattern could multiply that rule's own sample
  count materially, against the 5.0 s `PUT /rules` timeout (`audio_client.py::_DEFAULT_TIMEOUT_S`).
- **Measured:** the full real 29-rule shipped set compiles in **16.85 ms**; the same set *without*
  `marks.lua`'s four rules (25 rules) compiles in **11.10 ms** — marks.lua's own four rules,
  including `set_mark_snail`'s two 26-word word-sets, add **~5.75 ms**. Adding `set_mark_snail`
  alone to the 25-rule baseline costs ~1.1 ms over baseline. All well under 1% of the 5.0 s
  timeout. R2's concern does not materialize at this project's real rule count — confirmed by
  measurement, not by re-deriving the multi-pattern memory's n/p curve.
- **Action:** MONITOR (not NOW). Re-measure if rule count or word-set size grows materially — the
  existing `[[bl17-multi-pattern-cost-shape]]` finding (danger zone starts around n=200, p=3)
  still bounds when this would need revisiting, and this stage is nowhere near it.

#### `match_transcript` on the new slot types and the 26-word word-set rule, per PTT release

- **Location:** `audio-adapter/src/command_matcher.py::match_transcript`, called once per spoken
  utterance (human-paced, always followed by a whisper-cli subprocess call costing hundreds of ms
  to low seconds).
- **Measured** (29 real compiled rules, 500 reps/transcript): `set_mark_snail` hit 1,172 us/call;
  `mark_here` hit 1,170 us/call; `set_mark_from` hit 452 us/call; free-speech miss 1,013 us/call;
  legacy-ish miss 1,006 us/call. All sub-1.2 ms, three-plus orders of magnitude below whisper-cli's
  own latency — same conclusion `[[bl17-rule-engine-cost-shape]]`/`[[bl17-stage3-4-cost-shape]]`
  already reached for this codebase's shape of cost.
- **Action:** MONITOR, consistent with prior passes on this same hot path. No action now.

#### `match_pattern_with_ratio`'s per-attempt word-list copy (Amendment 2 fix round)

- **Location:** `audio-adapter/src/rule_patterns.py::match_pattern_with_ratio` — now does
  `local_words = list(words)` on every call, to stop `_consume_heading`'s mid-match splice from
  mutating the caller's shared word list across pattern/rule attempts.
- **Risk:** a per-request allocation on a hot path, in principle against "no per-request
  allocations on hot paths." In practice: `words` is the one short transcript's word list (a
  handful to ~15 words), copied once per pattern attempt (n_rules x patterns/rule times per
  transcript, human-paced). Folded into the `match_transcript` numbers directly above — no
  separate measurable delta; the real correctness bug this fixes (a splice leaking between
  attempts) is a larger risk than the copy's cost.
- **Action:** MONITOR. This is the right fix for the bug it closes; the allocation is bounded by
  transcript length and rule count, both tiny, and already inside the sub-1.2ms numbers above.

#### `_consume_heading`'s mid-match digit splice

- **Location:** `audio-adapter/src/rule_patterns.py::_consume_heading`.
- **Risk:** none credible — runs once per bearing-slot match attempt inside an already-cheap
  per-transcript path (folded into the numbers above), and only splices when a merged numeral
  word needs splitting (rare in practice, bounded work even when it does: a handful of character
  list-inserts).
- **Action:** none required.

#### `normalize_for_match`'s new decimal-point regex

- **Location:** `audio-adapter/src/vocabulary.py::normalize_for_match`, one `re.sub` with a
  negative-lookaround pattern, run on every transcript before any matching happens.
- **Risk:** none credible — one regex pass over one short transcript string, per PTT release
  (human-paced). Already folded into the `match_transcript` numbers above (which call
  `normalize_for_match` internally) — no separate measurable delta visible against the pre-change
  baseline at this transcript length.
- **Action:** none required.

#### `resolve_snail`/`offset_from_mark` — per-candidate `pyproj` transforms

- **Location:** `body-layer/src/mission_memory/mark_geometry.py`.
- **Risk flagged in the brief:** up to 7 zones x 2-3 bands (Kola, the worst case per D6's own
  table) of `pyproj`-backed coordinate transforms per spoken `set mark snail` command, run
  synchronously on the poll thread inside `handle_command`.
- **Measured** (fresh `body-layer` venv, real `dcs_coords`/`pyproj`, synthetic Kola-sized region,
  worst-case 7-zone enumeration): `resolve_snail` **0.071 ms**/call; `offset_from_mark`
  **0.006 ms**/call (both averaged over 50 calls). `pyproj`'s own transform cost is far cheaper
  than this plan's own worry suggested — not a credible risk even at the worst-case candidate
  count, and this runs once per spoken command (human-paced), never per poll.
- **Action:** none required.

#### `body.py`'s `ownship_history` ring buffer (Stage 3)

- **Location:** `body-layer/src/body.py`, `ConsolePerceptionRunner.ownship_history` (a `deque`,
  `maxlen=OWNSHIP_HISTORY_DEPTH`, default 10, bounds 3-60 via `tuning.whole`).
- **Risk:** none — one `deque.append` per poll (O(1), bounded), the same shape `_terrain_sent`'s
  own ring already uses in this codebase. `ownship_at_or_before`'s lookup is a bounded linear scan
  over at most 60 samples, called once per `mark.here()` invocation (human-paced), not per poll.
- **Action:** none required.

### Verdict

APPROVED

No change requests. Every hot-path addition this batch measured either negligible in absolute
terms (sub-millisecond) or negligible as a fraction of its own governing budget (the `PUT /rules`
5.0 s timeout) — the one risk the plan itself flagged as worth measuring (R2, the 26-word
word-set's effect on `compile_rules`) was checked directly against the real shipped rule set and
does not materialize. Nothing here needs mitigation now; `[[bl17-multi-pattern-cost-shape]]`'s
existing n≈200/p=3 danger-zone finding is still the number to re-check if rule count or word-set
size grows materially from here.
