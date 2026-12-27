# RA-2 — Goal alignment

## Goal check

Goal Aligner reviewed `c777d3e86bed6c9dafa9c7309eef43cd38a6e3e1`. Verdict **ALIGNED**.

The player can direct the intended wingmen and hear who received a command without repeated full readbacks. The flight stays reachable through the player's simulated radio procedure as members change frequencies.

1. **E1.** “Two, heading 320” reaches only wingman 2 if tuned to the transmitting frequency. “Flight, speed 100” reaches the tuned flight members, each still carrying out the command they receive. Named calls and replies use numbers in the flight.
2. **E2.** Flight replies proceed in number order with the configured gap. The first actual reply gives the full readback. Later confirmations give only the number. Silence advances the turn after a tunable timeout. Under U1, if 2 misses their turn, 3 gives the full readback, 4 gives their number, and a ready late 2 says “two” at the end.
3. **E3.** A bare “Flight” checks in with each responding member giving only their number.
4. **E4.** Only a received player command changes a wingman's channel. Under U2, the wingman acknowledges on the old channel before switching. The player can request a check-in on the destination channel.

E1–E4 follow the RA-2 roadmap, including the accepted U1/U2 decisions in `explore.md`. RA-1's configured starting frequency supersedes the older concept's channel-zero startup. Preserve the existing meaning of unaddressed WB-4 commands unless the owner chooses explicit addressing as a requirement. Keep later belief transfer in WB-12.

The design should establish how a spoken preset resolves to a frequency with the supported aircraft, and bound a delayed reply to its own exchange so it cannot sound like acknowledgment of a newer call. These are design checks. Escalate if available preset evidence cannot support the spoken channel command or if overlapping replies force a consequential change to E2 or E4.

Next action is architecture against E1–E4.
