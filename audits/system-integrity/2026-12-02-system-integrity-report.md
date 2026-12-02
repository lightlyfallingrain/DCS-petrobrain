# System Integrity Report — 2026-12-02

> **Summary.** Tier 1 (definite problems): **5**. Tier 2 (possible improvements): **9**.
> All five Tier 1 findings from 2026-11-14 are **fixed**, and none of them has come back.
> **Most important:** the session hand-off chain still describes the state before BL-16 merged.
> The always-loaded auto-memory index says *"BL-16 lives on its branch"* and *"BL-16 fixes go to `feature/bl16-lift-vector-law`, not main"*, and the first open User priority tasks are hand-offs whose worktrees no longer exist.
> BL-16 merged on 2026-12-01, so the next mode-1 follow-up fix would be routed to a dead branch.

Audited commit: local `main` at `8316889f`. This audit only diagnoses: nothing in the audited
system was edited.

**Inventory**, enumerated fresh for this run:
- **CLAUDE.md files:** 9 — the root plus 8 subprojects, taken from `git ls-files '*/CLAUDE.md'`. Launcher and raster-chart-viewer are new since the last audit.
- **Role and process docs:** `AGENTS.md`, `docs/AGENT_ROLES.md`, `docs/PROCESS.md` and `docs/BEHAVIOUR_ALIGNMENT.md`.
- **Agents, skills and scripts:** 10 agent roles, 30 skill directories (no loose `.md` skills) and 47 scripts.
- **Hooks:** 25 `settings.json` hook registrations, plus 4 git-hook scripts installed in the root (pre-commit ×3, post-commit ×1).
- **Agent memory:** 1,206 files in `.claude/agent-memory/**`; 306 of them were added since 2026-11-14.
- **Auto-memory:** 44 entries.
- **Notes:** 36 files in `notes/`.
- **Roadmaps and todos:** every source was resolved through `roadmap-source.sh`, covering 8 `ROADMAP/` directories plus `todo/todo/` and `todo/backlog/`.
- **ID spaces:** `mint-id.sh --list` derives 20 prefixes.

**Checked and healthy, so they need not be re-checked:**
- Every script that `settings.json` names exists and is executable.
- The installed git hooks match `install-git-hooks.sh`.
- Every `[[ID]]` and backticked ID cited in root `CLAUDE.md`, `AGENTS.md`, the role files and the skills resolves to an entry file.
- The `notes/`, `todo/todo/` and `todo/backlog/` indexes are complete.
- The auto-memory index is complete, with no dangling links.
- `skill-candidates.md` has zero open candidates.
- The agent frontmatter models match `AGENTS.md`: goal-aligner on opus, every other role on sonnet.
- `session-start.sh` emits valid JSON again; this run tested it after the 2026-11-27 jq-quote fix.
- No graph rebuild is owed: `GRAPH_REPORT.md` is dated 2026-12-01 22:04 and no dirty flag is set.

**Known and already being handled (one line, as instructed).** The SubagentStop skill-gap detector left no trace across 34 DoD runs. `244843ef` makes it stamp `.claude/agent-memory/skill-detector-last-run.log`, and no stamp exists yet. One incidental observation for whoever reads the first stamp: the detector's prompt is the one project-written agent prompt that lacks the "video game" line. The gate cannot see it, because it is a hook prompt rather than an `Agent` dispatch.

---

## Tier 1 — definite integrity problems (5)

### 1. The session hand-off chain still describes the state before BL-16 merged, and every session start reads it

**Evidence.**

| where | what it says | actual state |
|---|---|---|
| auto-memory `MEMORY.md:39` (loaded on every turn) | *"Session hand-off — latest is todo/todo/X-T31.md on main (2026-11-27); keep the two stopped-agent worktrees; BL-16 lives on its branch."* | BL-16 merged to `main` on 2026-12-01 (`ba9c70a5`), and `BL-16.md` is `#status/done`. `git worktree list` shows only the root and `DCS-petrobrain-br2-free-text`: both "kept" agent worktrees and `DCS-petrobrain-epochfix` are gone. |
| auto-memory `MEMORY.md:40` and `feedback_bl16_work_merges_to_bl16_branch.md` | *"a fix to any BL-16 behaviour (mode 1 or mode 2) is harvested/cherry-picked onto `feature/bl16-lift-vector-law` … Cut such fix branches from that branch, not main."* | `feature/bl16-lift-vector-law` (`337bc160`) is fully merged into `main` (`git branch --merged main`). The mode-1 follow-ups (BL-B144, BL-B150 …) are the queue named by commit `fab88dad`. |
| `todo/todo/X-T31.md:3` | `#status/open` — *"Both worktrees are kept by the user's direction — do not remove or reset them"*. It also tells the reader that BL-16 work goes to the branch, "never on `main`". | Its items were resolved: BL-B67 batch B was merged as WIP (`71fb2e15`), and BL-16 passed DoD and merged. |
| `todo/todo/X-T30.md:4` | `#status/open` — "the user flies the unflown BL-16/BL-17 cards on `main`" | It is superseded by X-T31's own account (*"Supersedes X-T30's flight list"*). |
| `todo/todo/todo-tasks.md:28` | *"**The two items below** are owed by the user and nothing else blocks them"* | Six items follow. The first, X-T25, is marked **DONE 2026-10-16**, and X-T31 and X-T30 are the next two. |

**Why it matters.** Two parts of the setup put this text in front of every new session:
- The auto-memory index is always loaded.
- Session Start step 2 (`session-start.sh`) sends every session to `todo-tasks.md` to find User priority tasks, and that index tells the reader to prioritise them *"over any other task"*.

Together, they lead a cold session to three conclusions:
1. that BL-16 work lives on a branch;
2. that two worktrees must be preserved;
3. that follow-up fixes must be cut from `feature/bl16-lift-vector-law`.

All three are now wrong. Following the third would put a mode-1 fix on a branch that has already merged, where it reaches `main` only if someone notices. This is the exact shape of the 2026-10-09 Tier 1 #6 ("two auto-memory entries described reversed states"), and the project's own `feedback_verify_state_not_the_account_of_it` names it as the dominant failure.

**Correction.**
- Close X-T31 and X-T30 with a one-line outcome each: "resolved 2026-12-01: BL-16 merged `ba9c70a5`, BL-B67 batch B merged as WIP `71fb2e15`, worktrees removed".
- Rewrite the `todo-tasks.md:28` paragraph so it does not state a count.
- In auto-memory, retire `feedback_bl16_work_merges_to_bl16_branch.md` and rewrite `project_bl16_handoff_2026_11_20.md`. A retired memory keeps a one-line "superseded 2026-12-01 when BL-16 merged" pointer so the history survives. The rewrite either names the current hand-off or says there is none.
- Delete the merged branch `feature/bl16-lift-vector-law`, so that nothing can cut from it.

Auto-memory is the user's own store, so the user should approve the memory edits.

---

### 2. The root `ROADMAP.md` status table, which is the session-start entry point, has not described body-layer since 2026-10-23

**Evidence.**
- Root `CLAUDE.md:44`: *"Root `ROADMAP.md` is the entry point for what's done and what's next"*. Session Start step 1 reads this table first.
- The Body Layer row (`ROADMAP.md:72`) is **24,750 characters** in one table cell:
  - its newest date is **2026-10-23**;
  - its highest milestone is **BL-14**;
  - it never mentions BL-15 (in progress), BL-16 (**done, merged 2026-12-01**: "Petrovich flies the helicopter") or BL-17 (deferred).
- The file was last edited on 2026-11-19 (`git log -- ROADMAP.md`).

Three mechanisms touch root `ROADMAP.md`, and none of them catches this:
- `/merge` (`merge/SKILL.md:75-77`) and `dod.md` step 11 update it only *"if the subproject's overall phase status changed"*, which is a judgement call. That call was not made for BL-14, BL-15 or BL-16.
- `push-roadmap-gate.sh` is satisfied by the entry file, so a merge passes without the root being touched.
- The derived status page was regenerated on 2026-12-01 directly from the entry files (`fab88dad`). It is therefore current, while the document it claims to derive alongside is not.

**Why it matters.** A cleared session that follows step 1 reads the body-layer story as it stood in late October. It also gets that story at a cost: the whole file is **5,907 words**, larger than root `CLAUDE.md`. That falls outside the always-loaded budget hook, yet a session reads it at every start. The size and the staleness come from the same cause: each merge appended narrative to a cell, until updating the cell became an editing job that merges skip.

**Correction.**
- Bring the Body Layer row current: BL-16 done on 2026-12-01, BL-15 in progress, BL-17 deferred.
- Shrink each status cell to a fixed shape: *current phase · last milestone done (date) · what is next · link to the index*. Move the narrative into the subproject's own entry files, where it already exists. A one-line cell is cheap enough to update on every merge, which makes the "if phase changed" judgement unnecessary.
- Optionally, let `push-roadmap-gate.sh` advise, without blocking, when a milestone entry flips to `#status/done` in a push that leaves root `ROADMAP.md` untouched.

---

### 3. Fifty documents, including the source of a standing rule, are permanently excluded from the knowledge graph, and nothing tells the reader at query time

**Evidence.** `.claude/scripts/graph-corpus-exclude.txt` was added on 2026-12-01 by user direction. It lists 50 files from four extraction chunks that the model's safety filter stopped. The list includes:
- **every flight-feedback and test card from the BL-16 run**, from `docs/acceptance/2026-11-27-*` through `2026-12-01-*`;
- **`docs/acceptance/2026-11-29-sortie-feedback.md`**, which root `CLAUDE.md:222` cites as the source of the "Sane values, always" rule;
- `body-layer/ROADMAP/body-layer-backlog.md`, which is the BL-B backlog **index**;
- `body-layer/docs/STRUCTURE.md`;
- `launcher/CLAUDE.md`;
- the whole of `wingbrain/ROADMAP/`;
- `todo/todo/X-T29.md`, the user's standing priority order.

Against that, root `CLAUDE.md:148` says: *"**A miss means 'not indexed yet', never 'does not exist'** — the semantic layer lags the working tree, and `GRAPH_REPORT.md`'s mtime says by how much."* For these 50 files that statement is false. They are **never** indexed, and the mtime check the rule offers reports the graph as fresh. `gq.sh`, root `CLAUDE.md` and `docs/PROCESS.md` say nothing about exclusions; only `graph-refresh/SKILL.md:142` mentions them.

**Why it matters.** The graph's documented use is *"before writing a plan, a diagnosis … when the user asks whether something … was already decided"*. The excluded set is exactly the newest, most decision-dense material:
- the user's verbatim BL-16 flight feedback;
- the priority order;
- the backlog index.

A planner who queries before the mode-1 follow-ups (the next queue) gets misses that are silent and look fresh. The set will also grow, because each future stopped chunk adds every file in it (chunk C added 14 files to catch one unknown trigger).

**Correction.**
- Have `gq.sh` print one footer line on every query: *"N files are never indexed (graph-corpus-exclude.txt), including recent sortie feedback and the BL-B backlog index — `grep` there."*
- Amend `CLAUDE.md:148` with a clause: "…except the named exclusions in `graph-corpus-exclude.txt`, which are never indexed".

Separately, and as advice rather than a defect: these are sortie records of a video-game add-on, and the chunks were stopped as whole batches. A one-file-per-agent re-extraction pass, whose brief leads with the video-game line, would show which files actually trip the filter. Chunk B shows the cost of not doing so: all 15 of its wingbrain files are excluded for a trigger that may be in one of them. The exclusion file currently records that narrowing was *"not done"*, on purpose, which is the user's call to revisit.

---

### 4. The accepted-items ledger skips any plan whose decisions heading is not in Title Case, and a post-ledger plan already went through unchecked

**Evidence.**
- `accepted-items-ledger.sh:56` matches `/^#+ *Decisions Requiring User Input/`. awk regex matching is case-sensitive.
- `plans/bl-b124-light-level/plan.md` was written on 2026-11-25, after the ledger shipped on 2026-11-13. It uses `### Decisions requiring user input` and carries `**U1:**` and `**U2:**` rows (lines 279 and 287).
- `implementation.md` names neither.
- Running `.claude/scripts/accepted-items-ledger.sh plans/bl-b124-light-level` prints **nothing and exits 0**. By contrast, `plans/speech-rules` (Title Case) prints its 18 unaccounted `U<n>` lines.
- Six plans in `plans/*/plan.md` carry the lowercase form.

This was the 2026-11-14 audit's Tier 2 *"section match is exact-case"*. It said then that *"nothing is lost today"*. That is no longer true of the check itself.

**Why it matters, and the bound.** BL-B124's DoD did account for U1 and U2 by hand (`dod-check.md:123-125`), so no decision was lost this time. But the ledger exists for the case where the reader's half does not happen. Its own header calls it *"the mechanical floor"*, and on this plan the floor was absent while reporting success. A gate that silently passes is the shape the project's retros keep finding: *"a passing hook and a hook that looked at the wrong place produce the same green"*.

**Correction.** One line: `tolower($0) ~ /^#+ *decisions requiring user input/` in the awk script, then re-run the ledger over `plans/bl-b124-light-level` and expect two lines. It is also worth one case in the ledger's own probe, so the fix cannot regress silently.

---

### 5. The "one enumeration rule" names two sources as equivalent, and they now disagree in both directions

**Evidence.**
- Root `CLAUDE.md:54` says: *"take it from that status table or from `git ls-files '*/pyproject.toml'`"*.
- `CLAUDE.md:188` (Verification) says: *"the set of subprojects comes from root `ROADMAP.md`'s status table"*.
- `/test`, `/check` and `/compile` (`SKILL.md:14` in each) say: *"Get the subproject list from root `ROADMAP.md`'s status table … equivalently, the repo-root directories that carry their own `pyproject.toml`"*.

The two sources no longer agree:

| source | launcher | wingbrain |
|---|---|---|
| `git ls-files '*/pyproject.toml'` | **present** (`src/`, `tests/`, its own `CLAUDE.md` with Commands) | absent (no code) |
| root `ROADMAP.md` status table | **absent**: by user direction it is tracked as `X-B40`, with no roadmap of its own (`ROADMAP.md:45-47`) | **present** (row 77, "Roadmap only … no code") |

**Why it matters.** Anyone who follows the Verification section or `/test`, `/check` or `/compile` as written never runs launcher's checks. They also look for a test suite in `wingbrain/`, which does not exist. Root `CLAUDE.md` calls this *"the one enumeration rule"* and records that *"a list in this file has gone stale four times"*. This is a fifth instance, coming not from a written list but from two sources the rule declares interchangeable.

The commit gate is unaffected because it globs `*/` for `src/` and `tests/`, and that is why nobody has noticed.

**Correction.** Split the rule by question, in `CLAUDE.md:54`, `CLAUDE.md:188` and the three skills:
- **Which subprojects have code to check** comes from `git ls-files '*/pyproject.toml'`, the same answer the commit gate's glob gives.
- **Which roadmaps exist** comes from the status table.

Neither question is answered "equivalently" by the other source any more.

---

## Tier 2 — possible improvements (9)

- **Two implementations of "where does this command's git run".**
  - `hook-git-dir.py` (2026-11-16) and `destructive-command-gate.sh:84-95` (2026-12-01 retro) each track `cd` across a command.
  - They already differ: the bash version resolves a relative `git -C` against the hook process's cwd rather than the tracked one, does not expand `~`, and accepts a non-existent directory.
  - The python version handles all three.
  - The retro built the second one rather than calling the first, which is the "do not reinvent the wheel" case with its divergence risk already visible.
  - **Fix:** have the discard gate ask `hook-git-dir.py`, which may need a per-segment entry point, or note in its header why it cannot.

- **`docs/AGENT_ROLES.md` has not been touched since 2026-11-14, while five role-level directions landed in role files and `AGENTS.md`.**
  - The five directions are: plan-aligner per amendment and the whole-plan check (2026-11-29), Architect's diagram section (2026-11-20), the Security/Perf `Batch:` line (2026-12-01), finite-float checks (2026-11-25), and sane values (2026-11-29).
  - §9/10 still says plan-aligner runs *"after Architect, before Implementer"* only.
  - Three lines from the 2026-11-14 Tier 2 are also still open: §7 *"fmt, clippy"*, §7 *"Must not: merge or push (belongs to the user)"*, and *"once per feature before DoD"* (`:203`).
  - No workflow reads this file; `AGENTS.md:97` advertises it as the *"full per-role"* reference.
  - It has drifted at every audit since 2026-09-08. Consider making it a pointer to `.claude/agents/` rather than a restatement.

- **Root `CLAUDE.md` is over its budget guideline again.**
  - It stood at 4,510 words after the 2026-11-14 compaction and is now 4,819, against the 4,201 guideline (+15%).
  - Growth came from the diagram review, the video-game rule, sane values and the per-amendment plan check.
  - `AGENTS.md` is under its guideline (2,977 against 3,194).
  - This is advisory by user direction. It is recorded so the next compaction pass starts from a number.

- **`brain-layer/CLAUDE.md:93-96` uses bare `ruff`, `mypy` and `pytest`.**
  - Root `CLAUDE.md` says they are *"generally not on `PATH`"*; every other subproject spells `.venv/bin/<tool>`.
  - `body-layer/CLAUDE.md:84` says *"The only correct invocation is `cd body-layer && mypy src`"*.
  - The 2026-11-14 audit marked the mypy form "resolved" for all subprojects. It checked the `cd` half only.

- **`pytest-xdist` is installed in all six root venvs but declared in no `pyproject.toml`.**
  - A fresh venv built with the commit gate's own instruction (`pip install -e '.[dev]'`) runs DoD's `--full` suite serially.
  - That is the ~4:45 body-layer run the parallel path exists to avoid, and it gets backgrounded by the harness.
  - Implementer memory already records that fresh agent worktrees can have no `.venv` at all.

- **The skills that dispatch agents do not carry the video-game line in their brief templates.**
  - `retro/SKILL.md` Step 2 ("each prompt must … state:") does not; neither do `graph-refresh` extraction or `integrity-audit`.
  - The gate catches this by deny-and-resend, so it is friction rather than a hole.
  - One bullet in each template removes the round trip.

- **`session-start.sh` step (4) omits the `grep -v 'worktree-agent-'` that `CLAUDE.md` says *"matters"*.**
  - That filter exists because 41 harvested agent branches once buried the live feature branch.
  - Today only two such branches exist, so the omission is harmless for now.

- **A stale path in a subproject file.** `audio-adapter/CLAUDE.md:259` cites `aircraft-layer/tests/test_text_push_api.py`, which was deleted with the cockpit text overlay in `91224b93` (BL-B96 Stage 6).

- **Three items carried from 2026-11-14 are still open, each a one-liner.**
  - `/plan-summary` prints every `U<n>` row as an "Open Decision", even after it has been answered.
  - `.claude/agent-memory/goal-aligner/` still has no `MEMORY.md` pointer stub; the other nine roles have one.
  - `retro/SKILL.md` does not say that creating `.claude/state/last-retro` in a fresh clone needs `git add -f`, because `.claude/state/` is ignored.

---

## Prior-audit findings status (2026-11-14 report)

**Tier 1 (5): all fixed, none regressed.**

| # | finding | status 2026-12-02 |
|---|---|---|
| 1 | commit-time gates read the root's index, not the worktree's | **fixed, and extended.** All four scripts resolve through `hook-git-dir.py`. It goes beyond the recommendation: it follows `cd <dir> &&` and `git -C`, which the 2026-11-16 commit found was a second hole (*"a lint error reached `main` that way"*). The inline branch-rule hook reads payload `cwd` (`f50c7c89`). |
| 2 | Security plan review dropped but still required in five places | **fixed.** `dod.md` has no such line. `AGENT_ROLES.md:137` says none is owed. The `security.md` description leads with Mode 2. The `dod-check` and `plan-summary` notes are corrected. |
| 3 | ledger "reader's half" missing from `dod.md`; DoD read a `MEMORY.md` stub | **fixed.** `dod.md:50` has the ledger step, and `dod.md:200` uses `memory-search.py -r dod`. |
| 4 | retro role edits not threaded into `AGENTS.md` and `AGENT_ROLES.md` | **fixed for the four named rows.** New drift has accumulated since (Tier 2, second bullet). |
| 5 | session-start hook's role-sequence text drifted | **fixed.** The hook now enumerates nothing and names `DoD PASSED` as the merge trigger. |

**Tier 2 (7):**
- The budget item is half done: `AGENTS.md` is under its guideline and `CLAUDE.md` is over again.
- The **ledger case-match item was promoted to Tier 1 #4**, because a post-ledger plan now hits it.
- The `/plan-summary`, `goal-aligner` stub, `last-retro` `add -f` and `AGENT_ROLES.md` residue items are **still open**.
- The discard-card note is unchanged and remains informational: the 2026-12-01 retro's cd-aware gate makes the refusal fire more reliably, as intended.

---

## Inspect-and-adapt line

Do Tier 1 #1 first. It costs minutes, and it is the only finding that is actively steering sessions wrong today, because it sits in the two places every new session reads.

Findings #2 and #3 have one root cause: the two indexes sessions are told to trust (the root status table and the graph) have each acquired a blind spot covering exactly the BL-16 period. Both corrections are about making that blind spot visible rather than closing it by hand once.

Findings #4 and #5 are one-line fixes to mechanisms that report success while not looking.
