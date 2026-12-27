# WB-14 automatic wingman state reports

- **Role** Architect
- **Revision** `0b8dc32b`
- **Verdict** Ready for implementation after plan alignment.

## Goal and acceptance

Report each observed ammunition type running out and each wingman's total fuel
dropping below 200 kg. Say “Two, out of rockets” or “Two, bingo fuel” with the
actual wingman number and observed weapon label. Lead can say “copy” or
“roger”, optionally followed by “bingo fuel”. Repeat bingo every 20 seconds
while the episode remains pending. Briefing-driven fuel and flight-control
changes are outside this item.

## Design

1. **Observations and ownership.** Factor the existing WB-13 fresh,
   mission-matched snapshot lookup so the status query and automatic reports
   use the same validated inputs. Keep report state on the crew poll, per
   current wingbrain identity. Drop it on mission stop or member replacement.
   Treat unknown ammo/fuel as unknown and retain the last known state across
   gaps. Once a previously positive ammunition label is absent from a
   complete new reading, issue one depletion report. The initial reading
   establishes which labels are carried, and a later positive reading
   re-arms that label. Keep the existing observed display/type labels and
   aggregation. Distinguish internal and pod ammunition where DCS supplies
   different descriptors. The same descriptor on both supplies one combined
   count because station identity is unavailable from this observation. No new
   telemetry wire format is needed.
   [DCS getAmmo](https://wiki.hoggitworld.com/view/DCS_func_getAmmo)
2. **Fuel episodes.** A first valid reading below 200 kg starts an episode.
   A known reading at or above 200 kg clears it. Missing readings leave the
   episode and acknowledgement intact and defer attempts until a valid low
   reading is available. Use bounded body-layer tuning for 200 kg and 20 s.
   Keep one pending attempt per wingman. Set the retry deadline from accepted
   radio transmission on a monotonic clock, so PTT or radio queue delay
   consumes none of the 20 seconds. Handle unsuccessful or dropped attempts
   through the existing guarded delivery lifecycle with bounded retry
   pacing. Reset/recovery and acknowledgements invalidate queued repeats.
3. **Radio.** Reuse the asynchronous wingman speech path and PTT gate.
   Extend its guarded delivery/completion path only as needed for autonomous
   lines, preserving existing triggers and command readbacks. Verify mission
   and member identity at worker claim. Use the existing wingman tuning and
   capture the accepted transmission's frequency and sequence for bingo
   acknowledgement eligibility. The radio response already provides both.
   Deliver worker results to the crew poll for state updates. Keep each label
   to one report per depletion and avoid queue growth on consecutive polls.
4. **Lead acknowledgement.** Use the existing radio address parser and
   player-origin/tuned-recipient filter. Match only normalized “copy”,
   “roger”, “copy bingo fuel” or “roger bingo fuel” after a valid address.
   Require literal phrase matching for this action. An acknowledgement
   applies only to a transmitted, still-pending bingo call on that frequency
   and cannot precede that call in the radio exchange. An explicit wingman
   number selects that wingman. Bare or flight-addressed acknowledgement
   selects the most recent eligible call. Ignore acknowledgements with no
   eligible episode. Preserve other radio commands and replies.

## Verification

- Normal-entry replay with distinct ammo labels, complete empty versus
  unknown observations, restock, two members, lifecycle replacement and
  stale telemetry.
- Fake clock and delivery for exact threshold, first low and recovery,
  warning delayed by PTT, 20-second repeats, failed/dropped attempts,
  acknowledgement before/after a call and while a repeat is queued,
  frequency and individual/flight address selection.
- Prove all four spoken phrases through the radio matcher with negatives
  for fuzzy and unrelated phrases. Verify ordinary radio readbacks and
  manual status continue through their existing paths. Run required full
  suites for touched layers, generated defaults and command reference check.
  Live aircraft descriptor granularity and radio timing remain observations
  for flight feedback.

## Decisions Requiring User Input

**Answered** No user decisions required. The interim threshold, report phrases
and interval are specified. The design uses available ammunition identity and
existing radio conventions for the remaining details.

**Next action** Verify plan alignment, then implement.
