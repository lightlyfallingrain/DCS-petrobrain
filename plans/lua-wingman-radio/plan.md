# Lua wingman radio commands

Architect reviewed `ffff7841504bc7725dbc8b84707ba56cc4095e9c`. **READY FOR IMPLEMENTATION**. [Aligned outcomes](alignment.md).

## Rule interface

- Replace the two empty handlers with Lua decisions and `say(...)` readbacks. Keep the existing speech patterns and slots. Remove the two rule-ID branches in `WingmanRadio`. The usual radio rule path invokes both shipped and custom handlers.
- `wingman.set_radio_channel(radio, channel)` resolves the current mission preset for the received recipients. Use a checked string and a whole channel from zero through 2^53 − 1, matching the briefing preset decoder. Enforce the R-863/R-828 names and require a live player reception, origin frequency, reply scheduler and retune callback. Return `queued` to Lua. Stage one destination for the exchange. The shipped handler checks incoming slot types and range, speaks the current channel readback on acceptance and stays silent when no preset is available.
- `wingman.request_formation(shape [, spacing])` is the synchronous radio counterpart to the queued `wingman.set_formation`. Require the whole current AI flight and an unaddressed or flight call. Reuse `valid_formation` and the manager's existing immediate request path, including controller admission, native transport failure and shared preset state. Allow one send attempt per exchange to bound crew-poll work. Return `requested` and a reason when declined. Keep the existing queued setter and getters for rule authors.
- Lua decodes the formation slot into shape and optional spacing. The action checks recipients before preset validity. No recipients yields silence, a numbered or partially received call yields the whole-flight prompt, malformed input yields clarification, and an unavailable request yields the existing “unable” line. Retain the requested-formation readback, including explicit spacing.
- Expected refusals are completed calls with `ok = true` and a false `queued` or `requested` field. The checked action wrapper retains its behavior for invalid Lua invocations. The two handlers own the wording for expected outcomes.

## Delivery and state

- Bind the capabilities only to the current radio rule dispatch. Immediate custom triggers compose within that exchange. Clear the scope in `finally` and omit the capability from delayed delivery and standalone triggers. Keep Python callbacks and the destination private to the runtime.
- Merge accepted radio-action recipients into the reply audience. Track these separately from flight-order recipients passed to contact-order supersession. An addressed formation refusal may answer. A declined channel request contributes no recipients.
- On successful dispatch, attach the staged retune to the ordinary reply exchange. Use its existing `on_sent` callback so each accepting sender changes after their successful transmission on the old frequency. Keep scheduler and worker checks for expiry, newer exchanges, mission and member identity, and current frequency. A rule error discards its pending retune and replies. Keep RA-2 number-only follow-up replies and explicit destination check-in.

## Verification

Run the shipped formation and RA-2 HTTP loopback regressions, including malformed presets, numbered calls, partial reception and failed native transport. Exercise edited handlers that decline action and differently named custom rules that request both actions and supply their own readbacks. Check that unavailable, failed and out-of-scope exchanges cannot retune. Cover delayed scope isolation and document both actions in the Lua API. Run changed-file and full body-layer checks, shipped Lua checks and the command-map check.

## Decisions Requiring User Input

**Answered.**

- **U1 Answered.** The user confirmed that the channel acknowledgement belongs in the Lua handler. Python sends the Lua readback on the old frequency and coordinates the retune.

Next action is implementation.
