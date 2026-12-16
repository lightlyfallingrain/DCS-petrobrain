# BL-B12 second batch — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume feature/bl-b12-iff`)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Branch: `feature/bl-b12-iff` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b12-iff` · tip: see
`git log -1` · base `main` at `de443593` (first batch merged as `84456a1c`).

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | **done for Amendment 3** — diagrams approved, U16/U17 answered, plan check + whole-plan check ALIGNED after two plan fixes | explore-notes.md rounds 9–11, plan.md "Amendment 3" (+ "Plan check fixes"), alignment.md, BL-B165 filed, BL-B163 noted |
| 2 Implement + review | Stages 7, 9, 8, 3 and **10, 11, 12** (+ plan check fixes, two MI items) done; review round 8 APPROVED | implementation.md ("Amendment 3"), review.md (round 8) |
| 3 Perf + security | **done** over Stages 3/7/8/9/10/11/12 (one batch): perf APPROVED — MONITOR, security APPROVED, no change requests | performance.md ("re-run with Amendment 3"), security-review.md ("re-run with Amendment 3") |
| 4 DoD + merge | not started | dod-check.md (append), test card, roadmap |

## Next action
Segment 3 boundary reached — wait for the user's go. Then segment 4: **DoD** → append to
`dod-check.md` (full suite `fast-tests.sh --full` for body-layer and mission-interpreter, notes
harvest, roadmap entry with the next-milestone line, test card naming `main`), delete this file in
the DoD commit, then `/merge` via a disposable worktree.

## User decisions this session
- 2026-12-16, *"Go ahead"* — second batch (Stages 3, 7, 8, 9) before flying.
- 2026-12-16, rounds 9–11 (verbatim in explore-notes.md): every IFF verdict perceived (look by eyes
  or optics), hostile = firing at us / at friendlies (only "at us" observable), never spoken (firing
  report only), sticks and goes to mission memory as hostile; built on this branch.

- 2026-12-16, *"continue as recommended"* — diagrams approved; U16 keep the contradiction line;
  U17 pilot wins, hostile underneath; contradiction wording stands; security low finding accepted (A).
  The two small MI items had no recommendation; main loop chose **fix on this branch** in segment 2
  (local, reversible): no "✓ read as" for a box `parse_box` refused (> 4000 chars); a model timeout
  says it timed out, not "the model is not running".

## Open questions for the user
- None.

## Things a resuming session would otherwise get wrong
- Free-text reference check: match with optional spaces between characters against the
  **unsquashed** note; squashing the whole note glued words and refused real references.
- Hostile is a flag, not a verdict: the update key stays `(verdict, strength)` (Q4).
- "Firing at friendlies" is not observable: the collector resolves a shot's target only as
  ownship-or-not (`perception/emitters.py`).
- Worktree has no `.venv`: run body-layer/MI Python with the root's
  `/Users/sg/Code/DCS-petrobrain/<subproject>/.venv/bin/python` and `PYTHONPATH` from the
  subproject's `pyproject.toml`.
- Perf residual (MONITOR, not a change request): `evaluate_iff`'s group straddle check is k² per
  group; fix = sides once per group id. Recorded in performance.md and perf agent memory.
- After DoD: run `/command-map` (voice vocabulary gained `set_identification`) and `/graph-refresh`
  only if they spawn no agents in this mode; otherwise tell the user.
- Root is the user's, detached at `b21b533f`; merge via a disposable worktree as in the first batch.
