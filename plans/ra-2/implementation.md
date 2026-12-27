# RA-2 — Implementation

Combined implementation status at `5e243f540887ba591a5ebe12b54db67d9f2624b6`. **E1–E4 implemented and reviewed.**

- **E1 and E3.** Radio recognition accepts a spoken or numeric flight address, explicit “Flight” broadcasts, and bare “Flight” check-in. Unaddressed radio commands still use the existing broadcast behavior. A named command reaches the intersection of its addressee, the tuned audience and the current roster. Check-in yields ordered number-only replies and takes no flight action.
- **E2 and U1.** Reply turns use the live roster and readiness. The first transmission gives the full readback. The next replies wait for playback to end before the configured gap. If 2 misses their turn, 3 gives the full readback, 4 gives their number, and ready late 2 confirms last. See `reply-runtime-review.md`.
- **E4 and U2.** Mission-authored Mi-24P presets resolve to Hz. A wingman transmits the acknowledgment on the old frequency before retuning. Destination check-in requires a player call. Missing presets or failed acknowledgments leave the wingman on their current frequency. See `preset-consumer-review.md` and `channel-review.md`.
- The shipped Lua rules and recognition fixture are synchronized. The updated command map passes its manifest check. Format, lint, types and targeted tests passed for the touched subprojects. The integrated performance and security verdict is in `risk-review.md`.

Next action is independent DoD verification.
