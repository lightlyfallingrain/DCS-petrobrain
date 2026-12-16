# BL-B12 IFF — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume feature/bl-b12-iff`)

Branch: `feature/bl-b12-iff` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b12-iff` · tip: see `git log -1` (this commit) · base `main` at `60258d88`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | **done** — Amendments 1–2, plan check ALIGNED, all U answered; boundary reached, awaiting go for segment 2 | explore-notes.md (rounds 1–8), alignment.md (goal check + 2 plan checks), plan.md, `body-layer/ROADMAP/BL-B163.md` |
| 2 Implement/Debug + review | not started | — |
| 3 Perf + security | not started | — |
| 4 DoD + merge | not started | — |

## Next action
Segment 2: read `.claude/agents/implementer.md` in full, then Implementer on the first batch,
Stages **1, 2, 4, 5, 6** (U9), starting with Stage 1 (MI questions box, entry syntax, Send,
console removal). Reviewer per the segment loop. Write `implementation.md` / `review.md`.

## User decisions this session
- U1–U10 + map answered 2026-12-16 (verbatim in plan.md). U1 rejected inferred anchors: the
  **player defines** the frontline and areas. U2 briefing text = player's job. U6 *"update, <what>
  <where> is <IFF>"*. U8 say "suspected friendly". Map = chart viewer.
- Explore rounds 6–8 (verbatim in explore-notes.md): snail/MGRS per page grid setting; known enemy
  location ≠ enemy area; no inference between areas; fixed boxes + model-read free-text box; Send
  on the ground; console retired, ownship/summary questions and "questions waiting" line dropped;
  drawn colours/lines become page rows; ready line when page is up.

- U11–U15 answered 2026-12-16 (verbatim in plan.md): entry syntax `line(…)`/`polygon(…)`/`area(…)`/bare snail, points = centre points; hot ground start gets full MI run, air start unchanged; U13–U15 as recommended.

- U13 corrected 2026-12-16: free-text result shown on the **brief page only**; the chart viewer is drawn **only by the "Draw on map" button**, never by Send.

## Open questions for the user
- none

## Things a resuming session would otherwise get wrong
- No model override was asked; roles ran on the session model (Opus).
- The first plan's **anchor inference is rejected** (commit `1c5f144f` has it); do not revive it.
- Page input reuses the **`edits` doc store** (`/missions/{key}/edits/<doc>`, revisioned) — add an `areas` doc, not a new mechanism.
- `CrewConsole._resolve_follow_target` says "delete, do not extend" — Stage 8 **calls** it.
- Weapon fire **is** perceived (`Percept.targets_ownship`, `firing_visible`).
- Hot/air starts get **no full MI run** today (`briefing.py`: `run_full = cold and not state.adopted`) — U12.
- `--no-questions` is used by `run-scripts/run-mission-interpreter.sh` **and** `launcher/src/launcher/services.py`.
- Diagram review page (throwaway): https://claude.ai/artifact/M6LhxeFVHu5PnaA1e3ASZP
