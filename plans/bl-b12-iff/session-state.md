# BL-B12 IFF — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume feature/bl-b12-iff`)

Branch: `feature/bl-b12-iff` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b12-iff` · tip: see `git log -1` (this commit) · base `main` at `60258d88`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done, **awaiting user answers** (U1–U10, map question) and diagram review | explore-notes.md, alignment.md (goal check + plan check), plan.md, `body-layer/ROADMAP/BL-B163.md` |
| 2 Implement/Debug + review | not started | — |
| 3 Perf + security | not started | — |
| 4 DoD + merge | not started | — |

## Next action
Record the user's answers to U1–U10 (and the "which map" question) at the top of plan.md's
"Decisions Requiring User Input" as `**Answered <date> (user, verbatim):**`; amend the plan; re-run
the Plan Aligner per-amendment check (append to alignment.md). Then segment 2: Implementer on the
stages the user picks (U9 recommends 1, 2, 3, 5, 6 first).

## User decisions this session
- U1–U10 + map answered 2026-12-16, verbatim in `plan.md` "Decisions" and `explore-notes.md` round 5.
  U1 rejected anchors: **player defines frontline (polyline) and/or areas (polygons / grid squares)**.
  U2 Stage 4 dropped. U6 wording *"update, <what> <where> is <IFF>"*. U8: say "suspected friendly".
- **In progress: explore round 6 — methods of defining areas** (user asked to continue exploring).
  Plan amendment waits for it.

## Open questions for the user
- U1–U10 in `plan.md`; "which map" in `alignment.md` Plan check.

## Things a resuming session would otherwise get wrong
- **No model override was asked**; Architect/Plan Aligner ran on the session model (Opus), stronger than their files' sonnet.
- The plan's area picture is **anchors** (nearest-anchor partition), not polygons — a deliberate choice (U1), so text answers can correct it.
- Attack-task enemy anchors use the **waypoint** position, or the target's own position only when the target is **static** (`briefing_facts._target_place_name`'s no-omniscience rule). Never a mobile target's position.
- `CrewConsole._resolve_follow_target` says "delete, do not extend" — Stage 8 **calls** it, adds nothing to it.
- Weapon fire **is** perceived (`Percept.targets_ownship`, `firing_visible`) — the goal check's original "nothing detects weapon fire" was withdrawn.
- `threat.envelope_for` already gives reach; existing danger calls may already speak entering reach — check before Stage 7 adds anything spoken (Q4: enemy↔hostile transitions silent).
