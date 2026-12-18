# BL-B175 — alignment

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

## Goal check — 2026-12-18

**Verdict:** ALIGNED

### Why

The pilot's dominant in-flight problem is "say again" loops: he keys the intercom, says a command,
and nothing happens (`[[X-T32]]`, *"The bigger problem is not getting action because of STT
errors."*). Whisper only hears command words well when they are in its 224-token prompt, and that
prompt overflows **silently** as the user adds rule files. It has already happened once: "scan"
fell off the front and scan commands came back garbled (`[[BL-B130]]`). So the purpose is that
**adding commands never quietly makes existing commands harder to hear**, and that the words the
pilot is most likely to say right now get first claim on the prompt.

Asked once more: why does the cap matter if BL-B130 fixed it? Because BL-B130 made the overflow
loud, not impossible. The next rule file with new words turns it into a spoken "Action file error"
and a list of dropped words, and the user then has to choose which commands to give up. BL-B175
makes that choice by rule (current mode first) instead of by the user, and gives the letters a
second pass so they stop competing for the budget.

### Player expectations

- **E1** — Every command the pilot can give in Petrovich's current mode is heard at least as well
  as it is today. Taking IRSA out of the first pass and reordering by tier is no worse on the
  recorded corpora than BL-B130's fitted prompt, measured before it ships. The 2026-11-18 bench
  (`audio-adapter/research/2026-11-18-state-hint-bench.md`) says removing words can hurt unrelated
  in-mode phrases, so this has to be measured, not assumed.
- **E2** — When the user adds or edits a rule file, the words of in-mode commands do not silently
  disappear from the prompt. If something has to go, out-of-mode and expendable words go first.
  The user is told loudly only when in-mode command words cannot fit (BL-B130's posture).
- **E3** — Flight commands with numbers ("fly heading two seven zero", altitude, speed) answer at
  first-pass speed when the digits were heard. Digits 0–9 stay in the first pass (user's words).
- **E4** — Short, time-critical commands ("launch", "break left", "I have controls") never wait
  for a second pass.
- **E5** — A command with letters in it ("set mark snail alpha bravo …") gets them right more
  often than today, where six letters are missing from the prompt. It may answer later than a
  plain command; the user said that delay is acceptable.
- **E6** — When a command matched but its number or letter did not resolve, Petrovich re-listens
  to the same clip before he falls back. The pilot hears "say again <slot>", or a BL-B174-style
  question for the unheard value, only after the targeted second pass has also failed.
  `(derived — from where the user placed C in BL-B173's order)`
- **E7** — Handing control over in either direction ("you have controls" / "I have controls")
  is heard well in every mode, because it is the command that changes the mode. The first command
  after a handover is heard with the new mode's priorities. `(derived)`
- **E8** — Petrovich never speaks a system error because out-of-mode words were left out of the
  prompt. That is now normal behaviour that can change at a handover in flight, not a broken rule
  file. A spoken error stays reserved for in-mode words that cannot fit. `(derived — from the
  user's "out-of-mode is player error" and BL-B130's fail-loud posture)`
- **E9** — After a sortie flown with the feature, the user can open the logs for any utterance and
  see the audio, the prompt it was decoded with, which words were cut, whether a second pass ran,
  and both transcripts. That is enough to re-bench the sortie against another prompt (user: *"that
  is the most usefull way to measure"*).
- **E10** — Intercom behaviour is unchanged by the channel split. A radio (full-trigger) clip still
  does not reach Petrovich; the radio profile is a placeholder until `docs/concept/wingbrain.md`
  is built.

### Open assumptions

- **What "mode" is** — serves the why: Petrovich's own state as body-layer knows it, on two axes.
  The first is whether Petrovich has the controls (flight commands in-mode). The second is his
  seat (9K113 commands in-mode only when he is the operator — *"Only copilot Petrovich can use
  9K113"*). A command is in-mode when any mode it belongs to is current. Would not serve: a single
  "flying" flag, which would rank 9K113 words wrongly when the player sits in the front seat.
- **What tiers do when everything fits** — serves the why: nothing. With IRSA out of the first
  pass, today's prompt is about 186 of 220 tokens (237 − 51), so every in-mode and out-of-mode word
  stays and tiers only decide what goes when a future rule set overflows. Would not serve: a
  separate prompt per mode with out-of-mode words always removed, the user's first phrasing taken
  literally. The 2026-11-18 bench measured that at 129 ok / 3 wrong against 141 / 1, which breaks
  E1. The user's answer allows removal *"where value is greater"*, so it needs a measurement
  showing a gain first.
- **Which words count as "command words" for handover** — serves E7: handover words are top tier
  in both modes. Would not serve: handover words filed under "flight commands", so they rank low
  exactly when the pilot is trying to hand over.
- **What triggers the IRSA pass when the first pass broke the command's own fixed words** —
  serves E5: the template is also recognised when the best step-3/step-4 candidate has an IRSA
  slot, so the letters get their pass before Petrovich acts or asks. Would not serve: an IRSA pass
  only on an exact first-pass template match, which makes a garbled "set mark snail …" worse than
  today because the letters have also left the first pass.
- **Where the second pass sits relative to BL-B174's "ask for an unheard value"** — serves E6:
  the second pass first, then the question. Would not serve: asking the pilot first, which spends
  his voice on what a re-decode of audio already captured could fix.
- **What is measured, and on what** — serves the why: bench on the offline corpora now (~252 +
  164 clips; they predate the newer rules, so they cover old commands only), then confirm on
  flight clips once `--clip-log` has run live, which it has not yet. Would not serve: waiting for
  flight clips before building anything, or treating the offline bench as proof for commands it
  has no recordings of.
- **Flight-clip retention** — serves the why: keep enough sorties to re-bench a prompt change
  against several flights. Would not serve: an automatic purge that deletes the clips of the
  flight the user is about to report on. The per-run 500 MB cap exists; retention across runs does
  not. See Q2.

### Findings

1. **Tiers have nothing to cut today** — lens: purpose
   - Assumption: B is needed now.
   - In the sim / the pilot would see: no difference. Taking IRSA out of the first pass alone
     restores about 34 tokens of headroom, so part B changes nothing in the cockpit until a rule
     set overflows again.
   - Grounded in: the entry's own measurement (237 wanted; IRSA 51; budget 220).
   - Suggests: B is insurance, and it can only be shown working on a deliberately over-budget rule
     set. That is fine if the user wants the insurance now (he asked for a *"future proof"*
     solution), but the near-term gain the pilot will feel comes from C (letters and re-listening)
     and D (data). See Q1.
2. **Out-of-mode removal is allowed, not wanted for its own sake** — lens: world truth (measured)
   - The user made it permissible (*"we can choose to implement where value is greater"*), and the
     only measurement says it costs in-mode accuracy. The entry already says "the plan measures,
     not assumes"; E1 is the contract that holds it to that.
3. **Mode change is a cockpit event, not a configuration error** — lens: crew sense (E8)
   - When the prompt changes at a handover, the pilot must hear nothing about it. A crewmate who
     announces "action file error" because he took the controls is wrong in a way the pilot will
     notice on the first flight.

Vignette walked: the pilot says "you have controls". STT hears it poorly, the handover does not
happen, and the pilot follows with "fly heading two seven zero". With tiers, flight words now rank
low, but they still fit today, so the command is heard; Petrovich answers that he does not have the
controls, whatever "unable" form the flight rules give today (not checked here). The failure the pilot sees is the handover, not the heading.
That is acceptable while everything fits. It is the case where any future removal of out-of-mode
words costs the most, and it is one more reason removal needs a measured gain (E1, E7).

### Questions for the user

- **Q1** — Once IRSA leaves the first pass, everything fits again with about 34 tokens spare, so
  the mode tiers (B) change nothing until a rule file overflows. Do you want B built now and proven
  on a deliberately oversized rule set, or C and D now and B when an overflow first comes?
  Recommend: build B now but thin, because you asked for future-proof and it is cheap while the
  fitter is open. Proving it needs a synthetic test, not a flight.
- **Q2** — Flight clips (~5 MB per sortie): keep every sortie's clips until you delete them, or
  keep the last N sorties automatically? Recommend: keep all. They are git-ignored and small, and
  the data is the point of D.

### Answers (2026-12-18)

Main loop put Q1, Q2 and a third question to the user with a recommendation on each; the user
replied *"continue"*, taken as acceptance of all three recommendations:

- **Q1 → build B now, thin**, proven on a deliberately oversized synthetic rule set; no flight.
- **Q2 → keep all flight clips until the user deletes them**; no automatic retention.
- **Q3** (main loop's): bench on the ~252 offline recorded clips now; flight clips from
  `--clip-log` refine later. Building does not wait for BL-B171/BL-B174 flights.

## Plan check — 2026-12-18

Performed inline by the main loop (`/non-agentic-workflow`). The same session wrote the plan, so
this is a self-check, not an independent read.

**Verdict:** ALIGNED

| expectation | stage | status |
|---|---|---|
| E1 | 1 | met — bench gate `A_full` vs `D_tiered` before Stage 2, threshold U2, stop-and-ask on failure |
| E2 | 1 | met — synthetic oversized set: out-of-mode cut first, `prompt_truncated` names in-mode words only |
| E3 | 1 | met — digits are static vocabulary, never-cut tier, test (d) |
| E4 | 3 | met — no trigger for legacy tokens, bare words, complete numbers; tested |
| E5 | 3, 4 | met if U1 = record; otherwise deferred → flight card, `#needs-flight` on [[BL-B175]] |
| E6 | 3 | met — pass 2 inside `/transcribe`, before the row is queued; "say again" / BL-B174 question only when pass 2 fails |
| E7 | 1, 2 | met — `flight_handover` has no mode, never cut; the new mode reaches the prompt within one 1.0 s poll (finding 2) |
| E8 | 1 | met — mode change never touches the `PUT /rules` response; overflow is judged at push time across every mode |
| E9 | 3 | met — clip log: audio, pass-1 prompt and cut words, modes, `second_pass` with its prompt and transcript; `correlation_id` joins the speech log |
| E10 | 1 | met — `channel` other than `ics` is a 400; capture still drops radio clips, unchanged |

Open assumptions: all settled in the plan's "Answers to the goal check's open assumptions". The seat
axis is the one partial: carried on the wire, tiers nothing until the 9K113 commands have a
category. That deferral now has its home: a line added to [[BL-B173]]'s open question.

### Findings

1. **No reordering, by design.** Lens: world truth (measured). The goal check's B said "ordered by
   mode". The plan keeps the prompt order and uses mode only to choose what gets cut. Grounded in the
   2026-11-18 bench: reordering alone added a wrong command. This serves E1. In the cockpit, the
   pilot notices no change.
2. **One-poll lag after a handover.** Lens: the non-obvious case. Vignette: the pilot says "you have
   controls", then "fly heading two seven zero" within a second, on an over-budget rule set where
   flight words were cut while not flying. The heading command could be decoded with the old
   prompt. Today nothing is cut, so this costs nothing. If it ever bites, the fix is for body-layer
   to push the mode at the handover itself. Not a Stage now.
3. **Pass 2 overrides a complete pass-1 letter match.** Lens: purpose. Correct: pass 1 has no
   letters in its prompt, so its letters are the weaker guess. Pass 2 is used only when it matches
   the same rule completely.

### Questions for the user

None beyond the plan's U1 and U2.
