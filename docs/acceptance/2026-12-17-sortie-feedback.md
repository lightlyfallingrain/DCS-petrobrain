# Sortie feedback, 2026-12-17 — voice commands: "say again" on misheard words

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

## User's words

From the speech log (the user's paste):

```
-> "set mark snail bravo victor two nine", confidence 0.82   | Say again?
-> "set mark snail bravo victor to task nine", confidence 0.77 | Say again?
-> "six mark snail bravo victor to desk nine", confidence 0.78 | Say again?
```

> *"matcher needs to fix:*
> *- "to" where number is expected -> "two" = 2*
> *- first word is never number -> "six" > "set""*

Also: *"make "dash" optional. So that "set mark bravo victor 2 9" is accepted."* And on "snail":
*"yes, it needs "snail" otherwise it's other coordinate system."*

**Fixed the same day** (merged `aa9e360b`): dash optional, "to" = 2 in snail digits,
"desk"/"task" = dash, a number word opening a command read as its first literal (except before
another number).

Then, the wider ask (`/explore`):

> *"can we make matcher to match to likely sentence? Having STT miss often is very annoying and
> leads to constant "say again" replys.*
> *like `six mark snail bravo victor to desk nine` has structure of 'set mark' + 'snail' +
> '<snail grid>' even though words were miss transcibed."*

## Speech logs, last six sessions (2026-12-15..17)

Every "say again" in those logs:

| heard | confidence |
|---|---|
| what's target is available | 0.91 |
| set mark bearing zero zero zero two kilometers | 0.87 |
| Subs by www.zeoranger.co.uk | 0.84 |
| set mark snail bravo victor two nine | 0.82 |
| six mark snail bravo victor to desk nine | 0.78 |
| set mark snail bravo victor to task nine | 0.77 |

Flight commands (altitude, speed, heading, break turn, controls) acted every time.

## Explore

### Round 1 — user's answers, verbatim

> *"I think speech logs have the one-law testing commands by code as well. Regardless, flight
> commands have worked fairly well.*
>
> *Problem I have is that I get into say-again loops. I say something, whisper miss-STT's it, I get
> say again. I say again, whisper again misses part of it, and say-again. That a few times and I've
> flown too far. Also it's very annoiying.*
>
> *The way I see it, we have short commands that must be reliable and work fast. Such as flight
> commands, setting heading, speed, alt. Scan direction. Selecting target and engage command.*
> *Then we have long(er) commands that can take more time, inlcuding processing for what it likely
> is (because STT makes mistakes). We might use the brain layer for this, there's already the small
> model available and it could be used to process what a sentence propably is when given templates
> to choose from.*
>
> *Values are a risk, that is true. That is why we need to 'number is expected here' markers. And
> the IRSA marker. BTW in radio comms 9 is often spelled as "niner", add that as excepted word to
> whisper and map it to 9.*
> *Named places can practically never be used in speech commands, they would not get STT'd
> correctly. We'd need something far more capable than whisper for that."*

On how a human crew member handles a half-heard command:

> *"they'd ask for the missed part: "say again heading" -> "heading 3 1 5", "mark snail C U 5 and
> say again rest" -> "set mark C U 5 3 1".*
> *the problem is also that a human would use the previous sentence as reference. Whisper and
> Petrobrain does not. So the command I repeat is a completely new command that easily get STT
> mistakes again. Human would know that I already said "set mark C U 5 ..." so the important part
> is the one he missed the first time. But this is challenging for code, I presume."*

On the cost of a wrong guess:

> *"with marks, not much. I can alway set a new mark. It costs time saying the commands. But so
> does repeating a command over and over again.*
> *with target selection commands, it costs time exactly when I don't have much time."*

> *"We could set a set of commands that cannot be guessed"*

"set mark bearing zero zero zero two kilometers": *"that was from my own position"* — a command
form that does not exist yet (only "set mark from mark/waypoint N ..." does).

### Round 2 — user's answers, verbatim

Shown: keep the failed attempt, ask for the missed part ("…, say again rest"), fill the gap or merge
two attempts; short/critical commands exact and never guessed; long commands to the brain to pick
the likely template.

On what the pilot says back after "say again <part>":

> *"depends*
> *- "set target, triple A, 1 o'clock, 3 km" > "say again target type" > "triple A"*
> *- "set mark from waypoint two bearing 3 1 5 2 km" > "say again bearing" > "bearing 3 1 5"*
> *- "set mark snail C U 5 2 1" > "mark snail C U 5 and say again rest" > "snail C U 5 3 1"/"C U 5 3
> 1"/"5 3 1" - here all the numbers need to be repeated, but preceding part can be dropped."*

How long an unfinished command stays open:

> *"keep up to 10 s (configurable) or until I say something else"*

Target selection:

> *"I prefer short form, but there may be exceptions.*
> *- "set target, 12 o'clock, 2 km" <- pick the one that matches best, highest threat unit*
> *- "target that" <- refers to what Petrovich reported last*
> *- "set target, armor, north east of/from mark 3"*
> *- "set target, ahead"/"set target, 12 o'clock" <- pick the nearest one*
> *Often it's more important to get a target selected in the right group, then there are the step
> commands that I can use (I have not tested them yet) to step between targets. By defaulting to
> most dangerous target in the group, by what player specified, it's most probably the correct
> one."*

Never-guess list — main loop's draft *I/you have controls, engage, disengage, launch, weapons
arm/safe, break turns*: *"that is a good starting point."*

### Settled so far

- **Short, critical commands stay exact and are never guessed** — starting list above.
- **A long command that half-matched is kept open up to 10 s (tunable), or until the pilot says
  something else.** Petrovich reads back what he got and asks for the named missing part, the way a
  crew member would ("say again bearing", "…C U 5 and say again rest").
- **The reply may be just the missing part or the command again, with the front dropped** — each of
  the user's examples. A missing *value group* is repeated whole ("5 3 1", all the digits), not just
  the one missed digit.
- **Values stay typed** — number-expected and IRSA-expected positions are how guessing stays safe;
  named places are out of reach for whisper and stay out of speech commands.
- "niner" → 9, known to whisper (user direction, round 1).
- A brain-layer pick among templates for a long command with no clean match — direction given,
  not yet shaped.

**Filed as `[[BL-B166]]`.** **Out of this item, filed separately:** "set mark bearing … distance …"
from ownship (a missing command form, `[[BL-B167]]`); the target-selection forms (`[[BL-B168]]`) and "highest threat in the group" default (command
vocabulary and target choice, not matching).

**Reading so far (main loop, not the user's words):** the defect is the *loop*, not the single
miss — each retry is matched as a brand-new utterance, so nothing learned from attempt 1 helps
attempt 2. Brain-layer already has a "classify an unmatched utterance into a command" path
(BR-1 `CONFIRM <token>`), token-level only, no slots.

## Evening sortie — `body-layer/logs/speech-20261217-184856.jsonl` (after BL-B166 merged)

22 utterances, 15 acted correctly. The misses, with the user's account of what was meant:

| sim s | heard | result | user: meant |
|---|---|---|---|
| 669.9 | "Scrante" | acted `cancel_task` (match 0.62) | (main loop's guess: "scan right") |
| 858.0 | "front seat" | acted `report_bearing_e` (match 0.65) | mis-STT |
| 1128.5 | "kind of life" | fallthrough | mis-STT |
| 1243.0 | "lock it" | say again | mis-STT, actual not remembered |
| 1246.9 | "Remember it." | say again | **"mark it"** — `it` = the unit last reported |
| 1266.8 | "ten twelve o'clock" | confirm `report_clock_10` | — |
| 1274.0 | "and develop a clock" | say again | **"scan twelve o'clock"** |
| 1487.3 | "hit" | say again | — |

### User's words, verbatim

> *"lock it" miss STT, I don't remember the actual.*
> *"remember it" - my intention was "mark it" with `it` being the unit last reported*
>
> *"front seat", "kind of life", "lock it" - miss-STT*
>
> *"and develop a clock" -> "scan twelve o'clock"*
>
> *Don't dig action on the weak ones. The bigger problem is not getting action because of STT
> errors.*

So: the two weak matches that were acted on are **not** to be pursued. The problem is short,
non-critical commands (scan family) garbled past matching — BL-B166 only repairs long commands.

### Explore — user's answers, verbatim

Asked: is "remember it" a natural form to add; what should he do with a garbled short command.

> *1 - "mark it/that/them" is better*
>
> *garbled short commands - these should use similar fuzzy matching as long ones. I'll rather
> Petrovich take action that I can correct than frustrating say-again loops where nothing happens.*

So "remember it" is **not** added; "mark them" is (today only "it"/"that" are referent words,
`audio-adapter/src/vocabulary.py` `REFERENT_WORDS`). Filed as `[[BL-B171]]`.

Asked to confirm the never-guess list stays exact. User, verbatim:

> *target selection need some fuzzyness, it can be a complicated command.*
> *Target selection is also something that needs a fast and reliable way to say something like
> "target/engage the thing in front, about at HUD area" with a short command like "target ahead"
> or "target boresight" or something like that.*
>
> *Do check BL-B130 first.*

### BL-B130 measured (main loop, 2026-12-17)

Prompt rebuilt from the shipped vocabulary plus the 38 patterns in `body-layer/config/rules/*.lua`,
tokenised against the vocabulary inside `ggml-small.en.bin` (greedy longest-match, an
approximation of whisper's BPE, within a few tokens):

- **197 words, ~236 tokens; the cap is 224** (`n_text_ctx` 448 / 2).
- **Dropped from the front: the framing sentence and "scan ahead"** — the only place "scan" and
  "ahead" appear in the prompt. The scan family is exactly what garbled this evening ("Scrante",
  "and develop a clock").
- The adapter's own guard counts **words** against 200, so at 197 it never warned.
- Multi-token words that pushed it over are mostly the IRSA alphabet (`set_mark_snail`, BL-19
  Stage 5, merged 2026-12-11): foxtrot/juliett/november/romeo/sierra/yankee 3 tokens each, most
  others 2.

Correlation, not yet proof: no bench has compared recognition with and without the dropped words.

### Boresight commands — user's words, verbatim

> *actually: "scan boresight" "target boresight" "engange boresight" would all be really usefull.
> Boresight here would mean first along boresight and also within pilot HUD limits. That'd be an
> easy way for me as pilot to direct Petroviches attention to something specific.*
> *Create item and queue.*

Filed as `[[BL-B172]]`. Queue: `[[BL-B130]]` → flight → `[[BL-B171]]` → `[[BL-B172]]`.
