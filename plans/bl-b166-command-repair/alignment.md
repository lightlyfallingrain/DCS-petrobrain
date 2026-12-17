# BL-B166 — Voice command repair: alignment

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

## Goal check — 2026-12-17

**Verdict:** CONCERNS

Inputs: `docs/acceptance/2026-12-17-sortie-feedback.md` (both explore rounds, verbatim),
`body-layer/ROADMAP/BL-B166.md` (settled points and the later answers), `BL-B157`/`BL-B158`
(pilot's "say again"), `AA-4.1` (why no forced grammar), `belief/voice_commands.py` (bands),
`config/rules/marks.lua` (the long forms that exist today).

### Why

The pilot loses distance and attention to "say again" loops. Each retry is matched as a brand-new
utterance, so it is as likely to be misheard as the first, and nothing heard the first time helps.
*"That a few times and I've flown too far. Also it's very annoying."*

Asked once more: why does the loop cost so much? Because the pilot has to re-say the whole command
while flying, and nothing he has already got across counts. So the purpose is that **every attempt
adds to what Petrovich already has**, the way a crewmate keeps the first half of a sentence and asks
only for what he missed (*"the important part is the one he missed the first time"*). Fewer words
on the intercom per command and fewer total exchanges. Matching more loosely is not the purpose,
and guessing is not either.

### Player expectations

- **E1**: When a long command (today the two `set mark` forms: `from mark/waypoint N bearing …
  distance …` and `snail <L><L> <digits>`) is heard with its shape clear but one part missing or
  garbled, Petrovich does not say a bare "Say again?". He reads back what he kept and names the
  missing part: *"say again bearing"*, *"mark snail C U 5 and say again rest"* (user's examples).
- **E2**: The pilot may answer with just the missing part, or with the command again from any point
  with the front dropped (*"snail C U 5 3 1" / "C U 5 3 1" / "5 3 1"*). Either completes the
  command, and Petrovich then acts and reads back as he would for a clean command ("mark 4").
- **E3**: A value group in the reply **replaces** that group whole. In *"mark snail C U 5, say again
  rest" → "5 3 1"* the result is `C U 5 3 1`, not `C U 5 5 3 1` (user: *"here all the numbers need
  to be repeated"*).
- **E4**: Nothing acts on a half-heard command. A mark is set only when every slot holds a value of
  its typed kind (number or IRSA letter at the expected place). (User's "values stay typed".)
- **E5**: The held command stays open for 10 s (tunable), counted from when the pilot has **heard**
  the ask. If the end of playback is not known exactly, estimate it and add a buffer on top of the
  10 s (user answer, BL-B166).
- **E6**: It ends early when the pilot says something else, and also when he says "disregard" /
  "cancel" / "never mind". (derived: the second half is mine)
- **E7**: Never-guess commands stay exact and are not held: I/you have controls, engage,
  disengage, launch, weapons arm/safe, break turns, and target selection (*"keep in never-guess for
  now"*). Their failure still gets a plain "Say again?" or "unable".
- **E8 (derived)**: A reply that is itself partly garbled does not throw away what is held. If the
  reply still leaves a part missing, Petrovich keeps what he has and asks again for what is still
  missing, inside the same window. This is the case the loop is made of. It is my derivation from
  the why, so the user should confirm it (Q1).
- **E9 (derived)**: If the pilot says "say again" while a repair ask is open (BL-B157), Petrovich
  repeats the ask, and the hold stays open, with its 10 s counted again from the repeated ask.
- **E10 (derived)**: When the kept part is wrong, the readback shows it, and the pilot can correct
  it by replying from an earlier point (*"snail bravo victor 2 9"* after a readback of *"bravo
  bravo"*). The reply overwrites from that point onwards.
- **E11 (derived)**: Commands that are already fine stay as fast as today. A clean match acts at
  once, and the confirm band ("…, confirm?") works as before. Repair adds no extra confirm on top
  of a successful merge unless the reply's own confidence puts it in the confirm band.

### Open assumptions

- **How the reply merges with what is held.** Serves the why: the reply is placed by its own
  anchor (a fixed word like "bearing" or "snail", or the asked slot for a bare value) and replaces
  from there, whole value groups at a time. Would not: appending the reply after the kept prefix,
  which gives `C U 5 5 3 1` for the user's own example.
- **What "something else" means.** Serves the why: a different recognised command, a full new
  command, or a wake-word address ("Petrovich, …"). Would not: any utterance that does not fit
  the open slot, which would include the pilot's own garbled reply and whisper's noise
  hallucinations (*"Subs by www.zeoranger.co.uk"* was logged at confidence 0.84). That reading
  ends the hold in exactly the loop it exists for.
- **What counts as "half-matched".** Serves the why: the fixed words name **one** long template
  unambiguously, and at least one of its slots is missing or not of its typed kind. Would not: a
  fuzzy pick between two templates (for example `set mark from` vs `set mark snail` when both
  "from" and "snail" are lost), which is the brain-layer template pick the user put in a later
  stage. With no unique template, a plain "Say again?" stays.
- **Which confidence governs the merged command.** Serves the why: the existing bands, applied to
  the reply that completed it. Would not: asking for confirmation on every repaired command by
  default, which adds back the round trip the repair removes.
- **Where the 10 s starts.** Already settled: when the pilot has heard the ask, which may sit
  behind queued speech. Would not: starting it when the match failed or when the ask was queued.
  A reply that arrives while the ask is still playing (the pilot already knows what he missed)
  should still count.
- **Expiry.** Serves the why: not settled. Either a silent drop, or a short spoken "disregarded".
  A bare "5 3 1" after a silent expiry matches nothing and gets "Say again?", which the pilot may
  not connect to the expiry (Q3).
- **Which commands are "long".** Today, only the two set-mark forms in `marks.lua` have more than
  one value group. `scan mark N radius …` and `fly to mark N` have one value each, so a repair is
  no shorter than the command. The value of this first build lies almost entirely in marks, and
  the logged failures are marks. Holding short commands as well would be a reach the user did not
  ask for.

### Findings

1. **Appending the reply contradicts the user's own example (E3).** Lens: unit of action.
   - Assumption: the reply is "the rest", so it goes after what was kept.
   - In the sim: a snail mark `C U 5 5 3 1` is a different keypad cell from `C U 5 3 1`. The mark
     lands in the wrong place, and the pilot finds out when he flies to it or scans it.
   - The pilot would see: a mark set with confidence, in the wrong place. That is worse than
     "Say again?".
   - Grounded in: the user's verbatim round-2 example, *"5 3 1" — "here all the numbers need to be
     repeated, but preceding part can be dropped."*
   - Suggests: the merge replaces the value group whole, placed by its anchor. Architect decides
     how.

2. **"Until I say something else", read literally, kills the hold in the loop case (E8).**
   Lens: purpose / the non-obvious case.
   - Assumption: any utterance that does not complete the command counts as "something else".
   - In the sim: whisper misses part of the reply as well (*"I say again, whisper again misses
     part of it"*). Whisper also turns noise into confident text (*"Subs by www.zeoranger.co.uk"*,
     0.84).
   - The pilot would see: "mark snail C U 5, say again rest" → "5 3 1" misheard → plain "Say
     again?", with the held part gone. That is the loop again, one exchange later.
   - Grounded in: the user's description of the loop, and the noise line in the 2026-12-15..17
     logs.
   - Suggests: "something else" means a different recognised command or a wake-word address. An
     unrecognised utterance inside the window keeps the hold and re-asks. Confirm with the user
     (Q1).

3. **The confidence bands are not where the loop comes from (E11).** Lens: purpose.
   - All six logged "Say again?" lines had confidence 0.77–0.91, well above `ACT_FLOOR` (0.45).
     Every one of them was a **no-match**, not a low-confidence match.
   - A planner who tunes floors or widens the confirm band would change nothing the pilot
     complained about. AA-4.1's reason for no forced grammar (a grammar turns failures into
     confident wrong commands) stays in force. Repair asks; it does not loosen.
   - Grounded in: the table in the feedback file and `voice_commands.py`.

4. **A form the pilot used but that does not exist turns into a repair ask.** Lens: the
   non-obvious case.
   - *"set mark bearing zero zero zero two kilometers"* was meant from ownship (`[[BL-B167]]`, not
     built). With repair, it half-matches `set mark from …` with no origin, so Petrovich asks for
     the origin. If the pilot answers "own position" or "from me", that fails, and the pilot is in
     a loop of a new kind.
   - This is acceptable as a crew answer (it tells the pilot what forms exist), but the ask
     should name what is valid ("mark from which mark or waypoint?"), not just "say again
     origin". Only a problem until BL-B167 lands. A note for the planner, not a concern.

5. **Target selection: the user's repair example and the never-guess list point different ways.**
   Lens: whose job.
   - Round 2 gives *"set target, triple A, 1 o'clock, 3 km" > "say again target type" > "triple
     A"* as a repair. The later answer is *"keep in never-guess for now"*.
   - Asking for a missing part is not guessing, so the two can both hold. But the target forms
     with type, clock and range are `[[BL-B168]]` and not built yet, so in practice this matters
     only when BL-B168 lands. Filled the obvious way for now (target selection is not held), no
     expectation breaks. Asked so BL-B168 inherits the answer (Q4).

Vignette walked: the pilot is in a turn and says *"set mark snail bravo victor two dash nine"*.
Whisper gives *"six mark snail bravo victor to desk nine"*. Today's fixes read that as `set mark
snail B V 2-9`, which acts. Suppose instead the digits come back as noise. Petrovich: *"Mark snail
bravo victor, say again rest."* A contact callout is queued ahead of it, so the ask finishes 3 s
later, and the window starts then (E5). The pilot says "two nine", heard as "to nine". Under the
2026-12-17 fix, "to" = 2 at a digit position, so the slot completes, the mark is set and read back
("mark 4"). Total extra words: two digits, against the whole sentence three times in the logged
loop. Had "to nine" been heard as "tonight", E8 keeps B V held and asks again. Under the literal
"something else", it drops everything.

### Questions for the user

1. If your reply to "say again rest" is itself misheard, should Petrovich keep what he has and ask
   again, with only a *different command* (or "Petrovich, …") ending the hold? (Recommend yes,
   since that is the loop you described.)
2. If you give a short command, for example "speed 200", while a mark repair is open, does that
   end the held mark, or does the mark stay open so you can come back with the digits?
3. When the 10 s runs out unanswered, should Petrovich drop it silently, or say something short
   (for example "mark disregarded")?
4. Target selection is never-guess for now. Once `[[BL-B168]]`'s forms exist, may Petrovich still
   *ask* for a missing part of one ("say again target type"), as in your round-2 example? Asking
   is not guessing.
5. For a heading or other short command with a garbled value, do you want "say again heading"
   (naming the part, with you repeating the full short command), or is a plain "Say again?" fine
   there?

### User's answers, 2026-12-17 (verbatim)

> *"1 - yes*
> *2 - no*
> *3 - silent drop*
> *4 - probably*
> *5 - as recommended"*

Read as (main loop): Q1 keep and ask again; only a different command or "Petrovich, …" ends the
hold. Q2 a short command **ends** the held mark (it does not stay open). Q3 silent drop at timeout.
Q4 probably yes, settled when `[[BL-B168]]` is planned. Q5 "say again heading", the part named.

On the Findings note that every logged loop was a confident non-match, not a band problem:

> *"yes, but that is the same problem. Whisper confidently recognizes incorrectly.*
> *` {"t_wall": 1797459882.878138, "transcript": "six mark snail bravo victor to desk nine",
> "confidence": 0.7798543636363636, "token": null, "match_ratio": 0.0, "verb_anchored": true,
> "ambiguous": false, "now_sim": 405.08, "disposition": "say_again", "acted_token": null,
> "correlation_id": "2e91ebc82a44"}`*
> *This is the form "set mark snail bravo victor two dash nine", some words have been miss-STT'd.
> Say again is probably not going to help much with words that often get miss-STT'd."*

**Consequence (main loop):** the repair exchange alone does not cover the case the user cares
most about — a word whisper *systematically* mis-hears comes back mis-heard in the reply too. So
BL-B166 needs a first stage that matches a long command to its most likely template when the
*structure* fits even though several literal words do not ("six/set", "desk/task/dash"), with the
typed value positions still strict (E4). Repair is the second stage, for a value that is genuinely
missing; the brain-layer pick stays later. This is the user's original ask (*"match to likely
sentence"*) and does not overturn anything settled.

## Plan check — 2026-12-17

Performed inline by the main loop under `/non-agentic-workflow`, on the plan it had just written —
**self-review**, so weaker than an independent read. Checked against the plan as written on disk.

**Verdict:** CONCERNS → resolved in the plan by amendment (findings 1–2); U4 open for the user.

| expectation | stage | status |
|---|---|---|
| E1 | 2, 3 | met — `partial.lead`/`label` → `render_repair_ask` ("Mark snail charlie uniform, say again rest.") |
| E2 | 2, 3 | met — continuations from any start covering the asked element; all three user forms tested |
| E3 | 3 | met — span values overwrite the held group whole; `C U 5 3 1`, never `C U 5 5 3 1` |
| E4 | 3 | met — acts only when `missing` is empty after merge; values strict in both stages |
| E5 | 3 | met — `busy_until_sim` after the ask + `REPAIR_HEARD_BUFFER_S` + `REPAIR_HOLD_S` |
| E6 | 3 | met after amendment — resolved token / `cancel_nevermind` drop it; bare "cancel" drops only the hold (finding 1, U4) |
| E7 | 3 | met — `NEVER_GUESS_TOKENS` keep "Say again?"; none is holdable today |
| E8 | 3 | met — unrecognised reply re-asks; partial merge asks for what is left; capped (U2) |
| E9 | 3 | met — `_handle_say_again` repeats the ask, window restarts |
| E10 | 2, 3 | met — earlier-start continuation overwrites its span; the readback shows the held values |
| E11 | 1, 3 | met — exact path untouched; merged command goes through today's bands; U1 for likely matches |
| Scope correction (systematic mis-hears) | 1, 3 | met for fixed words (Stage 1); for value words, partly — see finding 2 |

Open assumptions from the goal check: merge (anchor-placed, group whole) — settled as the plan's
"Merge"; "something else" — settled as Q1/Q2; half-matched — "Partial", zero literal misses,
unique; confidence — the completing reply's, existing bands; window start — settled; expiry —
silent (Q3); which commands are long — "Holdable", ≥ 3 values (U3).

### Findings

1. **Bare "cancel" would end the hold *and* cancel the standing task.** — lens: unit of action
   - Assumption: a resolved token ends the hold and is then handled normally (E6, Q1).
   - In the sim: "cancel" alone resolves to `cancel_task` (`vocabulary.py`), which stops a running
     scan or watch.
   - The pilot would see: he says "cancel" to drop a half-heard mark; Petrovich drops it and also
     stops the scan he was flying for. E6 names "cancel" as a way to end the hold.
   - Suggests: inside a hold, bare "cancel" drops the hold only. **Amended** (Stage 3.3), asked as U4.
2. **A value word whisper mis-hears every time comes back mis-heard in the reply too.** — lens: purpose
   - The user's correction: *"Say again is probably not going to help much with words that often
     get miss-STT'd."* Stage 1 handles fixed words; a value word ("three" → "tree") cannot be
     guessed (E4), so the repair asks again and may get "tree" again.
   - Suggests: log what the missing element was heard as, so the next homophone fix (as "to" and
     "niner" were) comes from sortie data. **Amended** (Stage 3.6, `partial.garbled`). A deeper fix
     is a homophone pass per value type, not this item.

### Questions for the user

- U4 (in the plan): bare "cancel" during a hold drops only the held command?

## Plan check, Amendment 1 — 2026-12-17

Self-review (main loop). **Verdict:** ALIGNED. Fuzzy digits keep E4: the set is closed (0–9),
resolved per word, and a word that is not clearly one digit stays missing and is asked for, never
guessed (floor + margin; `won`/`fine` ties measured). It serves the scope correction directly: a
value word whisper mis-hears systematically ("tree") now resolves without a round trip. One
widening to watch: it applies to flight-command digits too (heading, altitude), where a wrong digit
acts at once; the floor 0.8 + margin is a first cut, and every fuzzy digit lowers `match_ratio`
so it is visible in the speech log after the first sortie.

## Plan check, Amendment 2 — 2026-12-17

Self-review (main loop). **Verdict:** ALIGNED. Same shape as Amendment 1 REVISED for the other
value type the long commands carry: a closed set (26 letters), read by sound only where a letter
is expected, a letter never taken from a digit or the next fixed word. Serves E4 better than
before: the old 0.5 spelling floor could set a wrong letter ("five"→M, "bearing"→T).
