# BL-B175 — Whisper vocabulary that keeps fitting — plan

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

Architect pass 2026-12-18, performed inline by the main loop (`/non-agentic-workflow`, session
model). Inputs: `body-layer/ROADMAP/BL-B175.md` (the user's design answers, verbatim),
`plans/bl-b175-whisper-vocabulary/alignment.md` (goal check ALIGNED, E1–E10, Q1–Q3 answered).

### Goal

Make whisper's prompt keep fitting its 224-token cap as commands grow, without ever making in-mode
commands harder to hear: letters move to a targeted second pass, out-of-mode rule words are the
first thing cut when over budget, a failed number slot is re-listened before "say again", and every
flight clip carries enough to re-bench it.

### What already exists (step 3a / "do not reinvent")

| thing | where | used how |
|---|---|---|
| token counter + fitter, fail-loud `prompt_truncated` | `audio-adapter/src/whisper_prompt.py` (BL-B130) | generalised, not replaced |
| prompt cache keyed by rules version | `rule_patterns.CachedRulePromptProvider` | key widened to `(version, modes)` |
| rule `category` on `PUT /rules` | `server._handle_put_rules`, body-layer `audio_client.put_rules` | rides alongside a new per-rule `mode` |
| the mode itself | body-layer `rules/gates.py` (`_require_controls`), `CrewState.has_controls` / `.seat` | one declared map category → mode |
| poll every 1.0 s (`_DEFAULT_POLL_INTERVAL_S`) carrying `X-Rules-Version` | `body.py`, `audio_client.get_transcripts` | the poll also carries the current modes |
| repair "say again <slot>" (`partial`), step-4 `pick_candidates` | `rule_patterns.partial_match`, `template_pick` | triggers for the second pass |
| clip log (`--clip-log`, D's first half) | `clip_log.py`, merged `99bb5d44` | gains second-pass, mode, channel fields |
| phrase bench | `tools/phrase_bench.py` | gains the new prompt variant and a two-pass mode |

**Constants checked** (step 3a widened): `WHISPER_PROMPT_TOKEN_CAP` 224, `PROMPT_TOKEN_BUDGET` 220,
`REPAIR_WORD_FLOOR` 0.75, `_DEFAULT_POLL_INTERVAL_S` 1.0 s. **No new temporal or threshold
constant is introduced.** Nothing new changes what Petrovich does in body-layer, so `tuning.py` is
not touched; audio-adapter has no loader (root `CLAUDE.md`).

### The measured fact that shapes B

The 2026-11-18 bench (`audio-adapter/research/2026-11-18-state-hint-bench.md`): **reordering the
prompt** (flight words first) cost 3 ok and added 1 wrong command; **removing out-of-state words**
cost 12 ok and added 2. So:

- **Tiers never reorder the prompt.** Word order stays exactly `to_prompt`'s order today. A tier
  decides only *what is cut, and in what order*, when the prompt is over budget.
- **Nothing is cut while everything fits.** Today, with IRSA out, ~186 of 220 tokens: tiers are dormant
  insurance (alignment Q1, answered: build thin, prove on a synthetic oversized rule set).

### Design Overview (diagrams)

Who owns what:

```mermaid
flowchart LR
  subgraph BL[body-layer]
    G[gates.py<br/>CATEGORY_MODE:<br/>flight_control* → flying]
    CS[CrewState<br/>has_controls, seat]
    AC[audio_client]
    G --> AC
    CS -->|current modes| AC
  end
  subgraph AA[audio-adapter]
    R[RuleRegistry<br/>rules + per-rule mode]
    M[current modes]
    P[CachedRulePromptProvider<br/>key = version, modes]
    F[fit_prompt<br/>tiers, IRSA excluded]
    W[whisper pass 1]
    MT[match_transcript]
    SP[second_pass<br/>targeted prompt]
    W2[whisper pass 2]
    CL[clip log]
  end
  AC -->|PUT /rules<br/>id, patterns, category, mode| R
  AC -->|GET /transcripts/poll?modes=flying| M
  R --> P
  M --> P
  P --> F --> W --> MT --> SP
  SP -->|needs pass| W2 --> MT2[match again] --> CL
  SP -->|no pass| CL
```

One clip through the pipeline (C sits between BL-B173's step 1 and step 3, and before BL-B174's
question):

```mermaid
flowchart TD
  A[clip, channel ics] --> B[pass 1: in-mode prompt,<br/>digits in, IRSA out]
  B --> C{match result}
  C -->|rule with a letter slot matched| T1[pass 2: letters]
  C -->|partial: letter or number slot missing| T2[pass 2: that slot's words]
  C -->|no match; best step-4 candidate<br/>has a letter slot| T3[pass 2: letters]
  C -->|anything else:<br/>legacy, short, complete numbers| OUT1[use pass 1]
  T1 & T2 & T3 --> D{pass 2 matches the<br/>same rule, complete?}
  D -->|yes| OUT2[use pass 2]
  D -->|no| OUT1b[use pass 1 → say again / ask,<br/>as today]
```

Drop order when over budget (first cut first), prompt order untouched:

```mermaid
flowchart LR
  K[never cut:<br/>framing, static vocabulary incl. digits,<br/>handover + always rules,<br/>in-mode rule words] --- X[cut first:<br/>words used only by<br/>out-of-mode rules]
  X --> E{still over?}
  E -->|in current mode| L[nothing spoken —<br/>logged as truncated]
  E -->|any mode, at PUT /rules| LOUD[prompt_truncated →<br/>action file error, BL-B130]
```

### Answers to the goal check's open assumptions

- **What "mode" is.** A set of mode tags from `CrewState`: `flying` when `has_controls`. A rule's
  mode comes from its category via one declared map in `rules/gates.py`
  (`flight_control*` → `flying`; `always`, `flight_handover` → none, i.e. always in mode). **Seat is
  carried on the wire (`copilot`/`pilot`) but tiers nothing yet**: the 9K113 commands are legacy
  phrases with no category (`vocabulary.PHRASES`), so there are no seat-tagged words to rank. They
  gain a category if BL-B173's open question folds legacy phrases into rules. That is said here, not
  stubbed (`gates.py` module docstring: categories are declared when their rules are ported).
- **Tiers when everything fits.** Nothing happens (above).
- **Handover words.** Category `flight_handover` has no mode, so it is never cut, in every mode (E7).
- **IRSA pass trigger when the fixed words broke.** T3: the best step-4 `pick_candidate` names a
  rule with a letter slot (alignment's "would serve" option).
- **Second pass vs BL-B174's question.** The second pass runs inside `/transcribe`, before the row is
  queued, so body-layer only ever sees the better of the two. Its "say again" / BL-B174 question
  happens only when pass 2 also failed (E6).
- **What is measured, on what.** Stage 1 and Stage 3 bench on the offline corpora (`raw` 252 clips,
  `bl17-stage3c` 164). **No recorded clip contains letters** (user, 2026-12-18; checked on disk:
  the only letter rule is `marks.lua` `set_mark_snail`, newer than every corpus). So E5 is not
  measurable offline — see U1.
- **Flight-clip retention.** Keep all (Q2). No purge code.

### Affected Modules / Files

audio-adapter:
- `src/whisper_prompt.py` — `fit_prompt(rule_words_by_mode, modes, counter)`: IRSA excluded from the
  first pass (unless the same word is also a static-vocabulary or non-letter rule word); tier cut
  order replaces `EXPENDABLE_WORDS`; `PromptFit` gains `modes`; new `worst_overflow(...)` fits every
  mode combination the pushed rules use and returns in-mode words that cannot fit in any of them.
- `src/rule_patterns.py` — `CompiledRule` gains `mode: str | None`; `rule_words` gains an option to
  leave letter word sets out; `CachedRulePromptProvider` keyed by `(version, modes)`; `RuleRegistry`
  holds current modes (set from the poll).
- `src/server.py` — `PUT /rules` accepts optional per-rule `mode` (closed set: `flying`; unknown →
  400) and reports `prompt_truncated` from `worst_overflow`; `GET /transcripts/poll` reads `modes`
  (comma list, closed set, unknown tags ignored and logged once); `POST /transcribe` accepts optional
  `channel` (`ics` default; any other value → 400 "no profile for channel", E10) and runs the second
  pass; clip log row gains `channel`, `modes`, `second_pass`.
- `src/channel_profile.py` (new, small) — `ChannelProfile(name, framing, static_words)`, one entry
  `ics` built from today's `_PROMPT_FRAMING` + `_STATIC_RECOGNISED_WORDS`. The structure for part A;
  radio gets an entry with `docs/concept/wingbrain.md`.
- `src/second_pass.py` (new) — `plan_second_pass(result, rules) -> SecondPass | None` (triggers
  T1–T3, the rule and slot kind) and `targeted_prompt(rule, kind)`: framing + that rule's own fixed
  words + the slot alphabet (IRSA words for a letter slot, digit words for a number slot; composed
  number words stay out, user 2026-11-17, `rule_words` docstring); `choose(first, second, rule_id)`.
- `src/stt_engine.py` — `transcribe(wav, prompt=None)`: an explicit prompt overrides the provider
  for this one call; `STTEngine` protocol and test fakes follow.
- `src/clip_log.py` — the new row fields; schema note in its docstring.
- `tools/phrase_bench.py` — prompt variant `D_tiered` (today's rules, IRSA out, current mode) and a
  `--two-pass` mode that scores the pipeline end to end.

body-layer:
- `src/rules/gates.py` — `CATEGORY_MODE` (closed, beside `GATE_REGISTRY`) and
  `active_modes(state) -> frozenset[str]`.
- `src/belief/audio_client.py` — `put_rules` sends `mode` per rule; `get_transcripts(modes=...)`
  adds the query string.
- `src/body.py` — the poll passes `active_modes(crew_console.current_crew_state())`; the push
  passes each rule's mode.
- Tests in both subprojects; `audio-adapter/CLAUDE.md` structure section; `body-layer/config/rules/
  README.md` one paragraph (what a category's mode does to the prompt).

### Implementation Plan

**Stage 1 — first pass: IRSA out, tiers, channel profile (audio-adapter only).**
Build the tiered `fit_prompt`, `worst_overflow`, `ChannelProfile`, per-rule `mode` and `modes` on
the wire, the `(version, modes)` cache key. Unit tests: (a) the shipped rules fit with nothing cut
and no IRSA word in the prompt; (b) **synthetic oversized rule set** — flight-only words cut when
not flying, kept when flying, nothing spoken, `prompt_truncated` names only in-mode words that
cannot fit in some mode (E2, E8, Q1); (c) handover words survive every mode (E7); (d) digits 0–9
always present (E3); (e) prompt word order identical to `to_prompt`'s minus cut words.
**Gate, before Stage 2:** bench `A_full` (today's fitted prompt) vs `D_tiered` on `raw` and
`bl17-stage3c`, result in `audio-adapter/research/2026-12-18-tiered-prompt-bench.md` (E1). Below
the U2 threshold → stop and bring it to the user.

**Stage 2 — body-layer sends the mode.** `CATEGORY_MODE`, `active_modes`, `mode` per rule on the
push, `modes` on every poll. Tests: map covers every `GATE_REGISTRY` key (a new category without a
mode decision fails a test); poll URL carries `modes=flying` exactly when `has_controls`. An older
adapter ignores both (additive wire). Mode lag after a handover is at most one poll (1.0 s), which
only matters once something is cut — accepted, stated here.

**Stage 3 — the targeted second pass (audio-adapter).** `second_pass.py`, engine prompt override,
wiring in `_handle_transcribe`, clip log `second_pass: {trigger, rule, kind, prompt, transcript,
used, duration_s}`. Tests with a scripted fake engine: T1/T2/T3 each fire; legacy tokens, bare
words, complete number matches and addressed clips never fire (E4); pass 2 wins only when it matches
the same rule completely, otherwise pass 1's result goes out unchanged (E6); `fitter.last` is not
overwritten by the targeted prompt. Bench: `--two-pass` on `bl17-stage3c` for number slots (T2),
appended to the Stage 1 research note.

**Stage 4 — letters measured (needs U1).** Record the letter set, bench T1/T3 against pass 1
alone, append to the note (E5). If U1 is "wait for flights", this becomes the card's job and the
entry carries `#needs-flight`.

Stages 1–3 are one batch (perf + security once, after Stage 3).

### Co-moving Fields

Externally written: rules (`PUT /rules`), modes (poll). Internally derived: cached prompt, last fit.
Construction sites to grep at implementation: `CachedRulePromptProvider(`, `PromptFit(`,
`RuleRegistry(`, `.swap(`.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `registry.rules`/`version` | `PUT /rules` | push | cache key misses on next read; `prompt_truncated` computed from `worst_overflow` over the new rules, not from `fitter.last` |
| `registry.modes` | poll `?modes=` | handover (mode change) | next `/transcribe` prompt is fitted for the new modes; no error spoken, no `PUT /rules` response involved (E8) |
| cached prompt | provider | either change above | equals `fit_prompt(rules, modes)` for the *current* pair, never a mix |
| `fitter.last` | provider rebuild only | second pass | unchanged — the targeted prompt never goes through the fitter, so the clip log's `prompt_*` fields describe pass 1 |
| clip log `prompt_*`, `modes` | `_handle_transcribe` | mid-decode push or handover | read once before pass 1 (existing rule, `server.py` comment), so a race cannot mislabel the clip |

### Risks & Unknowns

- **Removing IRSA from the first pass is itself a removal**, and the one bench of removal said it
  hurt unrelated phrases. Stage 1's gate exists for this. Fallback if it hurts: leave IRSA in pass 1
  while it fits and cut it first (BL-B130 behaviour), still giving letters the second pass.
- **Letter accuracy (E5) is unmeasured until U1 or a flight.** The design rests on the user's
  direction and whisper's general-English knowledge of the alphabet.
- **Second pass latency:** one more whisper call, p90 ~0.86 s (`vocabulary.to_prompt` docstring
  bench) on letter commands and failed number slots only. User accepted the delay for these.
- **Two whisper processes at once** (`ThreadingHTTPServer`, a pass 2 overlapping the next clip):
  CPU contention on the Mac. Perf stage looks at it; PTT clips are seconds apart.
- **T3 could fire on noise** whose best step-4 candidate happens to be `set_mark_snail`. Pass 2 must
  match that rule completely to be used; otherwise nothing changes from today. Cost is latency only.
- Wire is additive both ways; both ends restart together in normal use anyway.

### Second-order effect

Makes BL-B173's open question (fold legacy phrases into rules) more valuable: once the 132
hand-written tokens have categories, the seat axis and the 9K113 commands become tierable with no
further structure. BL-B172 (next in X-T32) is unaffected.

### Decisions Requiring User Input

**Answered 2026-12-18 (user, verbatim):** *"U1 - ok / U2 - ok"* — both recommendations accepted:
the user records the letter set before DoD; Stage 1's line is no new WRONG and ok ≥ `A_full`.

**U3 answered 2026-12-18 (user, verbatim):** *"A"* — the Stage 1 bench missed U2's line by one
WRONG on bl17-stage3c (+4 ok, -5 miss, two new matcher false-accepts, one WRONG removed;
`audio-adapter/research/2026-12-18-tiered-prompt-bench.md`). The tiered prompt (no IRSA in pass 1)
is kept; the two false-accepts are filed as [[AA-B9]].

- **U1: How is "letters heard better" (E5) measured?** No recorded clip has letters. Recommend:
  you record a small set with `tools/record_corpus.py --phrases-file` (~8 snail phrases × 4 takes,
  about 10 minutes, on the Mac), before DoD. Alternative: ship on unit tests and let `--clip-log`
  flights measure it (`#needs-flight`).
- **U2: Stage 1's pass/fail line on the bench.** Recommend: no new WRONG command against `A_full`,
  and ok count not lower than `A_full`'s. Whisper at temperature 0 is near-deterministic, so any
  drop is real. If it fails: stop and ask, with the fallback above as the default proposal.
