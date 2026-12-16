# BL-B12 IFF — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume feature/bl-b12-iff`)

Branch: `feature/bl-b12-iff` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b12-iff` · tip: see `git log -1` (this commit) · base `main` at `60258d88`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | plan **Amendment 1** done, plan check ALIGNED; **awaiting U11–U15** | explore-notes.md (rounds 1–8), alignment.md (goal check + 2 plan checks), plan.md, `body-layer/ROADMAP/BL-B163.md` |
| 2 Implement/Debug + review | not started | — |
| 3 Perf + security | not started | — |
| 4 DoD + merge | not started | — |

## Next action
Record answers to U11–U15 in plan.md (`**Answered <date> (user, verbatim):**` under "Open
(Amendment 1)"), amend, append a per-amendment plan check. Then segment 2: Implementer, first
batch Stages **1, 2, 4, 5, 6** (U9), starting with Stage 1 (MI questions box + Send).

## User decisions this session
- U1–U10 + map answered 2026-12-16 (verbatim in plan.md). U1 rejected inferred anchors: the
  **player defines** the frontline and areas. U2 briefing text = player's job. U6 *"update, <what>
  <where> is <IFF>"*. U8 say "suspected friendly". Map = chart viewer.
- Explore rounds 6–8 (verbatim in explore-notes.md): snail/MGRS per page grid setting; known enemy
  location ≠ enemy area; no inference between areas; fixed boxes + model-read free-text box; Send
  on the ground; console retired, ownship/summary questions and "questions waiting" line dropped;
  drawn colours/lines become page rows; ready line when page is up.

## Open questions for the user
- U11 box syntax · U12 hot/air starts · U13 free-text applied directly? · U14 known-enemy point = 1 km circle · U15 overlaps.

## Things a resuming session would otherwise get wrong
- No model override was asked; roles ran on the session model (Opus).
- The first plan's **anchor inference is rejected** (commit `1c5f144f` has it); do not revive it.
- Page input reuses the **`edits` doc store** (`/missions/{key}/edits/<doc>`, revisioned) — add an `areas` doc, not a new mechanism.
- `CrewConsole._resolve_follow_target` says "delete, do not extend" — Stage 8 **calls** it.
- Weapon fire **is** perceived (`Percept.targets_ownship`, `firing_visible`).
- Hot/air starts get **no full MI run** today (`briefing.py`: `run_full = cold and not state.adopted`) — U12.
- `--no-questions` is used by `run-scripts/run-mission-interpreter.sh` **and** `launcher/src/launcher/services.py`.
- Diagram review page (throwaway): https://claude.ai/artifact/M6LhxeFVHu5PnaA1e3ASZP
