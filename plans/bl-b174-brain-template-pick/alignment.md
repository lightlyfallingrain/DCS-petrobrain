# BL-B174 — behaviour alignment

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

## Goal check — 2026-12-17

Performed by the main loop under `/non-agentic-workflow` (role file `goal-aligner.md`, declared
model opus, session model Opus 5.5 — same class).

**Verdict:** CONCERNS

### Why

The pilot is losing distance and attention to "say again" loops: STT mangles a command, nothing
happens, he repeats, it mangles again (BL-B166, BL-B171, BL-B173 — user's words). Steps 2–3 catch
transcripts that are one fixed word off or sound like a phrase; what is left has lost too much for
string or sound scoring. **Why step 4:** a crewmate who half-heard you does what you most likely
meant and says what he is doing, so you correct him in one short call — the user prefers *"take
action that I can correct"* over *"frustrating say-again loops where nothing happens"* (BL-B171).
The small model is the tool for "most likely" when the words no longer line up.

### Player expectations

- **E1** — A garbled command that steps 2–3 cannot place makes Petrovich **do** the most likely
  command and read it back in his normal act words — no "confirm?", no "say again"
  (BL-B173: *"act"*).
- **E2** — The readback names what he is doing, so a wrong pick is visible and correctable with one
  call (BL-B171: *"action that I can correct"*).
- **E3** — **Values are what the pilot said, never what the model supplied.** A heading, altitude,
  speed, bearing, range or IRSA letter in the executed command was read from the transcript by
  step 1 (BL-B166/BL-B171 U3: *"all digits and digit matching from digit specific BL-B166
  logic"*). A command whose value was not heard gets BL-B166's "say again heading", not a model
  number.
- **E4** — Unintelligible text (a whisper hallucination such as the logged *"Subs by
  www.zeoranger.co.uk"*, a lone "uh") ends in "say again", as today (BL-B173: *"none fits"*).
- **E5** — "Petrovich, …" is untouched: free brain conversation (BL-B173 *"yes"*).
- **E6** — The pick arrives fast enough to still be the answer to what he said (derived). Measured
  warm: BR-1 classify ~130 ms over a 44-token list, discriminate ~320 ms; cold model load ~2 s
  (`body-layer/research/2026-09-25-small-model-measurements.md`, implementer memory
  `project_br1_stage2_duplicate_branch_findings`). A sentence answer over ~20 templates is
  expected sub-second warm — **inferred, not measured**.
- **E7** — If the pilot speaks again before the pick arrives, the new utterance wins; a stale pick
  never executes after a newer command (derived; same rule as BR-1's "raced by a newer
  escalation").
- **E8** — Brain not running or slow → "say again", exactly as today; nothing worse than now
  (derived).

### Open assumptions

- **Where garbles enter step 4** — serves the why: *every* non-wake-word clip that steps 2–3 could
  not place, whether it came out `say_again` (a verb anchored) **or `fallthrough`** (no verb
  anchored); would not: hooking only the `say_again` disposition. See Finding 1.
- **What the model may return** — serves the why: a template's fixed words with the values step 1
  already read; would not: a free sentence whose digits are re-matched as if spoken. See Finding 2.
- **Template filter** — serves the why: length plus `rank_sound_candidates` (BL-B171's "data from
  (3)") so the model chooses among a few; would not: the full table every time (slower, more
  wrong picks on fragments).
- **Ties ("which one?")** — serves the why: keep BL-B171 U2's clarification; step 4 runs only when
  nothing resolved and no partial or tie was found. Would not: sending a tie to the model, which
  silently reverses a decision the user made the same day.
- **A held repair (BL-B166)** — serves the why: a reply during a hold stays with the hold (it fills
  a value; the model cannot supply values). Would not: step 4 re-interpreting a held reply as a
  fresh command.

### Findings

1. **The garbles that lost their verb already go to the brain, but to the old BR-1 classify path
   that asks "confirm?" over 7 tokens** — lens: Purpose / Crew sense
   - Assumption: step 4 hangs off the body's `say_again` disposition (the BL-B174 entry's "body-layer
     on a say-again disposition" option).
   - In the code: `voice_commands.classify_response` sends `verb_anchored=False` to `fallthrough` →
     `_handle_utterance` → brain unaddressed mode → `CLASSIFY_PROMPT` (`brain-layer/src/prompts.py`,
     7 slot-free tokens) → `CONFIRM <token>` → `_handle_brain_confirm` asks *"…, confirm?"*.
   - Logged December fallthroughs: *"2nd 12 o'clock."*, *"no have controls"*, *"kind of life"*,
     *"option one"*, *"this is it"* — the first two are garbled commands.
   - The pilot would hear: a verb-lost garble get "confirm?" (or "unable, no such command") while a
     verb-kept garble gets an act — two behaviours for the same problem, and the "confirm?" one is
     the extra round-trip the user rejected (E1).
   - Suggests: step 4 covers both dispositions for non-addressed clips, and the BR-1 classify path
     is either replaced by it or narrowed so it cannot answer the same clip first. Architect
     decides how.
2. **A model-written sentence can carry a number the pilot never said** — lens: World truth (what
   was said) / Unit of action
   - Assumption: "the model returns the matched sentence, which goes back through the exact
     matcher" (the entry's shape), filled the obvious way: the sentence is free text.
   - Logged say-agains with mangled values: *"turn right tail zero"*, *"altitude k zero"*,
     *"display two five zero"*, *"IE hitting zero nine five"*. A model fluent in headings will
     write "turn right two zero" or "altitude one zero zero" — and the exact matcher, by design,
     accepts any well-formed number.
   - The pilot would see: the aircraft turn to a heading or climb to a height he did not say —
     contradicts E3 and BL-B171 U3 (numbers never by sound; a model guess is weaker than sound).
   - Suggests: values come from step 1 only; the sentence returned is checked so every value in it
     was read from the transcript, or the model picks a template id and code fills the values. A
     value-bearing template with an unheard value → BL-B166's "say again <part>".
3. **"you" alone is the commonest single-word say-again (4 in December logs), and the obvious model
   pick for it is "you have controls"** — lens: Non-obvious case / Whose job
   - BL-B171 U2: an I/you "have controls" tie is a plain "say again". A model pick turning a lone
     "you" into Petrovich taking the aircraft is the case U2 meant to avoid, reached by another
     route. The user also lifted every never-guess exception (BL-B173). Which one governs this case
     is the user's call — **question, not fact**.

### Questions for the user

1. Garbles that lost their command word (*"2nd 12 o'clock"*, *"no have controls"*) today go to the
   brain's old path and get "…, confirm?". Should step 4 take those too and **act**, retiring that
   confirm path? (recommend: yes — same problem, same answer.)
2. Values: the model may choose the command but never write a number or letter — values only from
   what was heard, otherwise "say again heading". Agree? (recommend: yes, per your BL-B171 "digits
   only from the digit logic".)
3. A lone "you" (or "have controls" with I/you lost): may step 4 pick "you have controls", or stays
   "say again" as BL-B171 U2 decided? (recommend: say again — handing him the aircraft by guess is
   the one pick that is not cheap to correct mid-manoeuvre.)
4. Delay: a step-4 pick is expected to land well under 1 s after the clip when the model is warm,
   ~2 s if cold. Is up to ~1.5 s before he acts acceptable, and beyond that "say again"?
