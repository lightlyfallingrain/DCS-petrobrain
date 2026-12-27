# WB-8 goal alignment

Role: Goal Aligner
Assessed revision: `9c3ea346f3610bb7d4363ed2c89628a56b7e9618`
Verdict: **ALIGNED**

## Goal check

The player uses cockpit radio controls to reach the intended wingmen and hear their replies in the
DCS simulation.

1. E1. Powered, on-frequency transmission reaches the wingmen on that frequency. Their replies
   and other wingman lines are audible only through the matching receive path, with cockpit gain.
2. E2. Both Mi-24 seats use the pilot's radio selection and preset tuning. Each seat uses its own
   applicable audio controls. Petrovich's wingman-lost call stays on intercom.
3. E3. Preset and direct tuning resolve to the same frequency contract. On radios with a mode
   switch, the selected mode determines which tuning source is active.
4. E4. Future integrations can represent seat-local radio selection and gain alongside shared
   tuning, direct-entry aircraft, and radio operation in a single seat without Petrovich.

## Plan check

- E1–E2: The approved fixed wingman frequency, separate TX/RX paths and playback-time receive gate
  cover matching, power and volume. The aircraft-specific resolver owns the Mi-24 cockpit rules.
- E3–E4: Preset lookup and direct entry both yield Hz. The service consumes resolved paths
  independently of crew and tuning controls. Future aircraft serve as contract checks only.
- Verify Mi-24 copilot radio/ICS routing and the available frequency readout against cockpit
  evidence. Mi-24 preset selection must work through a verified tuned readout or active-preset
  lookup. Capture any remaining live uncertainty under the approved verification scope.
- WB-9 channel changes and additional aircraft are deferred. No unresolved player decision.
