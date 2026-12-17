# BL-B171 — Garbled short commands act on the likely match: alignment

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

## Goal check — 2026-12-17

Performed inline by the main loop under `/non-agentic-workflow` (role file declares opus; session
model is Opus 5.5, so no downgrade). Sources: `body-layer/ROADMAP/BL-B171.md`, `BL-B173.md`,
`docs/acceptance/2026-12-17-sortie-feedback.md` ("Evening sortie"), `plans/bl-b166-command-repair/`,
memory search (`fuzzy say again short command`), and a measurement over **every say-again and
fallthrough in all 124 speech logs** (107 distinct transcripts, run through `main`'s matcher with the
shipped rules; scratch probe, numbers below).

**Verdict:** CONCERNS

### Why

The pilot keys the ICS to make Petrovich *do* something now; a "say again" costs him the moment and
a second key-press that STT may garble the same way. *"I'll rather Petrovich take action that I can
correct than frustrating say-again loops where nothing happens."* Asked once more — why is a wrong
action better? — because the readback tells him what Petrovich did, so a wrong pick is fixed in one
short correction, while a "say again" fixes nothing and may repeat. So the goal is **a likely,
announced action**, not looser matching for its own sake.

### Player expectations

- **E1** — "and develop a clock" (meant "scan twelve o'clock") makes Petrovich scan at or next to
  twelve o'clock and say so ("Scanning …"), not "say again". *(User's worked case.)*
- **E2** — A short rule command whose fixed word was mis-heard but whose value was heard acts:
  "break right" / "brake left" (pattern "break turn <dir>"), "you will have controls", "line level
  flight", "align the four lords" (align for launch). *(Measured: all say-again on `main` today.)*
- **E3** — "mark them" marks the group Petrovich last talked about, exactly as "mark it". Today it
  **marks ownship's position** (`mark_here`, 0.75) — a wrong action, not a say-again.
- **E4** — A clip that resembles no command still ends in "say again" (or the brain fallthrough it
  gets today) — "uh", "you", "kind of life", "hit" must not move the aircraft. *(User, BL-B173: "none
  fits … ends in 'say again'".)*
- **E5** — Every guessed action is announced by its ordinary readback, so the pilot can hear what
  was picked and correct it. *(Derived from "take action that I can correct".)*
- **E6** — Commands heard as said behave exactly as today; long-command repair (BL-B166) unchanged.
- **E7** — No command is excluded from guessing, launch included (user, 2026-12-17).

### Open assumptions

- **Where step 3 applies** — serves the why: both the rule commands *and* the legacy phrase table
  (scan/report/clock/bearing family), since the worked case (E1) is a legacy phrase; would not:
  widening only `likely_match` to non-holdable rules, which leaves E1 a say-again.
- **How close is "likely"** — serves: a floor that admits E2's cases and rejects E4's; would not:
  BL-B166's floor-less likely match with one fixed word heard (measured below).
- **The value inside a garbled short phrase** — "develop" is not a digit by sound; the hour comes
  only from the whole phrase's sound. Serves: act on the nearest-sounding hour (E1, E5); would not:
  BL-B166's "values never guessed", which turns E1 into "say again clock".
- **Two different commands equally likely** — today a near-tie confirms ("I have / you have
  controls?" from "have controls"). Serves: keep the one confirm question for a real tie; would not:
  silently picking one of two (who-flies swapped).

### Findings

1. **The obvious filling misses the worked case** — lens: Purpose
   - Assumption: "BL-B166's matching widened past long commands" = `likely_match` on every rule.
   - In the sim: "and develop a clock" is a legacy phrase (`scan_clock_12`), and its word-sequence
     score against every clock phrase is 0.47 (only "clock" lines up) — under `MATCH_FLOOR` 0.6, and
     no rule is involved. A whole-phrase **sound key** (the crude key BL-B166 built for digits)
     ranks the scan-clock family first: eleven 0.67, twelve 0.62, ten/one 0.59.
   - The pilot would see: E1 still "say again" if only rules are widened.
   - Grounded in: the evening log + user's account; scratch measurement.
   - Suggests: step 3 needs a sound-level phrase score for the legacy table too; the family is
     clear, the hour is a near-tie (0.05 apart), hence Q1.
2. **Widening without a floor acts on noise** — lens: The non-obvious case
   - Measured: `likely_match` on all rules, one fixed word heard, no floor — "you" → `fence_out`
     0.33, "uh" → `hvrt_step_up` 0.25, "hit" → `hvrt_translate_right` 0.25, "roll up" →
     `hvrt_step_up` 0.50, "market tool" → `hvrt_hold` 0.50. Wanted cases sit at ≥ 0.60 ("break
     right" 0.67, "brake left" 0.60, "align the four lords" 0.62, controls/level flight 1.0); "brake
     lift" 0.52 and "break down lift" 0.58 fall just under.
   - The pilot would see: the hover moving on a cough — breaks E4.
   - Grounded in: BL-B173 user answer ("none fits" → say again); 107 logged misses.
   - Suggests: a floor near `MATCH_FLOOR`; "lift"→"left" is a word-set sound case for Architect.
3. **"mark them" is a live wrong action today** — lens: Unit of action. `mark_here` marks ownship,
   not the group. Fixing E3 removes a wrong action, independent of the fuzzy work.
4. **"hold altitude one" → `set_altitude` 1 m** (an extra word in front of "altitude") — lens:
   Sane values. Same value an exact "altitude one" already produces today, so not new exposure;
   `flight.set_altitude`'s own floor governs it. Noted for Architect, not a goal concern.

### Questions for the user

- **Q1** — When the command is clear but its number came only from the sound of the whole phrase
  ("and develop a clock" sounds most like *eleven*, then *twelve*), act on the closest hour and read
  it back? *Recommend: yes — scan is cheap, the readback names the hour, "scan twelve" corrects it.*
- **Q2** — When two **different** commands fit equally ("have controls" → I have / you have), keep
  today's one confirm question rather than pick? *Recommend: keep — one question, not a loop, and a
  wrong pick swaps who flies.*

## Plan check — 2026-12-17

Performed inline by the main loop (`/non-agentic-workflow`); self-check of a plan the same loop
wrote — the independent read a fresh agent gives is missing here.

**Verdict:** ALIGNED

| expectation | stage | status |
|---|---|---|
| E1 | 3 | met, conditional — the corpus gate must admit "and develop a clock"; if no floor does, Stage 3 stops and reports (plan says so) |
| E2 | 2 | met for break/controls/level flight/align; "brake lift" stays say-again (lift≠left by spelling), named as a risk |
| E3 | 1 | met — "them" in `REFERENT_WORDS`; today's wrong `mark_here` removed |
| E4 | 2, 3 | met — short-rule floor and anchored sound pass; noise list pinned as must-not-act |
| E5 | — | met by existing readbacks ("Scanning …", rule `say(...)`); no stage changes them |
| E6 | 2, 3 | met — both passes run only after step 2 found nothing; logged `act` transcripts pinned |
| E7 | — | met — no exclusion list added; `NEVER_GUESS_TOKENS` governs only BL-B166 holds |

Open assumptions settled: where step 3 applies (rules *and* phrase table, Stage 2+3); how close
(`MATCH_FLOOR` for short rules, `SOUND_PHRASE_FLOOR` + anchor for phrases); the value inside a
garbled phrase (U1); different-command ties (U2).

### Findings
1. **A guessed act can be a switch, not just a scan** — lens: Crew sense. "open so armed" →
   `weapons_armed` passes Stage 3. Accepted by the user's BL-B173 answer (no exceptions); the
   readback ("Weapons armed") is the pilot's cue. Not a concern; named so the flight card covers
   one switch-type guess.

### Questions for the user
- None beyond the plan's U1–U3.

## Plan check — 2026-12-17 (Amendment 1)

Inline self-check, as above.

**Verdict:** ALIGNED

| expectation | stage | status |
|---|---|---|
| E1 | 3 (hour guess) | met, and now on the hour the user hears — consonant skeleton gives "develop" → twelve (0.57 vs 0.40) |
| E2 | 2 | met, unchanged |
| E3 | 1 | met, unchanged |
| E4 | 2, 3 | met; "fly heading seven zero" now pinned as "say again heading", not a scan |
| E5 | 3, 4 | met; a tie now asks "Scan or report?" — one short answer, not a loop |
| E6 | 2, 3 | met; existing exact-path confirms unchanged |
| E7 | — | met |

### Findings
1. **One open question at a time** — lens: Crew sense. Four pending-question kinds now exist
   (confirm, repair, target choice, clarification). Amendment 1 makes a new one clear the others
   ("newest wins"); stated in the Co-moving table, to be tested, not assumed.

### Questions for the user
- None new. Assumed (main loop): ties on the old exact path keep today's confirm; only step-3 ties ask "which one?".
