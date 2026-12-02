# X-T6 — Crossings are announced for contacts he cannot see

- [x] **Crossings are announced for contacts he cannot see.** #status/done *"Crossings say which way -> yes, but
  also says it for contacts outside FOV also contacts masked by cockpit."* This is a
  **no-omniscience violation**, the project's core invariant, not a wording bug: the direction-of-
  crossing callout fires off belief state without re-checking that the contact is currently visible
  (in FOV and not cockpit-masked). Highest priority of the four. **Fix merged (`fix/sortie-2026-
  09-26`, Fix A) — an observability gate with a grace window, DoD PASSED on fixtures/console.
  Awaiting the sortie that clears it**, tracked on `body-layer/ROADMAP.md`'s live-acceptance-debt
  list; leave this checkbox open until that flight confirms it.

## Cleanup 2026-12-02

**Done.** `8f682f15` (observability gate, `CALLOUT_OBSERVABILITY_GRACE_S` in `body-layer/src/belief/contacts.py`); the same fix as BL-W6, accepted in the 2026-11-15 testing-debt cleanup.

Roadmap/backlog cleanup the user queued 2026-11-29 (*"Done already, mark done"*; *"if it's clear it's no longer valid, mark rejected"*), checked against the code and git history on `main` at `7ae268ba`.
