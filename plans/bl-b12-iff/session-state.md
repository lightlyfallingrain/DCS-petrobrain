# BL-B12 IFF — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume feature/bl-b12-iff`)

Branch: `feature/bl-b12-iff` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b12-iff` · tip: see `git log -1` (this commit) · base `main` at `60258d88`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | **done** — Amendments 1–2, plan check ALIGNED, all U answered; boundary reached, awaiting go for segment 2 | explore-notes.md (rounds 1–8), alignment.md (goal check + 2 plan checks), plan.md, `body-layer/ROADMAP/BL-B163.md` |
| 2 Implement/Debug + review | **done** — first batch Stages 1, 2, 4, 5, 6 built; review round 2 APPROVED (self-review); boundary reached, awaiting go for segment 3 | implementation.md, review.md, BL-B164 filed |
| 3 Perf + security | not started | — |
| 4 DoD + merge | not started | — |

## Next action
Segment 3 for the first batch (Stages 1, 2, 4, 5, 6): read `.claude/agents/performance-reviewer.md`
→ `performance.md` (watch: `evaluate_iff` runs every poll over all contacts; `border_distance_m`
probes area_at per segment — only on moving-armour and at report time), then
`.claude/agents/security.md` Mode 2 → `security.md` (new LAN endpoints: `PUT edits/areas`,
`POST airborne`, `POST draw-areas`; parsing of untrusted boxes; MI reads the stored `.miz` on Send).
Then segment 4 (DoD + merge), OR the user may choose to build the second batch (Stages 3, 7, 8, 9)
first — ask.

MI wire shape body-layer reads: `edits.picture = {"frontlines":[{"points":[[x,z],…],
"friendly_side":"left|right|null","text"}], "areas":[{"kind":"friendly|enemy|known_enemy|neutral",
"outline":[[x,z],…],"text"}]}` (`schema/area_picture.picture_to_json`). left/right = relative to
the line's start→end direction, DCS x north, z east.

Worktree has no venvs: run tools from the root's `<subproject>/.venv/bin/…` with cwd in the worktree subproject.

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
