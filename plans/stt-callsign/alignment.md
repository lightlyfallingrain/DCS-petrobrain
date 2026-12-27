# STT callsign goal alignment

## Goal check

Goal Aligner reviewed `516d0aafb39461d2f75abc5ea32b914c1cd9d61a`. Verdict **ALIGNED**.

In the single-player DCS World add-on, the player can use briefing callsigns in speech templates and address the simulated Petrobrain flight by its fixed callsign.

- **E1** A `callsign` slot recognizes a two- or three-digit Soviet callsign spoken digit by digit, a NATO name with separate flight and member numbers, and a simple flight index. Digit text and spoken digits preserve the same identity. For example, “Colt four one” and “Colt four two” identify different members of Colt four.
- **E2 / U1 answered** “Dragonfly one” addresses the whole Petrobrain flight. “Dragonfly one two” addresses wingman 2. The fixed callsign works without briefing data. Both addresses use the existing roster and tuned-frequency gates.
- **E3** Preserve accepted RA-2 behavior for bare commands, flight indices, “flight,” and tuned-frequency membership. Briefing callsigns are recognized in templates. Dispatch requires an authoritative recipient mapping. An unresolved address must not become an unaddressed command.

E1 and E2 come from the request and U1 confirmation. E3 follows the accepted RA-2 behavior. `audio-adapter/src/command_matcher.py` recognizes an index or “flight” before matching a command. `body-layer/src/wingbrain/radio_client.py` dispatches by index or flight. `mission-interpreter/src/schema/briefing_facts.py` provides mission callsign labels. Routing those labels is deferred where recipient identity is unavailable. Neither digits in a Soviet callsign nor a member suffix on another NATO flight establish eligibility to receive a Petrobrain command.

Next action is architecture for the confirmed Dragonfly behavior and briefing-backed recognition.
