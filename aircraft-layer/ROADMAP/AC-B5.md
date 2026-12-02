# AC-B5 — A probe Hook left deployed taxes every sortie — REJECTED

REJECTED by user 2026-10-11. Deleting probe hooks is user's responsibility. Not worth the effort.

- [x] **AC-B5 — A probe Hook left deployed taxes every sortie and contaminates the measurements the
  sortie was flown to take.** #status/done Found 2026-10-08, by the user, after three hypotheses had been tested
  against it:

  > *"I think the 5s interval micro stutter may have been caused by
  > petrobrain-unit-id-join-probe-hook.lua that I had forgotten to remove. Now that I removed it, no
  > stutter."*

  `dcs-export/` holds roughly a dozen `*probe*.lua` Hook scripts and `Export.probe-*.lua` variants
  alongside the four shipped scripts. Nothing distinguishes a probe from a shipped script once it is
  in `Saved Games/DCS/Scripts/Hooks/`, nothing removes one when its probe is finished, and a probe is
  by nature heavier than production code — this one does a full unit enumeration plus `getObjectID`
  per unit every second.

  **The cost is not just the frame time.** The leftover probe was a confounder in a sortie flown
  specifically to measure the LOS Hook's cost under a tripled candidate population. Three hypotheses
  (reconnect-path stall, LOS poll cost, LOS poll cadence) were raised and refuted against log
  evidence, all while the real cause sat in the Hooks directory. See [[BL-B42]]'s stutter section for
  that record. The reasoning error was assuming the *deployed* set equals the *shipped* set.

  Worth having, roughly in value order:

  - A documented teardown step in `WORKFLOW.md`, paired with each probe's deploy step — a probe's
    deploy instructions are incomplete without its removal.
  - A way to enumerate what is actually deployed, so a sortie can record it alongside the data. A
    sortie log that cannot say which Hooks were loaded cannot be trusted for timing.
  - Consider having probe Hooks announce themselves loudly at `onSimulationStart` (a distinctive
    `log` line), so a `dcs.log` grep answers "what else was running" without filesystem access to
    the DCS box.

  Related: this is the second gap found in the same area — `WORKFLOW.md` has no deploy section for
  `petrobrain-line-of-sight-hook.lua` at all, which is its own item.

## Cleanup 2026-12-02

**Rejected.** The user rejected this on 2026-10-11 (header above); the status tag was never changed.

Roadmap/backlog cleanup the user queued 2026-11-29 (*"Done already, mark done"*; *"if it's clear it's no longer valid, mark rejected"*), checked against the code and git history on `main` at `7ae268ba`.
