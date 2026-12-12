# "Say again" — acceptance card

DCS World video game add-on (Mi-24P), single-player — "say again" asks the simulated copilot
Petrovich to repeat his last transmission over the intercom; nothing here touches real hardware.

**Branch to test: `main`.** DoD passed; this feature merges there automatically.

**Published card (use this one in flight):** https://claude.ai/artifact/FK6MybE8fYeHg5hd7A5EUC —
same content as below, laid out for reading in a cockpit. This file is the source of truth; the
card is generated from it.

## What this checks

Saying "say again" / "repeat" / "repeat that" repeats the **latest message he started**, verbatim,
word for word — not a freshly composed report. If a message is still playing when you say it, it
finishes first, then the repeat comes. The repeat carries the original's urgency (an urgent threat
call's repeat is itself urgent) and, if the original was a question ("Confirm ...?"), the repeat
re-opens that question so "yes"/"no" still works. This is the first build (`[[BL-B157]]`): it
repeats the last message he **started**, not necessarily the last one you heard **in full** — if
he had just started a new line the instant before you pressed the intercom, "say again" gives you
that new line, not the one before it. Fixing that ("heard in full at the ICS press") is
`[[BL-B158]]`, deferred, not part of this card.

## Not testable this flight

- **"Heard in full at ICS press" precision** — not built yet (`[[BL-B158]]`). If you catch a case
  where "say again" gives you a line you'd only just started hearing rather than the one before
  it, that is the known, deferred gap — report it anyway (see "Bring back"), but it is not a
  defect in this build.
- **"Petrovich, say again" (naming him first)** — by design this still goes to the brain as free
  text, not the plain repeat. Agreed as a known, unlikely case; not built.
- **Brain-driven confirms** (a question the *brain* asked, not the band's own low-confidence
  prompt or an OBSERV-off confirm) — repeating one replays the words but will not re-open an
  answerable window. Narrow, disclosed gap; only testable if you happen to hit that exact
  confirm shape.

## Restart required

body-layer gained a new command path and two new spoken-reply templates — restart it before
testing. Nothing else changed; no new CLI flag, no new tunable.

## Prerequisites

- Any ordinary flight with Petrovich talking — a contact report, a confirm question, or a
  readback all work as the "message" to repeat.

## Test Cases

1. **Get him to give a multi-line report** (e.g. ask for a contact report with more than one
   contact), let it finish, then say "say again". **Expect:** the whole report repeated, word for
   word, not just its last line. **Record:** did it repeat the complete report or only part of it?
2. **Say "say again" while he is mid-callout** (talk over him). **Expect:** he finishes the
   in-progress line first, then speaks the repeat right after it — not interrupted, not queued
   behind anything newer. **Record:** did the repeat come immediately after the original finished?
3. **Say "say again" right after mission start**, before he has said anything. **Expect:**
   "Unable." **Record:** exact wording heard.
4. **Say "silence", wait for him to go quiet, then say "say again".** **Expect:** "Unable,
   silence." — spoken even though he is silenced (the one deliberate exception) — and he stays
   silenced afterward (no further lines leak through). **Record:** did "Unable, silence." play,
   and did he stay silent for everything else?
5. **Trigger an unclear/low-confidence command** so he asks "Confirm: ...?", then say "say again"
   instead of answering. **Expect:** the same confirm question repeated, and a "yes" right after
   it still commits the original command. **Record:** did "yes" after the repeat actually commit
   it?
6. **Get an urgent threat call** (a SAM/AAA launch or similar high-priority callout), then
   immediately say "say again". **Expect:** the repeat is itself urgent — it cuts in ahead of
   whatever else is queued, the way the original threat call did. **Record:** did the repeat
   interrupt, or did it wait politely in the queue?

## Edge Cases to Probe

- **Two "say again"s in a row.** **Expect:** both repeat the same original message, not the first
  repeat's own echo.
- **A line said while silenced, then unsilence, then "say again".** **Expect:** the repeat gives
  the last thing you actually *heard* (before silence), not a line that was suppressed while
  silenced.
- **A low-confidence utterance makes him say "Say again?" (his own prompt that he didn't
  understand you), then you say "say again."** **Expect:** "Unable." — his own "Say again?"
  prompt is not what gets repeated.

## The one thing worth the most if you can get it

**Does the repeat's urgency and ordering actually feel right in a busy moment** — test case 6, an
urgent call repeated under real radio/callout traffic. A fixture test proved the mechanism; this
is the first time it's been tried against real, overlapping cockpit speech.

## Pass Criteria

"Say again" repeats the latest started message verbatim, in order (finishing anything in
progress first), with the original's urgency preserved; "Unable." when there's nothing to repeat;
"Unable, silence." when silenced, with silence otherwise unbroken; a repeated confirm question is
still answerable; nothing else about state, tasks, or control changes because of it.

## Bring back

- Anything that surprised you is worth more than anything on this list.
- Did you ever get a repeat that felt like it was the line you'd *just* started hearing rather
  than the one before it? (That's the known `[[BL-B158]]` gap — useful to know how often it comes
  up in practice.)
- How did the urgent-repeat case (6) feel in the moment?
- Any case where "say again" seemed to change something else (a task, a scan, control) that it
  shouldn't have?
