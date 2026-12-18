---
name: opencode-handoff
description: Reshape an approved plan's stage into self-contained work packets that OpenCode (cloud model or a small local model) can implement, then check each packet's result when it comes back. Use when the user wants implementation offloaded to OpenCode to save Claude tokens.
type: user-invocable
---

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game. Everything below is about simulated game code.

```
/opencode-handoff <feature> [stage]          # split: write packets for one stage
/opencode-handoff intake <feature> <packet>  # check: verify what OpenCode committed for one packet
```

## What this replaces, and what it does not

OpenCode (`.opencode/`, read its `README.md`) has two agents: `implementer` (`/implement <plan>
[stage] <branch>`: verify branch, edit, run checks, commit, report; never push/merge, never edits
`.claude/` or `.opencode/`) and `reviewer` (`/review <plan> <base>`: read-only verdict). It has no
hooks, skills, worktree protocol or project memory, and its local model is small.

**This skill substitutes OpenCode for the Implementer role only** — a named departure from
`AGENTS.md`'s role sequences, made to save tokens. Everything else stays Claude's: Explore, Goal
Aligner, Architect, Goal Aligner (plan check) before; **Reviewer per stage, combined Performance & Security per batch, DoD, merge,
roadmap edits** after. OpenCode's own `/review` is an optional cheap pre-check, never the gate.

**The packet is the plan, as far as OpenCode knows.** `/implement` takes a plan path; we hand it a
packet path. The packet must be complete without the parent `plan.md`, because reading a 500–1300
line plan full of rationale is exactly what a small model does badly.

## When not to use it

Say so and do it the normal way when:
- the stage is small (≲ 60 changed lines): writing the packet costs about as much as the code;
- the stage is mostly tier K (below) — nothing worth handing over;
- the plan has open decisions, or Goal Aligner (plan check) has not passed — fix the plan first.

Token honesty: Claude still pays to read the plan and the code at every anchor (needed to write a
correct packet) plus a light intake per packet. Savings come from not paying for the edit/test/fix
loop. Expect it to pay on medium-to-large stages with many mechanical parts.

## Tiers — which model does a packet go to

| tier | goes to | fits when |
|---|---|---|
| **L** | local model (`ollama/inkling-2-mini`) — fallback only, when cloud is unavailable | fully specified, mechanical: ≤ 2 files changed (one src + its test), ≤ ~120 added lines, ≤ 6 steps, current code quoted in the packet, every literal/signature/test value given |
| **C** | cloud model in OpenCode | ≤ 4 files, ≤ ~300 lines; needs reading a module, following a pattern across a few call sites, or fixing its own check failures with some judgement. Still zero open decisions |
| **K** | keep in Claude | any open decision; aircraft-control law / anything under "Sane values, always"; threading/async/timing; DCS Lua/Export code (cannot be run on the Mac); a new cross-subproject seam; a behaviour constant whose bounds the plan does not state; a refactor spanning > 4 files; anything whose correctness needs flight knowledge |

Limits are a **first cut** (2026-12-12), not a measurement. The index records each packet's
outcome; revise these numbers from those outcomes, not from impressions.

**Packet depth follows the tier — this is where the tokens are.** Trial 1 (RC-3 MGRS grid rebuild,
`trial/opencode-mgrs-grid`, 2026-12-12): four packets written at L depth (formulas, literals, test
values) came to ~370 lines for ~420 lines of code, and a cloud model built all four clean first
time. At that depth Claude has nearly written the code. So:
- **L packet** — full depth: formulas, literals, test values, quoted current code. Pays only when
  the local model is the point (free, private, offline).
- **C packet** — **≤ ~80 lines**: goal, why, file allowlist, *the existing file to copy the
  pattern from*, the decided values the spec leaves open (sizes, names, strings, conventions such
  as the rotation frame), named tests with their key assertions, checks, do-not, stop-if.
  No formulas the pattern file already shows.
- **Cloud is the default** (user, 2026-12-12, after trial 2: *"Inkling is very, very, very slow.
  Will use cloud models by default, inkling only if cloud models not available."*). Write every
  packet at C depth unless the user says cloud is unavailable. Inkling built trial G-P1 correctly
  from the L packet, so L depth works; it is a fallback, not a plan. When cloud is out and the
  stage is small, weigh writing L packets against Claude just building it.

## Split: `/opencode-handoff <feature> [stage]`

1. **Preconditions.** `plans/<feature>/plan.md` exists; `alignment.md` shows Goal Aligner (plan check) passed (or
   the work has no behavioural content). The feature worktree and branch exist (`git worktree
   list`); if not, `/new-feature` first. Run `.claude/scripts/worktree-venv.sh --status` in it and
   link any missing venv for the subprojects the stage touches (`worktree-venv.sh <sub>`) — OpenCode
   cannot run checks without one. If `plans/<feature>/handoff/index.md` exists, read it —
   packets may already be written or landed (Session Start's "read the state" rule).
2. **Read the stage in full, then read the code at every place it touches**, in the feature
   worktree at its current tip. Record that tip sha. The plan's line numbers may be stale; the
   packet's must not be.
3. **Cut the stage into packets.** One packet = one behaviour unit with its tests, buildable and
   green on its own, in dependency order. Classify each L/C/K. Prefer more, smaller packets: a small
   model's failure rate rises with steps and files, not with packet count. Typical cuts: pure
   helper + tests → wiring it into the caller → config/tuning entry → docstring/doc corrections.
4. **Close every decision.** Each place the plan says "e.g.", "or", "something like", or leaves a
   name, message string, threshold or test value open: decide it from the plan's own decisions
   (`U<n>`/`D<n>`), or ask the user, or make the packet K. A packet with an open decision is a
   packet the model will improvise on.
5. **Write the packets** to `plans/<feature>/handoff/<stage>-P<n>.md` from the template below, and
   `plans/<feature>/handoff/index.md` (table: packet, tier, title, depends on, status, base sha,
   result sha, outcome). Status: `[ ]` ready · `[~]` handed over · `[x]` landed · `[K]` Claude's.
6. **Cold-read each L packet** before committing: with only this file and the files it lists,
   could a model that has never seen this repo do it with no choices left? Any "the usual way",
   "as elsewhere", "appropriate" → replace with the actual thing.
7. **Commit the packets on the feature branch** in the feature worktree (one commit: `OpenCode
   handoff: <stage> packets (DCS World video game add-on)`). OpenCode reads them from its own
   checkout of that branch, so they must be committed before hand-over.
8. **Hand over to the user** — short, per root `CLAUDE.md` "Talking to the user":
   - the worktree: `cd ../<repo>-<short>` then `opencode` (**never the repo root** — it belongs to
     the user, and OpenCode would commit on whatever the root has checked out);
   - per packet, in order: model to select, and the exact line
     `/implement plans/<feature>/handoff/<stage>-P<n>.md feature/<branch>`;
   - after each packet: come back with `/opencode-handoff intake <feature> <stage>-P<n>`
     (or batch several, then intake each);
   - optional OpenCode pre-check per packet: `/review <packet path> <previous packet's result
     sha>` (the base is the commit before *this* packet, not the stage's start, so the reviewer
     sees one packet's diff);
   - which packets are K and that Claude does those itself (do them now, interleaved in order).

## Packet template

Every heading is mandatory; write "none" rather than dropping one. Keep the whole file ≤ ~250
lines for L, of which the code excerpt is most.

````markdown
<!-- opencode-handoff packet. Source: plans/<feature>/plan.md, stage <stage>, written at <sha>. -->
Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game. This is simulated game code; nothing here touches real hardware.

# <stage>-P<n>: <short imperative title>

Tier: L | C — Branch: `feature/<branch>` — Starts from: `<sha>` (or "after <stage>-P<n-1> lands")
**This file is your whole plan. Do not read `plans/<feature>/plan.md`.**

## Goal
<2–3 sentences in behaviour terms: what is true after this packet that is not true now.>

## Why
<1–2 lines. Small models follow a rule better when they know what it protects.>

## Files you may change
- `<path>` — <what changes>
- `<test path>` — <new tests>
Anything else needs changing → stop and ask.

## Read first
- `<path>`: `<symbol>` — find it with `grep -n "<pattern>" <path>` (was line <n> at <sha>). Read
  only that function / lines <a>–<b>; the file is <N> lines and you do not need the rest.
- <helpers to reuse, by name and location. Never "use the existing helper".>

## Current code
```python
# <path>, lines <a>–<b> at <sha>, verbatim
<excerpt>
```

## Change, step by step
1. <one edit: where (symbol + anchor), what, with the exact signature / literal / string>
2. ...

## Tests to add
- `<test file>::<test_name>` — arrange <…>, act <…>, assert <exact expected value>.
- For any float read from outside the process: a `nan` and an `inf` case that hits the
  unavailable path (shared instructions, "Sane values").

## Checks
Run exactly this from the worktree root; it must end with `ALL CHECKS PASSED`:
```sh
.claude/scripts/subproject-checks.sh <subproject> <changed paths...>
```
(For browser JS — `raster-chart-viewer/static/*.js` — use `--js`, which runs `node --check` on the
changed `.js` files and the `tests/js` suite; add an inline-script check by hand if the packet
edits `index.html`.)
A failure your change explains → fix it. One it does not explain → stop and ask.

## Done when
- [ ] `<grep or test command>` → <expected output>
- [ ] checks pass; `git status --porcelain` empty after commit

## Do not
- <touch file X / rename Y / change behaviour Z / add a dependency / edit docs outside the list>

## Stop and ask if
- <the specific way this packet could turn out not to match the code>

## Commit
One commit, message exactly:
`<subject> (DCS World video game add-on)`
````

## Intake: `/opencode-handoff intake <feature> <packet>`

Mechanical first, reading second; this is a scope check, not the Reviewer.

1. In the feature worktree: `git log --oneline <base>..HEAD` (base from the index). No commit →
   ask the user what OpenCode reported; nothing to check.
2. **Scope:** `git diff --name-only <base>..HEAD` ⊆ the packet's "Files you may change" (+ its own
   index line). Anything outside → finding.
3. **Checks:** `.claude/scripts/subproject-checks.sh <subproject> --verify <changed paths>`. OpenCode
   commits do not pass through Claude's commit-quality-gate hook, so this is the first time Claude's
   gate sees them.
4. **Done-when:** run each line of the packet's list.
5. **Read the diff** against the packet's steps — every step present, nothing extra, no invariant
   from root `CLAUDE.md` broken (omniscience, sane values, tuning constants through `tuning.py`
   with the *rendered* `defaults.toml` checked, no secrets/addresses).
6. **Outcome**, recorded in the index (status, result sha, outcome: `clean` / `fixed-by-claude` /
   `fix-packet` / `taken-back`, one line why), committed on the feature branch:
   - pass → `[x]`; the next packet's base is this HEAD;
   - small defect → fix it directly (cheaper than a round trip) and say so;
   - larger defect → write `<stage>-P<n>-fix1.md` from the template naming exactly what is wrong,
     or take the packet back as K. Two failed rounds on one packet → K, and lower the tier limits.
7. When every packet of the stage is `[x]`: continue the normal sequence — **Reviewer** on the
   stage diff with `plan.md` (not the packets) as the reference, then combined Performance & Security per batch, DoD,
   `/merge` (`AGENTS.md`, Auto-Advance).

## Why each rule is here

- **Packet replaces the plan** — `.opencode/agents/implementer.md` reads "the plan named in your
  task in full"; pointing it at the 1300-line original spends a small model's attention on
  rationale it cannot use.
- **Current code quoted, symbol + grep anchors** — files here reach 8500 lines
  (`body-layer/src/belief/crew_console.py`); a small model navigating one is where wrong-place
  edits come from. Line numbers drift as packets land, symbol names do not.
- **One checks command** — subproject `CLAUDE.md` Commands use bare `ruff`/`pytest`, not on `PATH`,
  and worktrees have no `.venv`; `subproject-checks.sh` resolves both.
- **Exact commit message** — one less free-text choice, and keeps the repo's suffix convention.
- **Intake before trusting** — OpenCode's commits bypass every Claude hook, and its report lives in
  its own chat, not in a file Claude can read (root `CLAUDE.md`: read the state, not the account).
