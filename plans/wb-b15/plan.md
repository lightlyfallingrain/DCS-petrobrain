# WB-B15 standalone mark sharing

Architect · 25fd3b2d · READY

Share a standalone mission mark by number from Petrovich on the selected radio channel. Preserve the two exchanges and sparse wingman state in the alignment verdict.

## Design

- Add an always-available ICS Lua rule with separate patterns for `send mark <index:quantity> to flight` and `send mark <index:quantity> to <recipient:callsign>`. A typed action reads the current mission mark through the existing mark lookup in body.py, enforces the existing 1–9999 index range, and checks that there is a current theatre and addressed wingman. On successful acceptance the rule says “Copy.” on ICS. Missing marks, unresolved addresses and disabled radio produce a refusal. The mark need not have ground height or refer to a contact.
- Use current Wingbrain numbers for `flight` and individual numeric indices. Resolve a named member by matching its flight prefix against the current mission's own callsign in the briefing facts, then use its member digit. With no named own callsign, support the existing Dragonfly One address convention, using Dragonfly One One for Petrovich. Refuse an unrelated flight or inactive member. Use the existing numbered callsigns for generic “flight, one” and its replies. Speak the actual named callsign with individual digits for a named exchange.
- Convert DCS x/z with dcs_coords to a depth-three snail reference, matching the examples. Speak its square with the existing IRSA vocabulary and its digits separately. Carry the full compact grid reference, including its zone/band, in the structured message so the same cell is unambiguous. Store the communicated cell rather than hidden source coordinates or altitude.
- Stage the call on ICS acceptance and send through the bounded RadioWorker after the Copy acknowledgement. For voiced dispatch, correlate the existing playback completion event and drop interrupted or expired unstarted calls. For unvoiced console dispatch, queue it after the Copy output. Use a distinct typed mark message with index, snail reference and explicit numeric or flight addressee. The radio service already carries opaque data, supplies cockpit frequency and reports which listeners were tuned. Reuse its endpoints. At decode, validate the closed payload and intersect the current heard recipients with the address. Scope admission to locally authored, current mission/epoch traffic via the radio correlation and matching pending payload. Bind to the intended wingman instances so a replacement at a reused index cannot gain a stale mark.
- Give each Wingbrain a sparse dictionary keyed by mark number. Ingest only decoded, addressed receptions and replace the dictionary value when a number is sent again. Use the existing WB-12 pattern for bounded waits on Petrovich's radio playback, then WingmanReplies for ordered, tuned, identity-checked acknowledgements. The first responding recipient supplies its callsign, mark and grid; later flight respondents supply their callsigns only. No reply is produced for unreceived data or unsuccessful radio playback. Clear pending state on mission/epoch changes; a new Wingbrain owns a new dictionary.

## Implementation and verification

Implement the ICS action and composition/codec, then wire worker/receipt, per-member storage and playback-driven replies. Keep crew behavior in body-layer. Existing radio routing and audio-adapter slot types suffice without modifying their code. Document the command in the shipped rule reference and refresh the command map.

Exercise the two exact exchanges through shipped rules, a loopback radio service and deterministic playback/clock fixtures. Cover sparse numbers and replacement, valid named versus unrelated recipients, missing mark, unavailable channel, off-frequency members, malformed packets, failed playback, and mission/member replacement. Verify adapter grammar acceptance, command map, body-layer checks and full suite. Live flight is not required for DoD.

## Decisions Requiring User Input

**Answered** — none. Reuse existing radio conventions and depth-three references. Next action is implementation.
