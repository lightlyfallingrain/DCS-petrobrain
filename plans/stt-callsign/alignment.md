# STT callsign goal alignment

## Goal check

Goal Aligner reviewed `67e54cb0610c21f3ec0a1d48c3c000d5a6945fa0`. Verdict **ALIGNED**.

In the single-player DCS World add-on, the player should be able to address an aircraft using the callsign they were briefed on or the familiar flight index.

- **E1** A speech template with a `callsign` slot recognizes a two- or three-digit Soviet callsign spoken digit by digit, a NATO name with separate flight and member numbers, and a simple flight index. Digit text and spoken digits should preserve the same identity. For example, “Colt four one” and “Colt four two” address different members of Colt four.
- **E2** Mission callsigns come from briefing data. “Dragonfly one” is Petrobrain’s fixed flight callsign and remains recognized without briefing data. The ordinary NATO member convention implies “Dragonfly one two” is member two.
- **E3** Preserve existing RA-2 behavior for bare commands, flight indices, “flight,” and tuned-frequency membership. A callsign for which there is no unique eligible recipient must not turn into a broadcast or reach a similarly named flight.

E1 and E2 come from the request. E3 follows the accepted RA-2 behavior and makes addressed commands observable. `audio-adapter/src/command_matcher.py` currently recognizes an index or “flight” before matching a command. `body-layer/src/wingbrain/radio_client.py` dispatches by that index or flight. `mission-interpreter/src/schema/briefing_facts.py` exposes callsign display values, which establish labels but do not by themselves establish member identity. In particular, a Soviet callsign such as 62 must not be interpreted as a NATO suffix or a flight index.

Treat “Dragonfly one” as the fixed address for Petrobrain’s player flight, per the request’s wording. Apply full callsign addressing within the currently supported simulated recipients. Recognition of other briefing callsigns in a slot does not imply new controllable flights, new radio procedures, or readback changes. These are scope inferences.

Next action is architecture. Identify the authoritative mission callsign-to-member mapping and verify that compact digit transcripts cannot silently resolve a mission callsign to a different flight-index recipient.
