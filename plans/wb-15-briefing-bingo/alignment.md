# WB-15 goal alignment

## Goal check

- **Role** Goal Aligner
- **Revision** ad34db40
- **Verdict** ALIGNED

The player can choose the simulated flight bingo threshold in briefing.
Wingmen use that shared threshold for their existing bingo calls.

| Expectation | Evidence and implication |
| --- | --- |
| E1. Loadout shows a 0–100% slider and a read-only whole-kilogram value. | Percentage is inferred to mean percent of loaded fuel shown in the same section. The briefing payload exposes that mass as loadout.fuel_kg. Label the reference clearly. |
| E2. The untouched threshold is 200 kg. | Opening, refreshing, or skipping briefing alone must not replace the default. Below 200 kg loaded, keep the 200 kg readout until interaction even though the thumb is at the range limit. With no usable reference mass, keep the default and disable percentage input. |
| E3. Moving the slider updates the whole-kilogram readout and Body Layer. | Use the same rounded integer for display and the setting. Zero is a valid explicit threshold. The change applies to the whole flight during the current mission and does not wait for briefing completion. Reopening the current briefing can show the setting already selected. |
| E4. A new mission starts at 200 kg, including a restart using the same mission file. | A previous flight selection cannot override the untouched default. A late update from an old briefing cannot leak into a new flight. Bingo acknowledgements and retries should reflect the current threshold. |

E1 reference mass and E2/E4 edge handling are inferred from the request and
available briefing data. No user decision is needed before design.

## Plan check

- **Role** Goal Aligner
- **Revision** fd520b88
- **Verdict** ALIGNED

- **E1 and E2.** The range and companion output use loaded fuel as their
  reference. The untouched or unavailable state still displays and applies
  200 kg, including low fuel where the thumb is at its upper limit. Page
  initialization performs no setting write.
- **E3.** Immediate display and validated rounding use the same integer.
  Ordered writes and the asynchronous reader extend the chosen threshold
  to every wingman during the same flight, including after takeoff.
- **E4.** A separate run identity protects repeated uses of the same
  mission file. The run token, local activation check and mission reset
  prevent delayed pages, requests or responses from changing another
  flight. Transient errors retain the current flight threshold.

No pending user decisions. **Next action** Implement and verify the plan.
