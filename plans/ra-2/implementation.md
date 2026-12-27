# RA-2 — Implementation

Implementer worked from `396c28d5686de5ad04e711c943ee21a054ae615c`. **Stage 1 implemented and verified.**

- **E1 and E3.** Radio recognition accepts a spoken or numeric flight address, explicit “Flight” broadcasts, and bare “Flight” check-in. Unaddressed radio commands still use the existing broadcast behavior. A named command reaches the intersection of its addressee, the tuned audience and the current roster. Check-in yields ordered number-only replies and takes no flight action.
- **E2 and U1.** Immediate readbacks are ordered by number. Timing, skip and late-confirmation behavior are deferred to stage 2.
- **E4 and U2.** Old-channel acknowledgment and retuning are deferred to stage 3.
- Verification passed format, lint, mypy and fast suites for audio-adapter (1,001 passed, two skipped) and body-layer (3,685 passed, six deselected, four expected failures). Final focused audio recognition tests passed (37), as did focused body radio and rules tests (52) and the existing radio service suite (four).
- The rule checker accepted all 12 Lua files and regenerated the shipped adapter fixture. The shipped radio prompt is 193 ASCII bytes, below the 220-token budget even at one token per byte. Refresh the pilot command map for RA-2 at integration.

Next action is independent stage 1 review.
