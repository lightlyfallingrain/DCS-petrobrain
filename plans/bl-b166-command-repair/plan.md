# BL-B166 — Voice command repair: plan

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

Inputs: `plans/bl-b166-command-repair/alignment.md` (goal check, E1–E11, user answers Q1–Q5 and the
scope correction), `docs/acceptance/2026-12-17-sortie-feedback.md` (the spec, verbatim),
`body-layer/ROADMAP/BL-B166.md`. Architect pass performed inline by the main loop under
`/non-agentic-workflow` (2026-12-17).

### Goal

A long voice command whisper half-gets either (1) still matches its template when only *fixed words*
were mis-heard, or (2) stays open while Petrovich reads back what he kept and asks for the named
missing part, and the pilot's short reply completes it — values always typed, never guessed.

### What exists, and what this plan reuses (step 3a)

| Concern | Existing mechanism | Reused how |
|---|---|---|
| Template grammar, typed values | `audio-adapter/src/rule_patterns.py` — `LiteralElement` (fuzzy ≥ `_WORD_REPAIR_FLOOR` 0.5), `WordSetElement` (fuzzy closed set: `IRSA`, `mark\|waypoint`), `SlotElement` (strict `SLOT_TYPES` consumers) | The new aligner walks the same elements and calls the same consumers; no second grammar |
| Matching seam | `command_matcher.match_transcript` → `MatchResult` → `TranscriptEvent` → `GET /transcripts/poll` → `body._poll_transcripts` → `CrewConsole.handle_transcript` | Two additive optional fields on the same path (Stage 2) |
| Held dialogue state with a window | `PendingConfirmation` + `CONFIRM_WINDOW_S` + late-answer grace in `crew_console.handle_transcript` | `PendingRepair` is the same shape, checked right after it |
| "When has the pilot heard it" | `CalloutScheduler.busy_until_sim` + `estimate_speech_duration_s` (sim-time estimate; `note_reply` extends it for every reply) | Window = `busy_until_sim` after the ask + `REPAIR_HOLD_S` + buffer (E5, user: *"estimate it and add extra buffer"*) |
| Pilot "say again" re-arm | `[[BL-B157]]` `_handle_say_again` re-arms a pending confirm via the `_print(confirm=…)` snapshot | Same snapshot pattern, `repair=` (E9) |
| Cancel words | `cancel_nevermind` ("nevermind", "never mind", "disregard") is already a resolved token | A resolved token ends the hold (E6) with no new vocabulary |

**Constants grep (step 3a widened):** `body-layer/config/defaults.toml` and `belief/` hold
`CONFIRM_WINDOW_S` (15 s, decision-to-answer, *not* from hearing) and `CONFIRM_LATE_ANSWER_GRACE_S`.
Neither governs this: the repair window starts when the ask has been *heard* (user answer), so it is
a new tunable `REPAIR_HOLD_S` (10 s) plus `REPAIR_HEARD_BUFFER_S`. In audio-adapter no constant
governs literal-miss tolerance; `_WORD_REPAIR_FLOOR` (per-word ratio) and `SEPARATION_MIN` (0.05) are
reused unchanged.

### Affected Modules / Files

- `audio-adapter/src/rule_patterns.py` — new aligner `align_pattern(elements, words, mode)`
  (tolerant literals, strict values, optional missing values); `holdable(rule)`;
  `value_elements(pattern)`.
- `audio-adapter/src/command_matcher.py` — `_match_rules` falls back to the aligner for holdable
  rules (Stage 1); `MatchResult.partial` and `.continuations` (Stage 2).
- `audio-adapter/src/transcript_queue.py`, `server.py` — carry the two fields to the poll row.
- `body-layer/src/body.py` — `_poll_transcripts` validates and passes them on.
- `body-layer/src/belief/crew_console.py` — `PendingRepair`, the repair branch in
  `handle_transcript`, the `_handle_say_again` re-arm.
- `body-layer/src/belief/voice_repair.py` (new, pure) — continuation choice and merge, so the
  console only holds state (the "actions vs when" shaping rule).
- `body-layer/src/belief/speech.py` — `render_repair_ask`.
- `body-layer/src/tuning.py`-declared constants in `voice_repair.py` → regenerated
  `body-layer/config/defaults.toml`.
- Tests in both subprojects; `audio-adapter`/`body-layer` `CLAUDE.md` only if a command list changes.

No new dependency. No change to `config/rules/*.lua`.

### Design Overview (diagrams)

**Where each decision lives.** Grammar stays in audio-adapter, dialogue state stays in body-layer;
the adapter stays **stateless** (it never learns a hold is open) — it reports, for every transcript,
what the words *could* be, and body-layer, which knows what was asked, picks.

```mermaid
flowchart LR
  subgraph AA["audio-adapter (grammar, stateless)"]
    W[whisper text] --> M[match_transcript]
    M -->|exact or likely-template| T[token + slots]
    M -->|shape clear, value missing| P[partial]
    M -->|fits a span of a holdable rule| C[continuations]
  end
  subgraph BL["body-layer (dialogue state)"]
    H[handle_transcript]
    R[(PendingRepair)]
    V[voice_repair: choose + merge]
    B[confidence bands]
    D[rule handler: mark N]
  end
  T --> H
  P --> H
  C --> H
  H <--> R
  H --> V --> B --> D
  H --> B
```

**The hold, as the pilot meets it.**

```mermaid
stateDiagram-v2
  [*] --> Idle
  Idle --> Act: exact or likely-template match
  Idle --> Held: partial of a holdable rule / ask "mark snail charlie uniform, say again rest"
  Idle --> Idle: partial of a short rule / "say again heading" (no hold)
  Held --> Act: reply completes it (merge)
  Held --> Held: reply fills some, still missing / ask for what is left
  Held --> Held: unrecognised reply or noise / re-ask (cap REPAIR_MAX_ASKS = 2)
  Held --> Held: pilot "say again" / repeat ask, window restarts
  Held --> Held: same rule half-heard again / merge two attempts, ask again
  Held --> Idle: different command or "Petrovich, ..." / drop hold, handle it normally
  Held --> Idle: "disregard"/"never mind" / drop hold
  Held --> Idle: window ran out / silent drop
  Held --> Idle: asks cap reached / "Say again?" and drop
  Act --> Idle
```

**The two examples, end to end.**

```mermaid
sequenceDiagram
  participant P as Pilot
  participant W as whisper + matcher
  participant Pv as Petrovich
  P->>W: "set mark snail charlie uniform five three one"
  W->>Pv: "set mark snail charlie uniform five tree won" (partial: digits missing)
  Pv->>P: "Mark snail charlie uniform, say again rest."
  Note over Pv: window = end of ask (estimated) + buffer + 10 s
  P->>W: "five three one"
  W->>Pv: continuation at <digits> = 5-3-1
  Pv->>Pv: merge C U + 5-3-1 (group replaced whole, E3)
  Pv->>P: "Mark 4."
```

### Definitions (the open assumptions, answered)

- **Value element** — a `SlotElement` or a `WordSetElement`; both carry a name and a value
  (`IRSA` letters and `mark|waypoint` are word-sets, not slots). **Literal** — a `LiteralElement`.
- **Holdable rule** — a rule with a pattern holding **≥ 3 value elements**: today exactly
  `set_mark_snail` (3) and `set_mark_from` (5), the two forms the goal check named. `scan mark N
  [radius …]` and `turn <dir> [<deg>]` (2) are not held — a repair would be no shorter than the
  command (goal check, "Which commands are long"). Derived from the pattern, so a new long rule
  gets it without a flag; see U3.
- **Never-guess** — `NEVER_GUESS_TOKENS` in body-layer (controls, engage, disengage, launch,
  weapons arm/safe, break turns, target selection). None is holdable today; the set is checked
  anyway so `[[BL-B168]]` inherits it.
- **Likely-template match (Stage 1)** — every value element matched under today's rules (slots
  strict, word-sets fuzzy ≥ floor); literals may be fuzzy, **substituted, dropped, or preceded by one
  extra word**, up to `LIKELY_MAX_LITERAL_MISSES` (1) misses, and at least two literals heard.
  **A word that could be a value — a number word, a digit homophone, an IRSA word — is never
  discarded as a substitute or an extra word**, and no extra word is allowed after a value
  element (where it could be the tail of a truncated value). Ratio = mean literal ratio, a miss
  scoring 0.
- **Partial (Stage 2)** — every literal heard (fuzzy; zero misses: "shape clear"), at least one
  value element missing or garbled. A garbled value element consumes the words up to the next
  literal that matches, or to the end. A value element followed by words that are not the next
  literal is garbled as a whole (the snail tail "5 tree won" → `digits` missing, never `5`).
- **Unique** — the best partial (or likely match) is ≥ `SEPARATION_MIN` ahead of any other rule's;
  otherwise nothing is held and the answer is today's "Say again?" (e.g. "set mark ⟨garbage⟩" fits
  both set-mark rules).
- **Continuation** — the transcript matches a contiguous span of a holdable rule's pattern,
  **strictly** (zero literal misses, no extra words), starting at any element. Body-layer accepts it
  only if the span **covers the asked element** (the first still-missing one). That admits all three
  of the user's forms (`snail C U 5 3 1` / `C U 5 3 1` / `5 3 1`) and `bearing 3 1 5`, and rejects
  `3 1 5` read as `origin_index`.
- **Merge** — held values, overwritten by every value the span carries (the group whole, E3);
  values after the span's end are kept (the user's `bearing 3 1 5` keeps the held distance). Two
  valid continuations that merge to different results → re-ask, never pick.
- **"Something else"** (Q1) — a fresh resolved token that is not a valid continuation, or
  `addressed=True`. A short command ends the hold (Q2). Unrecognised or noise keeps it (E8).

### Implementation Plan

**Stage 1 — likely-template matching (audio-adapter only).**
1. `rule_patterns.align_pattern(elements, words, *, allow_missing: bool)` — bounded backtracking
   over (element, word) with the definitions above; copies the word list per slot attempt
   (`_consume_heading` splices). Returns `slots`, `missing` (ordered names), `literal_misses`,
   `ratio`, `ambiguous`. Optional groups as today (greedy try, then skip).
2. `_match_rules`: when no rule matches exactly, try `align_pattern(allow_missing=False)` on
   holdable rules; a unique result is an ordinary `MatchResult(token=rule.id, …)` with its lower
   ratio. Exact matching and every non-holdable rule are untouched.
3. Tests: the logged transcripts (`docs/acceptance/2026-12-17-sortie-feedback.md`), e.g. a
   mis-heard `snail` / `from` / `mark` still matching; a number or IRSA word never dropped; a
   trailing extra word after `digits` rejected; `set mark bearing 0 0 0 2 km` **not** a likely match
   (origin missing is a value, not a literal); the whole existing matcher suite unchanged.

Act/confirm stays on the existing bands (U1): the values are as strict as in an exact match, so
the guess is only about fixed words, and the readback is the ordinary "mark N".

**Stage 2 — partial and continuations on the wire (audio-adapter).**
1. `MatchResult.partial: {rule, missing: [names], held: {name: value}, label, lead, garbled}` — only when
   no exact/likely match and a unique partial exists. `label`: the literal (or anchor word-set's
   resolved word) right before the first missing element, else `"rest"` when every missing element
   is the pattern's tail, else that element's name humanised. `lead`: the pattern's own canonical
   words and held values in order up to the first missing element, first literal dropped, a
   trailing anchor equal to `label` dropped (`mark snail C U` / `mark from waypoint 2`).
2. `MatchResult.continuations: [{rule, slots, covers: [names]}]` — every strict span match of a
   holdable rule, computed only when there is no exact match; ≤ one per (pattern, start).
3. `TranscriptEvent` + `to_dict` + `server.py` carry both, additive (absent = none).
4. Tests: partial label/lead for both rules and every element position; continuations for the
   user's three snail replies and `bearing 3 1 5`; nothing emitted for short rules' continuations.

**Stage 3 — the hold in body-layer.**
1. `body._poll_transcripts`: validate both fields (bounded sizes, value types as `_is_valid_slot_value`;
   malformed → field dropped, transcript kept) and pass them to `handle_transcript`.
2. `belief/voice_repair.py` (pure): `choose_continuation(pending, continuations) -> merged | None |
   AMBIGUOUS`, `missing_after(...)`. Tunables (`tuning.real`, bounds, `#:`): `REPAIR_HOLD_S` 10
   (3–30, user number), `REPAIR_HEARD_BUFFER_S` 1.5 (0–5, first cut over the uncalibrated
   `SPEECH_RATE_WPS` estimate), `REPAIR_MAX_ASKS` 2 (1–4, user U2). `NEVER_GUESS_TOKENS` here.
3. `crew_console.handle_transcript`: after the confirm and late-answer blocks, before
   `classify_response`:
   - pending and expired → drop silently, continue as a fresh transcript (Q3);
   - `token == "say_again"` → normal path; `_handle_say_again` repeats the ask and restarts the
     window (E9);
   - a valid continuation → merge; complete → `classify_response(rule, ratio, confidence)` →
     act / confirm as today (E11); still missing → ask for what is left (E8);
   - a transcript that is exactly bare "cancel" (normalised) → drop the hold **only**; it does not
     also reach `cancel_task` (plan check finding 1, U4) — the hold is the last thing said;
   - `addressed`, or a fresh token (incl. `cancel_nevermind`) → drop hold, continue normally (Q1, Q2, E6);
   - a fresh partial: same rule → merge the two attempts' held values (new over old) and ask
     again; other rule → replace the hold;
   - otherwise (unrecognised, noise) → re-ask; past `REPAIR_MAX_ASKS` → "Say again?" and drop.
   Not pending: a partial of a holdable, non-never-guess rule → open the hold and ask; of a short
   rule → "Say again <label>." with no hold (Q5); never-guess → today's "Say again?" (E7).
4. Window: `expires_sim = scheduler.busy_until_sim` read **after** `_print` has budgeted the ask
   (so queued speech ahead of it counts) `+ REPAIR_HEARD_BUFFER_S + REPAIR_HOLD_S`.
5. `render_repair_ask(lead, label)` → `"Mark snail charlie uniform, say again rest."`; a short
   rule → `"Say again heading."`. IRSA values spoken as their words, numbers digit by digit, like
   every other readback.
6. `_log_transcript` dispositions `repair_ask`, `repair_merged`, `repair_dropped` (with the reason)
   so the next sortie's speech log shows the hold working. A `repair_ask` row carries the words
   the missing element was heard as (the adapter's `partial.garbled`, ≤ 8 words), so a value word
   whisper mis-hears every time ("tree") becomes a homophone fix from data, not a fourth re-ask
   (plan check finding 2).
7. Tests: each state-diagram arrow, the Co-moving table below by construction site, the vignette
   from the goal check, and `PendingConfirmation` behaviour unchanged.

**Stage 4 — flight card** (`#needs-flight`, branch `main` after merge): snail and from-waypoint
marks with a deliberately garbled tail, a bare-digit reply, an earlier-start reply, "disregard",
"speed 200" during a hold, and a 15 s silence.

### Co-moving Fields

Build at implementation by `grep -n 'PendingConfirmation(\|PendingRepair(\|_pending_repair = '`.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `_pending_repair` | internal | partial of holdable rule (none pending) | set; `expires_sim` from `busy_until_sim` after the ask; `asks == 1` |
| `_pending_confirmation` | internal | merge completes into confirm band | set with **merged** slots; `_pending_repair is None` |
| `_pending_repair` | internal | merge completes into act | `None` before `handle_command` runs (a handler's own speech must not see a live hold) |
| `_pending_repair` | external (pilot) | "say again" token | unchanged content; `expires_sim` recomputed from the repeated ask |
| `_pending_repair` | external (pilot) | different token / addressed / never mind | `None`; the transcript then takes today's path unchanged |
| `_pending_repair` | internal | expiry (lazy, next transcript) | `None`; no speech |
| `_pending_repair` | internal | re-ask (unrecognised, still missing, same-rule partial) | `asks += 1`; `expires_sim` recomputed; `held`/`missing` updated by merge only |
| `_pending_repair` | external | BL-15 refusal | unchanged (as `_pending_confirmation` today) |
| `_confirmation_expired_sim` | internal | hold opened or merged | untouched by repair (independent grace) |

### Risks & Unknowns

- **Backtracking cost**: patterns ≤ 12 elements, transcripts ≤ ~20 words, misses capped at 1 →
  small; measured in a test on the longest real transcript, not reasoned.
- **Window estimate**: `SPEECH_RATE_WPS` is uncalibrated, so the start of "heard" can be off by a
  second or two — the buffer covers it, as the user allowed.
- **A noise hallucination re-asks** inside a hold instead of reaching the brain — accepted by Q1;
  capped by `REPAIR_MAX_ASKS`.
- **`set mark bearing … km`** (BL-B167 form) becomes a partial of `set_mark_from`? No: `from` is a
  missing *literal*, so partial needs zero literal misses → today's "Say again?" (goal check
  finding 4 avoided until BL-B167).
- **Likely-template false positive into a legacy phrase**: the cross-pipeline `SEPARATION_MIN`
  check in `match_transcript` already makes a near-tie ambiguous (confirm band).

**Second-order effect:** `[[BL-B168]]` (target forms, next per the user) inherits holdability,
`NEVER_GUESS_TOKENS` and Q4's "asking is not guessing" without new machinery; the brain-layer
template pick, later, slots in where a non-unique partial now falls back to "Say again?".

### Amendment 2 (2026-12-17) — IRSA letters read by sound where a letter is expected

**User, verbatim:** *"the IRSA phonetic alphabet may need similar fuzzy mathcing where it is
expected, similar to numbers."*

Measured (sound key vs spelling, against the 26 IRSA words): the sound key resolves alfa, charly,
juliet, leema, kebec, siera, yanky, keylo, zoolu, novembre at 0.9–1.0, and keeps command words out
(bearing 0.36, heading 0.55, mark 0.57, from 0.67, the 0.57). Spelling alone scored bearing/tango
0.5 — at today's word-set floor. Not closed by either: gulf→golf, mic→mike (table). Whisper writes
"x-ray"/"fox trot" as **two words** after normalisation.

Built: `rule_patterns.resolve_irsa(words, i, stop)` for every IRSA word-set position (exact,
`IRSA_SOUND_ALIKES` table, two-word forms, sound key ≥ 0.8 and ≥ 0.2 ahead), replacing the 0.5
spelling fuzz there; a digit is still never a letter; `stop` as for digits. Other word-sets
(directive sets like left|right) are unchanged.

### Amendment 1 REVISED (2026-12-17) — sound-alike digits, replaces item 2 of Amendment 1 below

Measured first: `_DIGIT_WORD_HOMOPHONES` already existed (to/too/for/fore/free/tree/won/ate/niner/
oh) and a December decision had rejected char-ratio digit fuzz (vocabulary words `height`/`eighty`
0.91, `seventy` 0.83, `right`/`sight`/`night`/`on` 0.80 against a digit word). The legacy
`vocabulary.parse_bearing` reader and the number-word phrase path did not use the table at all.

**User, verbatim:** *"In command templates, *all* places that except number/digit must do that
sound-alike matching. "seven" vs "seventy": we already use "7 0" for this reason. We can make it
Petrobrain default. A couple of exceptions: "X hundred" "X thousand" "X thousand Y hundred" that
are usefull for altitude commands. / "height" - not used, "altitude" is the correct word /
"right/sight/night" - fuzzy match to digits *only when digit/number is excepted*. "scan <direction>
o'clock" expects number for `direction`. "scan right|left|ahead" does not expect number. / 1 -
sound-alike table only - yes. / 2 - yes and warn me if we're about to create command strutures that
cause problems when fuzzy mathcing. / 3 - it's about speech, not writing, even though we have to
analyse it as text. souns alike is the correct approach."*

**Stage 0, as built:**
1. One resolver, `vocabulary.resolve_digit_word(word, stop_words)`: exact digit word or numeral →
   the sound-alike table (moved to `vocabulary.DIGIT_SOUND_ALIKES`, extended with fife, sex, nein,
   wan, sven, tu) → a **sound-key** fallback: both words respelled to a crude phonetic key
   (th→t, igh→ai, eigh→ei, ph→f, doubled letters collapsed …) against spoken respellings of the
   digits, accepted at key ratio ≥ 0.8 and ≥ 0.2 ahead of the next digit (first cuts). Measured:
   accepts wan, tree/tri, sven/seben, nain, zeero, sicks, too/tu; rejects right, sight, night,
   the, then, fine, on, hero, degrees, radar, bearing — none of them *sounds* like a digit.
2. **Only where a number is expected**: every numeric `SlotType` consumer (digit runs, heading,
   snail digits, the units word of a number phrase, o'clock hours) and the legacy bearing reader.
   A word the pattern's **next element** could take is never read as a digit (`stop_words`).
3. Number-word phrases gain **"X thousand"** and **"X thousand Y hundred"**; digit-by-digit stays
   the default spoken form. Tens/teens words ("thirty", D14's "turn left thirty") are **kept** —
   with no spelling fuzz there is no seven/seventy clash to remove them for (main loop; say if they
   should go).
4. **Hazard warning** (user's "warn me"): `rule_patterns.digit_hazards(rules)` lists every word a
   pattern lets follow a numeric slot that would itself read as a digit; `server.py` logs each on
   `PUT /rules`, and a test asserts the shipped rule files have none.

### Amendment 1 (2026-12-17) — digits fuzzy-resolved where a digit is expected (item 2 superseded above)

User, on U1: *"There is a fixed set of possible digits, 0-9. When a digit is expected, fuzzy match
to possible digit words. With that "five tree won" when expecting <heading> is known to be digits.
five is 5. tree is most probably three. won is phonetically very close to one. So digits must be
individually fuzzy mathced, when a digit is expected."*

Measured (difflib char ratio, the matcher's own measure): `tree`→three 0.89, `for`→four 0.86,
`sven`→seven 0.89 resolve cleanly; `won` ties two/one at 0.67, `ate`→three 0.50, `the`→three 0.75,
`fine` ties nine/five 0.75. Spelling is not sound, so char ratio alone would read wrong digits.

**So, Stage 0 (before Stage 1), audio-adapter, every digit-consuming slot** (`_consume_digit_run`,
`_consume_heading`, `_consume_snail_digits`, the natural-number path's digit words):
1. A per-digit **sound-alike table**, extending `_DIGIT_WORD_HOMOPHONES` (today "to"→2): won/wan→1,
   tree/free→3, for/fore→4, fife→5, sex→6, ate→8, nein→9 (first cut; grows from `partial.garbled`
   in the speech log, finding 2).
2. Otherwise **char-ratio fuzzy against the closed digit set**, accepted only at ≥ `DIGIT_FUZZY_FLOOR`
   (0.8, first cut) **and** ≥ `SEPARATION_MIN` ahead of the second-best digit. Not accepted → the
   word is not a digit; the slot is short/garbled and, for a holdable rule, becomes a repair ask.
3. A fuzzy digit never takes a word that matches the pattern's **next literal** (greedy guard,
   e.g. a `quantity` run before "bearing").
4. Each fuzzy-resolved digit lowers the match's ratio as a repaired literal does, so it shows in
   `match_ratio` and the speech log. Bands unchanged.
5. Applies to **every** digit position, flight commands included (main-loop assumption, stated to
   the user). Tests: the table above as cases; the whole matcher suite unchanged.

### Decisions Requiring User Input

**Answered 2026-12-17 (user, verbatim):** *"U1 - yes, but [Amendment 1] … U2 - show an example /
U3 - yes / U4 - yes, also "disregard""* — U1 yes with Amendment 1; U3 yes; U4 yes, and
"disregard"/"never mind" (`cancel_nevermind`) also drop only the hold, never anything else; U2
pending an example.

**Answered 2026-12-17 (user, verbatim), after the example:** *"3 is too many. max 2. This is the
reason for the fuzzy matching, this kind of multiple say-again must be rare. / fuzzy digits, yes
everywhere a digit is expected. / Similarly, long command matching is not about marks only, they
are just the example at hand."* — **U2: `REPAIR_MAX_ASKS` = 2** (bounds 1–4). Amendment 1's scope
confirmed: every digit position. Holdability and likely-template matching are **generic** — derived
from any rule's pattern (U3), never keyed on mark tokens; Stage 1–3 tests include a synthetic
non-mark long rule so nothing set-mark-specific creeps into the code.

- **U1: A likely-template match (fixed words mis-heard, values exact) acts like an exact one —
  same bands, ordinary "mark N" readback.** — recommend: yes; why: values are as strict as an exact
  match, and marks are cheap to redo (*"with marks, not much"*); a confirm would add back a round trip.
- **U2: Re-ask cap inside one hold: 3 asks, then "Say again?" and drop.** — recommend: 3; why:
  noise can keep a hold alive (Q1), and three misses in a row means the reply form is not working.
- **U3: "Holdable" = a rule pattern with 3 or more values (today the two set-mark forms), derived,
  no per-rule flag.** — recommend: derived; why: no new Lua surface; a flag can come with BL-B168 if
  a target form needs one.
- **U4: Bare "cancel" while a hold is open drops only the held command, not your standing task.**
  — recommend: yes; why: today "cancel" alone is `cancel_task`, so saying it to drop a half-heard
  mark would also stop a running scan; "cancel task" (two words) still cancels the task.
