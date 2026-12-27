# WB-14 goal alignment

## Goal check

- **Role** Goal Aligner
- **Revision** `87a3873c`
- **Verdict** ALIGNED

Keep the player informed when a wingman loses a type of ammunition or reaches
bingo fuel, without forcing repeated manual status checks.

| Expectation | Evidence and implication |
| --- | --- |
| E1. Announce each carried weapon type once when its remaining ammunition reaches zero. | The request is about weapon types, with examples separating pods and the internal gun. Use the best stable grouping the DCS observations support, aggregating duplicate stations of a type. With WB-13's positive-only observations, disappearance from a fresh, complete ammo reading can establish depletion after the type was observed carried. An initial empty reading or an unavailable reading alone establishes no depletion. A later positive count makes a subsequent depletion reportable. |
| E2. Announce bingo below 200 kg total fuel. | The temporary value and strict comparison are explicit. A first reliable reading already under the threshold warrants a warning. A fresh reading at or above the threshold clears the low-fuel episode, allowing a later episode to report again. Unavailable data alone establishes no crossing or recovery. |
| E3. Give the player 20 seconds to acknowledge each bingo transmission. | The requested phrases are “copy” and “roger”, optionally followed by “bingo fuel”. Start the interval from transmission, using the closest reliable playback/transmission event, so time spent waiting for the radio does not consume the response window. Repeat every 20 seconds while still awaiting acknowledgement during that low-fuel episode. A confirmed episode stays quiet until recovery. |
| E4. Bind acknowledgement to the right radio exchange. | Existing radio supports individual and flight addressing and frequency eligibility. An addressed acknowledgement applies to a pending bingo report from that member. For an unaddressed reply, prefer the latest eligible bingo call heard on the frequency so one routine “copy” cannot silently acknowledge several reports. With no pending eligible call, the phrase has no effect on bingo state. |

E1's observation requirements and E2–E4's lifecycle and routing details are
inferred from the player's request and the existing radio conventions.
Briefing-driven bingo fuel remains deferred. No user decision is required to
start design. Confirm available ammunition identity and acknowledgement
routing against the shipped interfaces during design.

**Next action** Architect designs the report state and radio integration.

## Plan check

- **Role** Goal Aligner
- **Revision** `0f12301b`
- **Verdict** ALIGNED

- **E1** Complete fresh readings establish depletion after a positive count.
  Unknown readings preserve the baseline. Separate gun and pod reports depend
  on distinct DCS descriptors. A shared descriptor yields one report when its
  combined count is exhausted. This limit is acknowledged in the plan.
- **E2** The strict 200 kg threshold, first-low warning, and recovery reset
  cover independent episodes for each wingman.
- **E3** Queue delay leaves the 20-second interval intact. Missing telemetry
  defers repeated warnings until the low state is observed again. Confirmed
  episodes and recovered fuel invalidate unsent repeats.
- **E4** Exact radio-only phrases and ordering/frequency checks preserve
  command routing and bind lead’s reply to a single pending report. A
  flight-addressed acknowledgement selects the latest eligible call, in line
  with the single-report interpretation for bare acknowledgements.

No unresolved user decision. **Next action** Implement and verify the planned
radio and telemetry behavior.
