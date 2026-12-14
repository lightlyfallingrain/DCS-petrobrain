# Petrobrain — shared instructions for OpenCode agents

Petrobrain is a hobby add-on for the DCS World flight-simulation **video game**
(single-player). Weapons and targets named in this repo are simulated game
systems; nothing here controls real hardware.

This OpenCode setup is lightweight on purpose. **Where this file and
`AGENTS.md` / `CLAUDE.md` disagree about *workflow* (roles, worktrees, hooks,
auto-advance, autonomy), this file wins.** Facts from those files (invariants,
commands, layout) still apply. Claude Code retains its own setup; you are not
Claude Code and must not follow its orchestration rules.

## Architecture in one paragraph

Three layers: (1) DCS World Model — persistent geographic knowledge of a
theatre, built offline; (2) Mission Interpreter — offline understanding of one
mission; (3) Petrobrain Runtime — low-latency crew cognition. Petrovich (the
simulated copilot) owns contact detection/identification and helps the pilot
(the player) evade threats and align for attack runs. The pilot owns flying,
navigation, and weapon deployment.

## Invariants — never break these

- **Code owns truth; models own interpretation/language.** Never make
  Petrovich omniscient: his knowledge is only what he could perceive.
- DCS data is authoritative about the simulated world; external GIS/OSM/DEM
  augments, never overrides. Never write to the DCS installation — extraction
  is read-only.
- Preserve provenance/confidence on anything derived from mixed sources.
  Never commit data under `world-model/data/` (gitignored).
- **Sane values, always:** every action emits only physically plausible values
  for the Mi-24P in DCS. No unbounded ratios, no raw `error/dt`, no NaN/inf
  passed downstream. Aircraft limits/controllability rank above any
  protective need. Check every float parsed from outside the process with
  `math.isfinite()` and route bad values to the "unavailable" path, with a
  `nan`/`inf` test.
- **Behaviour-affecting constants are tunable (body-layer only):** a constant
  that changes what Petrovich sees/says/does/waits must go through
  `body-layer/src/tuning.py` (`tuning.real/whole/...` with `lo`/`hi` and a
  `#:` comment) and be regenerated into `config/defaults.toml`; verify the
  rendered file, not just the comment. Outside body-layer, declare normally
  and note it would want the mechanism — do not invent a second one.
- Subprojects are independent (own `.venv`). Only named exceptions import
  in-process: body-layer ↔ world-model `query`, and `dcs-coords/`. Otherwise
  boundaries are HTTP/JSON. Do not add new cross-boundary imports.
- No secrets, credentials, personal data, or LAN addresses in tracked files
  (public repo). Addresses live only in gitignored `run-scripts/petrobrain.env`.

## Working in this repo

- Tools are per-subproject: `<subproject>/.venv/bin/{ruff,mypy,pytest}` —
  never assume they are on `PATH`. Run mypy **from inside** the subproject
  (e.g. `cd body-layer && .venv/bin/mypy src`); running it from the root
  silently drops strict config.
- Read the touched subproject's `CLAUDE.md` "Commands" section for its exact
  check commands. Run them after changes, and only that subproject's unless
  the plan says otherwise.
- Read any `ROADMAP/` entry and `plans/<feature>/plan.md` named in your task.
  `<subproject>/ROADMAP.md` is a pointer file — entries live in `ROADMAP/`.
- Follow surrounding code style; reuse existing helpers/patterns instead of
  inventing parallel ones.

## Stop and ask — hard rule

Stop, change nothing further, state the problem in 2–3 sentences, and wait
for the user when any of these occur. Never silently work around them:

- plan and code contradict each other, or the plan is missing/ambiguous on
  something you must decide;
- you need a design/architecture choice the plan does not settle;
- a new dependency, a much larger/smaller change than planned, or existing
  tests that must be rewritten rather than extended;
- wrong branch, detached HEAD, or a dirty tree with changes you did not make;
- a check fails for a reason you cannot explain from the plan and code.

## Branch and commit rules

- Work **only on a branch** — never commit on `main`, never on detached HEAD.
- The handoff (user or `/implement`) names the branch. Verify before editing:
  `git branch --show-current`, `git status --short`, `git rev-parse HEAD`.
  Mismatch, `main`, or unexplained dirt → stop and ask.
- Create a branch yourself (`feature/<plan-slug>`) **only** if the handoff
  explicitly says "create branch".
- Commit your own work in small logical commits, only after checks pass,
  staging only this task's files. Report commit SHAs. **Never** push, merge,
  rebase, stash, or rewrite history that is not yours.
