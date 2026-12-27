# RA-2 — Reply scheduler review

- Reviewer checked `5ee871da2d77902d93e59f6e14c5b8870aceaff9`. Verdict **APPROVED** for the scheduler core.
- The deadline regression is resolved. With 2 busy at t=2.99 and all members ready at t=3.1, the 3 s timeout advances the exchange to 3's full readback, followed by 4 and late 2. A ready wingman first reached after a late poll can still reply immediately.
- Nine focused tests, Ruff lint and format, strict mypy, and the full batch diff whitespace check passed independently. Tests cover normal order, playback-relative gap, transport failure, suppression for a missed transmission, number-only check-in and bounded supersession.
- The API provides a reply identity and separates transmission from playback completion. During integration, carry correlation, member identity and transport outcome through the caller. Verify the deadline for a committed send accounts for its bounded network delivery time before releasing another reply.
- Next action is to harvest the batch and wire the scheduler to the runtime.
