# WB-11 independent review

- Role: Reviewer. Revision: 8e7576a9d367be6d56c76a8be2ea4ca97c2f8598, implementation through 845e9c05.
- Verdict: APPROVED.
- Decisions: The agreed radius, verdict precedence, cache lifetime and Hook budget remain suitable.

## Evidence

- The receiver and collector now hold the last valid independent reply through subsequent ordinary and malformed optional snapshots. The real HTTP GET regression confirms that the player data advances while the reply retains both original timestamps. The body checks those timestamps against the pending draw and roster epoch.
- The manager regression confirms 21 eligible targets receive requests across two saturated 12-ray batches despite unknown replies. Admission resumes after each observer's last queued candidate while existing cache, pending and global budget gates continue to apply.
- Both production entry points enable the gate. Shared verdicts follow a successful draw and the configured 3D radius. Independent verdicts are scoped by observer and current identities. Deferred release uses the original estimate sample. The Hook preserves prior player fallback and uses validated numeric segment arrays.
- Both production entry points pass the aircraft client through the sightline feed. Its wingman GET and POST pass 0.2 s socket timeouts. Player LOS and the other client calls still pass the configured default. Timeout errors follow the existing degraded-feed path. The client regression checks request methods, URLs, timeouts and exception conversion.
- Independent focused checks passed (19 body tests and 12 aircraft receiver/API tests for the reply retention and fairness fixes, then 63 aircraft-client and sightline manager tests for the timeout change). Full suites are being handled separately. No live simulator observation was made.
- Next: Performance & Security review, then DoD.
