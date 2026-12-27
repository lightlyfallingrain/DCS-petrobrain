# BL-B175 — alignment

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

**Verdict:** ALIGNED (goal check and plan check, 2026-12-18; self-check, non-agentic).

**Why:** adding commands must never quietly make existing commands harder to hear. `[[BL-B130]]`
made overflow loud, not impossible; BL-B175 chooses what goes by rule (current mode) and moves
letters out of the budget.

## Expectations

| id | expectation | covered by |
|---|---|---|
| E1 | in-mode commands heard at least as well as with BL-B130's prompt, measured | Stage 1 bench; U2/U3 |
| E2 | rule edits never silently drop in-mode words; out-of-mode go first; loud only for in-mode | tiers, `worst_overflow` |
| E3 | number commands at first-pass speed; digits 0–9 stay in pass 1 | static vocabulary, never cut |
| E4 | short, time-critical commands never wait for a second pass | no trigger for them |
| E5 | letters heard better than today; later answer acceptable | T1/T3; **measured in Stage 4 (U1)** |
| E6 | unresolved letter/number slot re-listened before "say again" or the BL-B174 question | pass 2 inside `/transcribe` |
| E7 | handover heard well in every mode; next command uses the new mode | `flight_handover` modeless; one-poll lag |
| E8 | no spoken error because out-of-mode words were cut | overflow judged at push, every mode |
| E9 | per utterance: audio, prompt, cut words, second pass, both transcripts | clip log |
| E10 | intercom unchanged; radio clips still do not reach Petrovich | only `ics` accepted |

## Settled assumptions

- **Mode:** controls (`flying`) and seat (`operator`). Seat ranks nothing until the 9K113 commands
  have a category (`[[BL-B173]]`).
- **Tiers when everything fits:** nothing happens. Out-of-mode removal is allowed by the user only
  where it measurably gains; the one measurement says removal hurts, so tiers only cut over budget.
- **Q1:** build tiers now, thin, proven synthetically. **Q2:** keep all flight clips. **Q3:** bench
  offline corpora now; flight clips refine later. (User: *"continue"*, 2026-12-18.)

## Unresolved concerns

- E5 has no evidence until the letter recordings exist.
- Over budget, a pilot giving a flight command within ~1 s of a handover could be decoded with the
  old mode's prompt. No cost while nothing is cut.
