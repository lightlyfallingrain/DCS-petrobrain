# BL-B171 — Garbled short commands act on the likely match: plan

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

Inputs: `plans/bl-b171-short-fuzzy/alignment.md` (goal check, E1–E7, Q1–Q2),
`docs/acceptance/2026-12-17-sortie-feedback.md` ("Evening sortie"), `body-layer/ROADMAP/BL-B171.md`,
`BL-B173.md` (the four-step pipeline this is step 3 of), `plans/bl-b166-command-repair/plan.md` (the
aligner reused here). Architect pass performed inline by the main loop under `/non-agentic-workflow`
(2026-12-17).

### Goal

A short command STT garbled past today's matching acts on the command it most likely was — a rule
command whose fixed word was mis-heard, or a phrase-table command that *sounds* like the transcript —
with the ordinary readback, while a clip that sounds like nothing still gets "say again"; and
"mark them" marks the last-mentioned group.

### What exists, and what this plan reuses (step 3a)

| Concern | Existing mechanism | Reused how |
|---|---|---|
| Fixed word mis-heard, values strict | `rule_patterns.likely_match` / `align_pattern` (BL-B166 Stage 1), gated to holdable rules | Gate widened to every rule, with a floor for short ones (Stage 2) |
| Phrase-table fuzz | `command_matcher._phrase_match_ratio` (word sequence, char-ratio repair ≥ `_WORD_REPAIR_FLOOR`), `MATCH_FLOOR` 0.6 | Unchanged; the sound pass runs only where it found nothing (Stage 3) |
| Sound of a word | `vocabulary._digit_sound_key` (BL-B166 Amendment 1 REVISED; th→t, igh→ai, doubled letters …) | Made public as `sound_key`, applied to phrase words — not a second phonetic scheme |
| Near-tie between commands | `SEPARATION_MIN` (0.05) → `ambiguous=True` → body-layer confirm | Same constant and disposition; competitor = a different verb (U1, U2) |
| Referent words | `vocabulary.REFERENT_WORDS` `("it", "that")` → `_parse_mark_slots` etc. → `{'referent': True}` | "them" appended (Stage 1) |
| Speech-log observability | `body._poll_transcripts` → `_log_transcript` row (`token`, `match_ratio`, `disposition`) | One additive field, `match_step` (Stage 4) |

**Constants grep (step 3a widened):** audio-adapter has `MATCH_FLOOR` 0.6, `VERB_FLOOR` 0.5,
`SEPARATION_MIN` 0.05, `_WORD_REPAIR_FLOOR` 0.5, `DIGIT_SOUND_KEY_FLOOR` 0.8,
`LIKELY_MAX_LITERAL_MISSES` 1, `LIKELY_MIN_LITERALS_HEARD` 2, `REPAIR_WORD_FLOOR` 0.75. No constant
governs a phrase-level sound score; two new matching constants (below), declared as ordinary
`Final` literals — no tuning loader exists in audio-adapter (root `CLAUDE.md`), same as BL-B166's.

### Measured before planning (scratch probe, every say-again/fallthrough in 124 speech logs)

107 distinct transcripts; on `main` with the shipped rules, 101 still resolve to nothing.

- **Rules, `likely_match` on every rule** (one fixed word may be missed): rescues "break right"
  0.67, "break down right" 0.67, "brake left" 0.60, "you will have controls" 1.0, "now i have
  controls" 1.0, "line level flight" 1.0, "align the four lords" → align for launch 0.62, "set mark
  correct position" → mark here 0.90. With no floor it also acts on "you" → fence out 0.33, "uh" →
  move up 0.25, "roll up" → move up 0.50 — **every wanted case ≥ 0.60, every noise case ≤ 0.50.**
  "brake lift" 0.52 / "break down lift" 0.58 fall under (lift≠left by spelling).
- **Phrase table by whole-utterance sound** ranks the scan-clock family first for "and develop a
  clock" (eleven 0.67, twelve 0.62) but **unanchored it is unsafe**: "fly heading seven zero" →
  scan bearing 270 (0.65), "you can" → full scan (0.67), "set mark bearing 000 2 km" → scan
  bearing. Hence Stage 3's anchoring rule: at least one non-number word must match (exactly or by
  sound), and only the unmatched stretch is scored by sound.
- **"mark them" today → `mark_here` 0.75** (ownship position), not a say-again.

### Affected Modules / Files

- `audio-adapter/src/vocabulary.py` — `REFERENT_WORDS` gains "them"; `sound_key()` public (renamed
  from `_digit_sound_key`, callers updated).
- `audio-adapter/src/rule_patterns.py` — `likely_match` covers every rule; short-rule floor.
- `audio-adapter/src/command_matcher.py` — `_sound_phrase_match` (Stage 3); `MatchResult.match_step`.
- `audio-adapter/src/transcript_queue.py`, `server.py` — carry `match_step` (additive).
- `body-layer/src/body.py`, `belief/crew_console.py` — validate and log `match_step`.
- Tests in both subprojects; `audio-adapter/CLAUDE.md` matching notes if it lists the steps.

No new dependency. No rule-file (`config/rules/*.lua`) change. No body-layer behaviour change
beyond the log field: bands, confirm and never-guess handling are untouched.

### Design Overview (diagrams)

Where step 3 sits in BL-B173's order, as this plan leaves it (adapter stays stateless):

```mermaid
flowchart TD
  T[transcript] --> W{wake word?}
  W -->|yes| B[brain, unchanged]
  W -->|no| S1[step 1: digits / IRSA by sound in typed slots — BL-B166]
  S1 --> S2[step 2: exact rule pattern / legacy phrase ≥ MATCH_FLOOR]
  S2 -->|match| ACT[token → body-layer bands → act / confirm]
  S2 -->|none| R3[step 3a: likely rule — one fixed word missed, values strict\nholdable: as BL-B166 · short: ratio ≥ MATCH_FLOOR]
  R3 -->|match| ACT
  R3 -->|none| P3[step 3b NEW: phrase by sound — anchored word + sound-scored rest\n≥ SOUND_PHRASE_FLOOR, different-verb rival ≥ SEPARATION_MIN behind]
  P3 -->|match| ACT
  P3 -->|near-tie, different verbs| CONF[ambiguous → confirm]
  P3 -->|none| SA[say again / fallthrough as today — step 4 is BL-B174]
```

### Implementation Plan

**Stage 1 — "mark them" (audio-adapter vocabulary).**
1. `REFERENT_WORDS = ("it", "that", "them")`. Every reader of it (`parse_referent`, the select
   glue words, recognised-words for the whisper prompt) picks it up; grep body-layer for a
   hand-synced copy of the referent words and update it if one exists.
2. Check the whisper prompt still fits (`whisper_prompt.fit_prompt` warns on overflow): "them" is
   one word, but BL-B130 left the prompt near its cap — record the measured token count in
   `implementation.md`.
3. Tests: "mark them" → `mark_target` `{'referent': True}`; "watch them", "where is them" behave
   as their "it" forms; the existing referent tests unchanged.

**Stage 2 — likely match for every rule (audio-adapter `rule_patterns`).**
1. `likely_match` drops the `is_holdable` gate. Holdable rules: unchanged (≥ 2 fixed words heard).
   Other rules: ≥ 1 fixed word heard **and** ratio ≥ `LIKELY_SHORT_FLOOR` (= `MATCH_FLOOR` 0.6, the
   phrase table's own floor, so a short rule clears the same bar a short phrase does — measured
   split above).
2. Values stay strict (BL-B166's aligner rule: a word that could be a value is never discarded).
3. Tests: the rescued list above as cases; the noise list ("you", "uh", "hit", "roll up", "market
   tool", "lift", "option one") stays `token=None`; the whole matcher and flight-rule suites
   unchanged; a synthetic two-literal rule so nothing is keyed on a shipped rule id.

**Stage 3 — phrase by sound (audio-adapter `command_matcher`).**
1. `_sound_phrase_match(words) -> MatchResult | None`, called from `_match_legacy` where the
   phrase-table loop returns "nothing ≥ `MATCH_FLOOR`" (anchored *or* not — every keyed clip is
   meant for the crew, BL-B173; a non-anchored clip that sounds like no command still falls through
   to the brain exactly as today).
2. Score per phrase, word-aligned (`difflib` over word lists, as `_phrase_match_ratio`):
   - a word **anchors** when equal to the phrase word or `sound_key` ratio ≥
     `DIGIT_SOUND_KEY_FLOOR` (0.8; e.g. "clock"/"o'clock");
   - every other aligned stretch scores `ratio(sound_key(heard stretch), sound_key(phrase stretch))`
     × phrase-stretch length when ≥ `_WORD_REPAIR_FLOOR`, else 0;
   - total ÷ max(word counts); **0 unless at least one anchor is a non-number word** (kills
     "fly heading seven zero" → scan bearing, "ring zero three zero" → scan bearing).
3. Candidates: the legacy phrase table **minus the bearing phrases** of `scan_bearing_deg` /
   `report_bearing_deg` (their numbers are values; step 1 owns them).
4. Accept when best ≥ `SOUND_PHRASE_FLOOR` (first cut 0.6, set in this stage against the corpus)
   and the best phrase of a **different first word** is ≥ `SEPARATION_MIN` behind; a same-verb
   rival (scan eleven / scan twelve o'clock) never blocks — the best one acts (U1). A different-verb
   near-tie → `ambiguous=True` → today's confirm (U2).
5. **Corpus gate, in the tests:** the 107 logged misses as a fixture file with an expected outcome
   each — must-act: "and develop a clock" → a `scan_clock_*` token; must-not-act: "you", "uh",
   "hit", "kind of life", "lock it", "remember it", "you can", "fly heading seven zero", "set mark
   bearing zero zero zero two kilometers"; plus the existing adversarial sentences ("the tanks are
   on the ridge", "look at that") and **every `act` transcript in the logs unchanged** (the pass
   runs only after a miss, so this is a regression pin). If no floor satisfies the must-lists,
   stop and report rather than loosen them.

**Stage 4 — which step matched, on the wire and in the log.**
1. `MatchResult.match_step: str | None` — `"exact" | "likely" | "sound"` (step 2 / 3a / 3b);
   `TranscriptEvent.to_dict` + `server.py` carry it; absent = old adapter.
2. `body._poll_transcripts` validates it (closed set, else dropped) and `_log_transcript` writes
   it, so the next sortie's speech log shows which step acted and the floors can be set from data.
3. Tests: field round-trip; body-layer log row carries it; malformed value dropped, transcript kept.

**Stage 5 — flight card** (`#needs-flight`, branch `main` after merge): "break right" without
"turn", "you will have controls", "level flight" with a stray word, "mark them" after a report,
a deliberately mumbled "scan twelve o'clock", and a cough/"uh" (must be "say again").

### Co-moving Fields

None: the adapter is stateless and body-layer state machines are untouched (step 6a not triggered).

### Risks & Unknowns

- **One positive data point for Stage 3** ("and develop a clock" at ~0.6–0.67 against a 0.6 floor).
  The corpus gate is what keeps the floor honest; the `match_step` log is what retunes it.
- **Wrong picks are accepted by direction** (BL-B173: *"willing to accept incorrect interpretations
  … to be refined later"*) — e.g. "correct right" → `report` right (0.75), "open so armed" →
  `weapons_armed`. Each is announced by its readback (E5).
- **Cost on the miss path**: one sound-key pass over the phrase table per unmatched transcript
  (keys precomputed at import) — measured in a test on the longest logged transcript, not reasoned.
- **"hold altitude one" → altitude 1 m** via an extra word: same value an exact "altitude one" gives
  today; `flight.set_altitude`'s own floor governs (Sane values). Not widened by this plan.
- **lift/left**: word-set alternatives are matched by spelling, so "brake lift" stays a say-again.
  Out of scope; a sound pass for word-sets is a small follow-up if the log shows it recurring.

**Second-order effect:** `[[BL-B174]]` (step 4) needs "data from (3) to filter templates" — Stage 3's
ranked candidate scores and Stage 2's alignments are that data; keeping `_sound_phrase_match`'s
ranking a separate pure function (not inlined) lets BL-B174 take its top-N directly.

### Amendment 1 (2026-12-17) — numbers from digit logic first; "which one?" instead of confirm

**User, verbatim:** *""fly heading seven zero" - is actually very close to correct form "fly heading
0 7 0". Though it could also be 170 or 270. -> "say again heading"* / *U1 - yes. (Though, how does
"develop a clock" sound like eleven o'clock? The way I've learned to pronounce it it's much closer to
twelve o'clock. )* / *U2 - not confirm, but clarification request, which one? In "have controls"
case just "say again".* / *U3 - all digits and digit matching from digit specific BL-B166 logic.
Note that it must run before this matcher stage so the digits are already in."*

**Why eleven came out (measured):** the BL-B166 sound key is a *respelling* — it compares letters,
vowels included, so "develop" scores seven 0.50 / eleven 0.46 / twelve 0.33 on shared e-v-e-l
letters. Compared as a **consonant skeleton with voiced/unvoiced merged** (d=t, v=f, b=p, g=k, z=s;
vowels, h, w dropped), "develop" → `tflp` scores **twelve 0.57**, two 0.40, eight 0.40 — your ear.
Same skeleton: delve/twelf → twelve 1.0, elven → eleven 1.0, tree → three, won → one. And "a clock"
is the "o'clock": "develop · a · clock" ≈ "twelve · o' · clock", so the sound pass must not lose the
"a" to filler stripping.

**Changes:**

1. **Stage 3 never derives a number from whole-phrase sound (U3).** Number positions are read by
   BL-B166's step-1 logic, which runs first (it already does: `_match_rules`/`parse_clock` resolve
   digits by sound before any phrase scoring). The sound pass scores only the **non-number** words;
   phrases are grouped by template, the number position a slot (`scan <hour> o'clock`).
   Bearing/heading phrases are therefore out of the sound pass entirely (U3 as recommended).
2. **Multi-digit value incomplete → "say again <label>"**: "fly heading seven zero" is already a
   `turn_heading` partial (label "heading", BL-B166 Q5 → `repair_ask_short`). Stage 3 never runs
   when a partial exists, so it cannot turn it into a scan; pinned as a test.
3. **Clock hour only — U1's guess, as step 3 after step 1:** when the command is clear (verb and
   "o'clock"/"clock" anchored) and step 1 read no hour, the hour is the closest by **consonant
   skeleton** among the command's own hours, if ≥ `HOUR_GUESS_MARGIN` (first cut 0.1) ahead of the
   next; otherwise the short partial "say again clock". A single closed 1–12 value, read back
   ("Scanning twelve o'clock") — unlike a heading, it cannot be "missing a digit". The skeleton is
   a new function beside `sound_key`; the BL-B166 digit key is not changed (its floors were measured
   on it).
4. **U2 → "which one?" clarification, not a confirm**, for a step-3 near-tie between different
   commands: *"Scan or report?"* naming each candidate's distinguishing word. Body-layer holds
   `PendingClarification(candidates: [(token, slots, word)], expires_sim)`, shaped like BL-B168's
   `PendingTargetChoice` and BL-B166's `PendingRepair` (window = heard + `REPAIR_HOLD_S`, reused). A
   reply containing exactly one candidate's word (fuzzy ≥ `REPAIR_WORD_FLOOR`) acts that candidate;
   anything else drops the hold and takes the normal path; expiry is silent. **When the
   distinguishing words are pronouns** (I / you — "have controls"), no question: plain "say again"
   (the user's case; "I" in a reply is ambiguous about whose seat). Ties on the existing exact path
   (e.g. "ten twelve o'clock") keep today's confirm — out of this item's scope.
   Wire: `MatchResult.alternatives: [{token, slots, word}]` (≤ 3) on an ambiguous step-3 result.
5. Stage order now: 1 "them" → 2 likely rules → 3 phrase sound (template words only) + hour guess
   → 4 clarification (body-layer) → 5 `match_step` log → 6 flight card.

**Co-moving Fields (new, Stage 4):** `_pending_clarification` beside `_pending_confirmation`,
`_pending_repair`, `_pending_target_choice`. Build by grep of their construction sites at
implementation.

| Field | Written by | Transition | Must hold true after |
|---|---|---|---|
| `_pending_clarification` | internal | step-3 different-command tie (non-pronoun) | set; ask spoken; `expires_sim` from `busy_until_sim` after the ask |
| `_pending_clarification` | external (pilot) | reply names one candidate | `None` before the handler runs; that candidate dispatched through `classify_response` |
| `_pending_clarification` | external | any other command / addressed / "disregard" | `None`; transcript takes today's path |
| `_pending_clarification` | internal | expiry (lazy, next transcript) | `None`; no speech |
| `_pending_repair`, `_pending_target_choice`, `_pending_confirmation` | internal | clarification opened | each `None` — one open question at a time, newest wins |
| `_pending_clarification` | external | pilot "say again" | ask repeated, window restarted (BL-B157 pattern) |

### Decisions Requiring User Input

**Answered 2026-12-17 (user, verbatim):** see Amendment 1 — U1 yes; U2 clarification ("which
one?"), "have controls" → say again; U3 all digits from BL-B166 digit logic, run before this stage.

- **U1: Clear command, number only from the sound of the whole phrase ("and develop a clock" →
  closest-sounding hour, eleven): act on it and read it back** — recommend: yes; why: scan is cheap,
  "Scanning eleven o'clock" tells you, "scan twelve" fixes it — the trade you asked for.
- **U2: Two *different* commands equally likely ("have controls" → I / you; "2nd 12 o'clock" →
  scan / report): keep today's single confirm question** — recommend: keep; why: one question is
  not a loop, and a coin-flip on controls swaps who flies.
- **U3: Bearing phrases excluded from the sound pass** (their digits are values; step 1 reads them)
  — recommend: exclude; why: without it "fly heading seven zero" became "scan bearing 270".
