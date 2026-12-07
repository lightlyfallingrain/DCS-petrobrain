# Review — BL-15 Stage 2, Stages 5 and 6 (body-layer: the route path, the full run, the four lines)

Reviewed: `3696183b` (Stage 5), `28dda91d` (Stage 6), `471175ae` (implementation notes), against
`plans/bl15-mission-start/plan-stage2.md` ("Amended 2026-12-04, later the same day"), `alignment-
stage2.md` (E1–E11), and `implementation-stage2.md`'s "Stage 5"/"Stage 6" sections. Diff:
`git diff bb2a4a79 471175ae -- body-layer/`.

This is a DCS World video game add-on; Petrovich is the AI copilot of a simulated Mi-24P. Nothing
reviewed here controls real hardware.

### Review Summary

Mechanism quality is high: `BriefingState`/`advance_briefing_state` is a clean, pure, well-
documented state machine, the construction-site discipline is grep-enforced, every float crossing
a process boundary is `math.isfinite`-checked at the parse (both in `mission_reading_client.py`
and `mission_phase.py`'s shared `_parse_route_point`), the new tunable goes through `tuning.py`
with a correctly-rendered `defaults.toml` entry, and 11 of the 12 Co-moving Fields rows have direct
unit tests. `ruff format --check`, `ruff check`, `mypy --strict`, the full test suite (4018 passed,
4 xfailed) and `tools/check_rules.py` all pass clean (re-run, not just trusted from the
implementation log).

But three things in this pass depart from what the plan explicitly asked for, two of them
behavioural, and one test gap is real:

1. **An adopted mid-mission event can still trigger a full MI run** — the plan's own Invariants
   section and Risks section both say this must never happen, and it does.
2. **The three proactive briefing lines are not held during `crew_console.refused`**, though the
   plan's "Lines" section and Stage 6's own test list both name this gate explicitly.
3. **U4 ("remove `--mission-understanding`") was not done**, and the reason given does not hold up
   against the explicit, user-accepted decision it reopens.
4. **The route-result-error branch has zero test coverage** and an undocumented behavioural choice
   that contradicts the plan's own Stage 5 test list.

None of these are deep design problems — the state machine itself is sound — but all four are
either a stated invariant broken, a stated test never written, or an accepted decision silently
reversed, and the project's own checklist (`reviewer.md`, "Every accepted plan decision is present")
asks exactly this question.

### Required Fixes

1. **Adopted first event (body-layer started mid-mission) still requests a full MI run when the
   mission turns out to be a cold start — the plan requires this never happen.**
   `body-layer/src/belief/briefing.py:312-363` (`_advance_on_reset`) and `:366-407`
   (`_apply_route_result`) make no distinction between "genuine mission (re)start" and "first event
   this process has ever seen, adopted" — both call sites in `body-layer/src/body.py:4926-4927`
   (first-event-adopted) and `:4992-4994` (genuine reset) pass through the same
   `_maybe_start_mission_briefing` → `advance_briefing_state(reset=True, ...)` path, which always
   sets `start_route_key`. Once the deferred `RouteResultInput` for that key comes back (on a later
   poll, via `_advance_mission_briefing` → `_apply_route_result`), a `cold` classification
   unconditionally sets `events.request_full_key = state.key` (`briefing.py:406`) — there is no
   parameter anywhere in `BriefingState`/`BriefingEvents`/`advance_briefing_state`'s signature that
   an "adopted, don't auto-run" caller could set to suppress it.
   - The plan's own words this breaks: Stage 5, "An adopted first event (body-layer started
     mid-mission) loads route and any stored reading silently and **never requests a run**."
     Invariants: "**Model work on the ground** (E10): runs start only at a mission start; **an
     adopted mid-mission event never starts one**." Risks & Unknowns: "Body-layer started
     mid-mission **gets no automatic reading if none is stored** — deliberate (E10)."
   - Consequence in the cockpit: body-layer started against an already-running, never-before-seen
     cold-start mission (the common case — most sessions are cold starts) will silently kick off a
     1–3 minute Ollama run and eventually say "Mission questions, commander" / "Briefing ready" for
     a mission the pilot is already flying, exactly the behaviour the plan says must not happen.
   - No test exercises the first-event-adopted path at the `body.py` wiring level at all —
     `grep -n "mission_reading_client\|briefing_state" tests/test_body.py` returns nothing, and
     `advance_briefing_state` itself (tested in isolation in `test_briefing.py`) has no "adopted"
     parameter to even test this distinction against.
   - Fix shape: thread a bool (e.g. `adopted: bool`) through `_maybe_start_mission_briefing` →
     `advance_briefing_state(reset=True, ...)` → `_advance_on_reset`, carried on `BriefingState`
     (or folded into a phase) so that `_apply_route_result`'s cold branch can suppress
     `request_full_key` when the state was entered via adoption — and a body-layer-level test
     proving a cold-classified adopted mission never calls `request_full`.

2. **The three proactive briefing lines are not held while `crew_console.refused` is true**, though
   both the plan and the Stage 6 test list say they must be.
   `body-layer/src/belief/crew_console.py:2710-2729` (`_drain_briefing_line`) checks `pending`,
   `intercom_open`, `self.silenced`, and the channel-busy clock — not `self.refused`. The plan's
   "Lines" section (plan-stage2.md, around "All three proactive lines: once per mission, drained
   like `drain_config_error` (held, never dropped, while the SPU-8 intercom is closed, `silenced`
   is on, **or body-layer is in refusal mode**)...") and Stage 6's own Implementation Plan bullet
   ("Tests: ... held while intercom closed / silenced / **refused** / channel busy, then spoken...")
   both name this gate explicitly. `TestDrainBriefingLines` in `tests/test_crew_console.py`
   (`:8399-8498`) covers intercom-closed, silenced, channel-busy and not-preserved-across-restart —
   there is no `refused` case.
   - `drain_config_error` itself also doesn't check `self.refused` (confirmed by inspection,
     `crew_console.py:2614-2636`), so this isn't a new inconsistency with that one sibling — but
     the plan's prose for *this* feature explicitly adds the refusal gate as a fourth condition the
     other one-shot lines don't carry, and that's the line that was dropped.
   - Fix: add a `not self.refused` check to `_drain_briefing_line`, plus a test case in
     `TestDrainBriefingLines` mirroring the existing four.

3. **U4 ("remove `--mission-understanding`") is an answered, accepted user decision, not a
   recommendation the Implementer can re-open.** `plans/bl15-mission-start/plan-stage2.md`'s own
   "Decisions Requiring User Input" section records: *"Answered 2026-12-04 (user, verbatim):
   'for BL-15 Stage 2, recommendations accepted, diagrams ok. ok to proceed.' So: ... U4 remove
   `--mission-understanding`..."* — this is closed, not open. `implementation-stage2.md`'s
   Deviation 1 keeps the flag because "rewriting five tests to reflect a flag's removal is a
   materially larger, separable task" — but deleting the tests that exist only to exercise a
   flag's own removal-affected behaviour (`test_main_rejects_neither_theatre_pair_nor_
   mission_understanding`, `test_main_rejects_mission_understanding_without_world_model_dir`,
   `test_main_rejects_unregistered_theatre_from_mission_understanding`, and two more in
   `test_body.py`) is a *deletion*, not a *rewrite* — the escalation bar in `AGENTS.md`
   ("existing tests must be rewritten rather than extended") does not cover removing tests of
   removed behaviour.
   - This isn't only a process point: the plan's own stated reason for wanting the flag gone is
     still a live gap while both mechanisms coexist — *"a hand-picked file is the one way a wrong
     mission's route could still get in"* — because `--mission-understanding`'s startup-time
     `MissionPhaseTracker` build bypasses `advance_briefing_state`'s theatre-match check entirely
     (`body.py`'s pre-existing `main()` construction at `:8469` vs. the new, theatre-checked path at
     `:3886`). The window this reopens is narrow (process start until the first mission-start event
     is seen) but real, and it's exactly the window U4 was accepted to close.
   - Fix: remove `--mission-understanding` and its CLI/arg-parsing tests per U4, or — if there is a
     genuine new reason to keep it that the user hasn't seen — stop and ask rather than deciding it
     unilaterally in an implementation note. Given the deletion is small, removing it is the
     cheaper path.

### Also worth fixing, lower severity

4. **`_apply_route_result`'s error branch has no test and an undocumented behavioural choice.**
   `body-layer/src/belief/briefing.py:384-392`: when the route fetch/`.miz` fetch/parse fails (MI
   unreachable, bad mission file, etc.) before cold/hot/air is known, the branch unconditionally
   sets `say_unable=True` — in every other failure path in this module (`_apply_status_result`'s
   two failure branches) this is conditioned on `bool(state.cold)`, and the one other
   unconditional case, `_apply_give_up_timer`'s `"lookup"` branch, carries an explicit comment
   citing the reasoning ("Q3's 'early' rule: say it regardless"). This branch carries no such
   comment, and `grep -n "error=" tests/test_briefing.py` shows no test ever constructs a
   `RouteResultInput` with `error` set — the branch is simply never exercised.
   This also contradicts the plan's own Stage 5 test list item: *"MI unreachable on a hot start →
   log only."* Reading that item literally is impossible to satisfy (start kind isn't known yet
   when the route fetch itself fails, so the code can't condition on it) — the more consistent
   reading is Q3's "say it regardless, early" rule, which is what the give-up-timer branch already
   documents and this branch happens to match by accident, not by design. Add a test for this
   branch and a one-line comment citing Q3's rule (mirroring `_apply_give_up_timer`'s own), so the
   choice is verified and documented rather than silently matching by coincidence.

### Optional Refinements

- The Co-moving Fields row 12 test (`test_row12_reset_with_same_key_while_running_does_not_cancel`)
  documents that the questions line "may legitimately fire again" on a same-key restart — correctly
  following the Co-moving Fields table's own row-12 annotation ("questions line may be said again,
  clean slate, Q1's logic") — but this reads as in tension with Stage 6's separate Implementation
  Plan bullet ("same-key restart... asks no second set of questions"). The table is the more
  detailed, later-written source and the implementer followed it correctly; a one-line note in
  `implementation-stage2.md`'s Deviations section cross-referencing this would have saved the next
  reader the trace (optional).
- The plan says "the implementer greps `MissionReading(`, `MissionPhaseTracker(` and
  `BriefingState(` after Stage 6 and adds any site found to this table" — `implementation-stage2.md`
  doesn't record that this grep was run. Doing it now: `MissionReading(` has exactly two sites
  (both inside `briefing.py`'s own constructor functions); `MissionPhaseTracker(` has two
  (`body.py:3886`, the new one, and `:8469`, the pre-existing `--mission-understanding` one) — both
  benign, but worth one line in the plan's own table per its stated instruction (optional, no
  behavioural issue found).
- `config/defaults.toml`'s rendered `MI_UNREACHABLE_GIVE_UP_S` entry (checked at `:152-156`) carries
  only the first sentence of the source `#:` comment, per the generator's known limitation — the
  dropped second sentence ("30 s first cut: longer than...") is meta-reasoning, not a figure or
  warning, so nothing misleading survives the render. Flagged as checked, not as a finding.

### Checks run (this pass, not only trusted from the implementation log)

- `ruff format --check src tests`: pass (247 files)
- `ruff check src tests`: pass
- `cd body-layer && mypy src` (main checkout's venv, worktree as CWD): pass, 101 source files
- `pytest tests -q -m "not slow"` (targeted: `test_briefing.py`, `test_mission_reading_client.py`,
  `test_aircraft_client.py`, `test_mission_phase.py`, `test_crew_console.py`,
  `test_rules_flight_actions.py`): 499 passed
- `pytest tests -q --collect-only` (smoke): 4049 collected, no errors
- `pytest tests -q -m "not slow" -n auto` (full fast suite): 4018 passed, 4 xfailed
- `python tools/check_rules.py`: `ok: 2 rule file(s) checked` (one pre-existing warning: audio-
  adapter's own venv absent in this worktree, unrelated to this change)

### Verdict

**NEEDS REVISION** — Required Fixes 1–3 above (the adoption/full-run leak, the missing `refused`
gate, and U4's reversal) need to go back through Implementer before this is ready for Security/DoD.

### Review Confidence

Full read of `belief/briefing.py`, `mission_reading_client.py`, the `body.py` diff, `aircraft_
client.py`'s diff, `crew_console.py`/`speech.py`/`briefing.lua`'s diffs, and every new test file
(`test_briefing.py`, `test_mission_reading_client.py`, the added cases in `test_aircraft_client.py`/
`test_mission_phase.py`/`test_crew_console.py`). Verified by mutation-style check (traced each
branch against its own test, not just read for shape) rather than by trusting the implementation
log's own account.

## Re-review of the fixes

Reviewed `dfd818fe` ("BL-15 Stage 2 Stages 5-6: review fixes") against this file's three Required
Fixes and its lower-severity item, and against `implementation-stage2.md`'s "Stages 5-6 review
fixes" section (the implementer's own account). Checked by reading the diff directly, not by
trusting the account, and by re-deriving each counterfactual rather than citing the implementer's
sha256 claim.

**Fix 1 (adoption/full-run leak) — verified, correctly done.**
`BriefingState.adopted` (`belief/briefing.py:144-153`) defaults `False`, and `_advance_on_reset`'s
two branches each construct it as a **fresh keyword on a `replace(previous, ...)` call**
(`:362-379`) — `adopted=False` on the no-key/failed branch, `adopted=adopted` (the caller's own
argument) on the lookup branch — so neither branch can inherit a previous key's `adopted=True`
forward; confirmed by reading every other `replace(state, ...)` / `replace(events, ...)` call in
the file (`:321-529`) and finding none outside `_advance_on_reset` that touches `adopted` at all
(correct: once set at reset, it must survive unchanged for that key's whole life, which is exactly
what an *un*touched field does under `replace`). `body.py`'s two call sites
(`_maybe_start_mission_briefing`'s two callers) pass `adopted=True` and `adopted=False` explicitly
— grepped, confirmed. `_apply_route_result`'s cold branch now computes
`run_full = cold and not state.adopted` and drives phase/timer/`request_full_key` off `run_full`,
not bare `cold` (`:426-454`). The new wiring-level test,
`test_adopted_first_event_cold_start_never_requests_a_full_run`
(`test_mission_start_reset.py:626-700`), drives the real `_check_for_new_mission` →
`_advance_mission_briefing` path with a fake `MissionInterpreterClient`, deposits a cold-classified
`RouteResultInput`, and asserts `request_full_calls == []` and `phase == "route_only"` — this is
exactly the proof the plan's Invariants (E10) demanded and the first pass had none of. **Required
Fix 1 is satisfied.**

**Fix 2 (refused gate) — verified, correctly done.**
`_drain_briefing_line` (`crew_console.py:2713-2733`) gains `if self.refused: return False`,
placed with the other three one-shot gates and before the channel-busy check.
`TestDrainBriefingLines.test_held_while_refused` (`test_crew_console.py:8471-8486`) sets
`refused = True`, confirms the line is held and the pending flag survives, clears `refused`, and
confirms the line then speaks — the same shape as the three existing gate tests. `drain_config_
error` is correctly left untouched, matching the Reviewer's own prior finding that this is a
fourth gate specific to the three proactive lines, not a general inconsistency. **Required Fix 2
is satisfied.**

**Fix 3 (U4) — verified, correctly done; the registry-coverage question is answered below.**
`grep -n "mission.understanding" -i body-layer/src/body.py` returns zero hits for the argparse
flag, its `args.mission_understanding` read, or the startup-time `MissionPhaseTracker` build —
all three are gone. `grep -rn "mission.understanding" -i .` (repo-wide, excluding
`.claude/agent-memory/` and `plans/bl15-mission-start/`) turns up only: historical `ROADMAP/BL-
15.md`/`BL-W19.md` entries (a done milestone's own record — correctly left alone), and references
to `load_mission_understanding`/`load_mission_understanding_data` themselves, which the plan never
asked to remove (they are the file-based artifact parser and the per-mission-reading path's own
Tagged-envelope parser respectively, still exported and still used by `mission_reading_from_
full_reading` and `test_mission_phase.py`). No stray reference reintroduces the flag.
`THEATRE_PROJECTIONS` membership is now checked at exactly one call site in `body.py`
(`_maybe_switch_theatre`, `:3978`) rather than two — the second, startup-time check inside the
removed `--mission-understanding` branch is gone with it, closing the narrow bypass window the
Required Fix named.

**The registry-coverage question (task item 3): restoring the three exploit-shaped theatre
strings is not required.** Read `_maybe_switch_theatre` (`body.py:3903-3987`): the registry check
(`if event_theatre not in THEATRE_PROJECTIONS: ... return`, `:3978-3986`) runs unconditionally,
structurally before `candidate_db = world_model_dir / f"{event_theatre.lower()}-full.sqlite"` is
ever built (`:3987`) and before `open_world_model` is ever called — for *any* string that is not
an exact key in the registry, regardless of its shape. This is a plain membership test with no
per-character handling, so "Narnia" and `"Syria?mode=rwc&x="` take the identical code path and are
rejected for the identical reason; the four exploit-shaped strings in the deleted parametrized
test were only meaningfully distinct from "Narnia" when the surrounding mechanism they exercised
*did* something shape-sensitive with the string before the registry check — which was true of the
removed `--mission-understanding` branch's own guard (per the deleted test's own docstring,
written against `security.md`'s reproduction of a SQLite URI-parser split), and is not true here:
`_maybe_switch_theatre`'s check-then-return is a single unconditional gate with nothing upstream
of it that could be made to parse the string differently by shape. `test_maybe_switch_theatre_
enters_refusal_mode_for_unknown_theatre`'s one case ("Narnia") already demonstrates the mechanism
this surviving path relies on. Restoring the four shaped strings here would be redundant coverage
of the same three lines, not a closed gap — optional, not required.

One correction to the implementer's own account, found while verifying this: `_maybe_switch_
theatre`'s docstring (`:3935-3943`) independently states this exact ordering guarantee ("the
`THEATRE_PROJECTIONS` membership check runs *before* ... `open_world_model` is ever called") and
cites `security-plan-review.md`, i.e. this ordering was already a *required*, Security-reviewed
invariant on the surviving path before this fix round touched anything — which is a stronger basis
for "not required" than reading the code alone would have given. Worth noting in case a future
reader assumes this call site's safety rests only on this review's own code-reading.

The five `test_body.py` CLI tests were each judged correctly: `test_main_rejects_neither_theatre_
pair_nor_mission_understanding` → renamed, mechanism (the final `else: parser.error` branch)
unchanged by the flag's removal, confirmed by reading the test body (never passed `--mission-
understanding` in `argv`). `test_main_rejects_mission_understanding_without_world_model_dir` →
correctly deleted (tested only the removed dependency). `_write_mission_understanding_with_
theatre`/`test_main_rejects_unregistered_theatre_from_mission_understanding` → correctly deleted
per the registry-coverage finding above. `test_main_gives_clean_error_for_unbuilt_theatre_store` →
correctly rewritten onto `--theatre`/`--world-model-db` directly, same guard, same assertions,
confirmed by reading both the old and new test body. **Required Fix 3 is satisfied.**

**Fix 4 (lower severity, route-result-error branch) — tested and documented as asked, but this
pass surfaces a real, unresolved behavioural conflict that the comment and test do not settle.**

`_apply_route_result`'s error branch (`briefing.py:410-424`) now carries a comment citing Q3's
"early" rule and `test_route_result_error_says_unable_regardless_of_cold_unknown`
(`test_briefing.py:234-250`) exercises it — this satisfies the letter of the lower-severity item
(the branch is no longer silently coincidental). But re-reading the plan against this behaviour
surfaces a conflict the comment papers over rather than resolves:

- **E5** (`alignment-stage2.md:55`): "A hot start ... runs no reading, asks nothing, **announces
  nothing**." Narrowed by Q2 to allow a silent route load, but the announcement silence itself is
  not narrowed anywhere.
- **Stage 5's own test list** (`plan-stage2.md:494`, verbatim): "**MI unreachable on a hot start →
  log only**." Not "early and unconditional" — explicitly *log only*, for exactly this case.
- **Stage 7's live-card list** (`plan-stage2.md:510`) keeps the two cases textually separate — "hot
  start → silent, route logged; MI service stopped → 'unable briefing'" — which reads as two
  independent single-variable cases, not as a statement about what happens when both are true at
  once, so it does not settle the conflict either way on its own.

The code as shipped: every mission (re)start enters `phase="lookup"` before start kind is known
(`_advance_on_reset`, `:375-387`), regardless of what the start will turn out to be. If the route
fetch then fails — the collector unreachable, MI stopped, the `.miz` unreadable, whatever — the
error branch fires with `say_unable=True` unconditionally, **before** cold/hot/air is ever
determined. There is no information available at that point to tell this case apart from a cold
start's own MI-unreachable case; `state.on_ground` does not distinguish a hot ramp start from a
cold one either (the alignment doc's own "Open assumptions" section says so explicitly:
"the existing on-ground flag alone ... calls a hot ramp start cold"). **So a hot or air start with
the route fetch unreachable will make Petrovich say "Unable briefing" out loud** — exactly the
behaviour E5 and Stage 5's test list both say must not happen for this case, and exactly what the
task that dispatched this re-review asked to check for.

This is not something Fix 4 introduced — `_apply_give_up_timer`'s own pre-existing `"lookup"`
branch (`:513-516`) has carried the identical unconditional-say-unable-before-classification
behaviour since before this review-fix pass, and Fix 4's comment explicitly mirrors that branch's
own reasoning rather than inventing new reasoning. What Fix 4 does do is **document and test the
coincidence as if it were a settled design decision** ("Q3's 'early' rule... say it regardless"),
when in fact Q3 and E5/Stage-5's test list make two different, unreconciled promises about the
same situation, and the plan itself never asks the user the specific question "what happens when
the mission would have been hot/air AND the route fetch fails" — Q2 and Q3 were each asked and
answered about a single variable at a time (start kind; MI reachability), not their intersection.

Satisfying "MI unreachable on a hot start → log only" literally is genuinely hard with the
information available at error time (start kind is only ever learned from the same fetch that
just failed) — but that is a reason to **ask the user how to resolve the conflict**, not a license
to silently resolve it in favour of Q3 over E5 inside a code comment. A cheaper, mechanical path
exists and was not explored: the existing (acknowledged-imperfect) on-ground telemetry flag cannot
tell hot-ramp from cold, but it *can* tell ground from air, so an **air start** specifically could
still be told apart without needing the failed fetch at all (telemetry shows airborne at the first
sample) — meaning the "air start, route fetch fails" sub-case is solvable today even though the
"hot ramp start, route fetch fails" sub-case is not. Nothing in this fix round investigates or
takes that partial win, which is itself worth surfacing to the user alongside the main conflict.

**This is a Required Fix for this re-review**, raised in severity from the first pass's "also
worth fixing, lower severity," because the first pass's own finding (a plan test-list item the
code cannot satisfy) is confirmed here as a genuine, unresolved specification conflict between two
accepted user decisions (Q2/E5 vs Q3/E7), not a documentation gap — and `AGENTS.md`'s Escalation
Rules name exactly this situation ("genuine ambiguity about expected behavior" / "the requested
change conflicts with project invariants" in spirit, since one stated plan guarantee is currently
being broken) as a stop-and-ask case, not one either an Implementer or a Reviewer should settle by
picking a side in a comment. **Fix: take this back to the user before Security/DoD** — state the
conflict (E5's "announces nothing" for hot/air vs Q3's "say unable, early, regardless") and the
Stage 5 test list's explicit "log only" wording, offer the partial air-start-only option above as
a middle path, and get an explicit answer; then update the plan (and, if the answer changes
behaviour, the code and its test) to match. This is not a reason to re-litigate Fix 4's test or
comment — both are correct given the chosen interpretation — only to confirm the interpretation
was actually chosen, not inferred.

### Checks run (re-review pass)

- `ruff format --check src tests`: pass (247 files)
- `ruff check src tests`: pass (all checks passed)
- `cd body-layer && mypy src` (main checkout's venv, worktree as CWD): pass, 101 source files
- `pytest tests/test_briefing.py tests/test_crew_console.py tests/test_body.py
  tests/test_mission_start_reset.py tests/test_mission_phase.py tests/test_aircraft_client.py
  tests/test_rules_flight_actions.py -q -m "not slow"`: 797 passed (matches implementation log)
- `pytest tests -q --collect-only`: 4052 collected, no errors
- `pytest tests -q -m "not slow" -n auto` (full fast suite): 4021 passed, 4 xfailed (matches
  implementation log)
- `python tools/check_rules.py`: `ok: 2 rule file(s) checked` (same pre-existing audio-adapter-venv
  warning, unrelated)

### Final Verdict (Stages 5-6)

**NEEDS REVISION** — Required Fixes 1-3 from the first pass are confirmed done and correct by
independent re-derivation (not by trusting the implementer's account). The registry-coverage
question is resolved: restoring the four exploit-shaped strings is **not required** — the
surviving `_maybe_switch_theatre` check is a single unconditional membership gate, string-shape-
insensitive, and already Security-reviewed as ordered correctly before any path is built. One new
Required Fix, raised from the first pass's lower-severity item: **the route-result-error branch's
unconditional "Unable briefing" conflicts with E5/Stage 5's test list for a hot-or-air start whose
route fetch fails, and the fix round documented the coincidence rather than resolving the
conflict — this needs the user's decision before Security/DoD**, not a unilateral code change.

### Re-review Confidence

Full read of the `dfd818fe` diff against `body-layer/`, independent re-derivation of every
counterfactual claimed in `implementation-stage2.md` (not trusted from the log), full read of
`_maybe_switch_theatre`'s surrounding code to answer the registry-coverage question from the code
itself rather than from the implementer's characterization, and a full re-read of `alignment-
stage2.md`'s E1-E11 plus `plan-stage2.md`'s Stage 5/6/7 test lists and Q1-Q11 answers for the
hot/air-start-silence question. All checks re-run from this worktree, not only trusted from either
prior log.

---

## Option A fix review (2026-12-05)

This is a DCS World video game add-on; Petrovich is the AI copilot of a simulated Mi-24P. Nothing
reviewed here controls real hardware.

Reviewed: `9e078df3` ("BL-15 Stage 2: option A for unable-before-start-kind-known"), diff
`9639175217..9e078df3 -- body-layer/`, against `plan-stage2.md`'s decision row dated 2026-12-05
("option A", `:54`), the "Lines" section (`:396`), the Stage 5 test list (`:497`), and
`implementation-stage2.md`'s "Option A fix (2026-12-05)" section. This is the required fix the
re-review above raised: the user's own words, verbatim, were *"BL-15 - option A"* — resolving the
unreconciled E5-vs-Q3 conflict by making the pre-classification "unable briefing" fire on the
ground only, silent in the air, accepting that a hot ramp start whose route fetch fails also
hears it (he cannot tell hot from cold on the ground either).

### What changed, and why it is the right fix

`_apply_route_result`'s error branch and `_apply_give_up_timer`'s `"lookup"` branch both now take
`on_ground: bool` and use `say_unable=on_ground` (for the timer, only in the `"lookup"` half —
`"running"` stays unconditional `True`, correctly, since it is only ever reached once
`cold is True`, i.e. the start kind is already known and the option A decision does not apply
there at all). `advance_briefing_state` already forwarded its own `on_ground` parameter into both
calls; nothing new needed there.

The actual defect, independent of the branch logic the plan asked for, was at the one call site
that reaches both changed branches: `body.py`'s `_advance_mission_briefing` (the per-poll,
non-reset path) was passing `on_ground=False` as a hardcoded literal, unconditionally. Threading
the parameter through the two `briefing.py` branches would have been silently inert against that
— always `False`, i.e. always silent, never "unable" on the ground either, which is not what
option A asks for (ground hears it; only air is silent). The fix changes that call site to
`crew_console.on_ground if crew_console is not None else False`, the same expression its sibling
reset call site (`_maybe_start_mission_briefing`) already used. This matches `.claude/agent-
memory/implementer/feedback_param_exists_but_call_site_hardcodes_it.md`'s own stated lesson
exactly, and the fix is correct: `mypy` cannot catch a literal passed where a variable belongs,
and the function body gives no signal the caller is the broken link, so grepping every call site
for the parameter as a bare literal — which this fix round did — was the right way to find it.

**Confirmed no other call site exists**: `grep -n "advance_briefing_state(" src/body.py` finds
exactly two call sites, both now reading `crew_console.on_ground if crew_console is not None else
False` (lines 3832/3833 and 3872/3873) — the reset path and the per-poll path respectively. Both
were already correct for the reset path before this fix (confirmed by the implementation note and
independently re-derived here); only the per-poll path was broken.

**Traced every use of `on_ground` in `advance_briefing_state` and below** (`grep -n "on_ground"
src/belief/briefing.py`): it reaches four places — `_advance_on_reset`'s own no-key branch
(`say_unable=on_ground`, unchanged by this fix, pre-existing and correct), `_apply_route_result`'s
error branch (new), and `_apply_give_up_timer`'s `"lookup"` half (new) vs. its `"running"` half
(unconditional `True`, correctly untouched). No other branch reads it, and no branch fed by
`on_ground` changes behaviour this fix did not intend — `_apply_status_result`'s two failure
branches (`row6`/`row8`/`row9`'s `failed`/`cancelled`) use `bool(state.cold)`, never `on_ground`,
and are untouched by this diff; confirmed by reading `_apply_status_result` directly rather than
trusting the implementation note's claim.

**Cannot fire "unable" twice in one mission.** Both changed branches set `state.phase="failed"`
on the same transition that sets `say_unable`. `_apply_give_up_timer` only fires at all from
`state.phase in ("lookup", "running")` — once either branch has moved the state to `"failed"`,
neither branch can fire again against the same `BriefingState` without an intervening reset (a new
`event_key`, which re-enters `_advance_on_reset` and starts a fresh `BriefingState` for the new
key). This guard is structural and pre-existing, not introduced or weakened by this fix — the fix
only changed *what value* `say_unable` carries when the branch fires, never whether it can fire
more than once. `test_row9_mi_reports_cancelled_does_not_say_unable_twice` already proves the
once-only guarantee for the sibling status-result branch via the same mechanism; the two new
branches rely on an identical state transition, so the same reasoning applies, though no test in
this diff exercises it directly for the two *new* branches specifically (see Optional Refinements).

### The ground/air edge the task asked to check

`on_ground` is read fresh every poll from `crew_console.on_ground` (refreshed every poll a real
ownship sample exists, `body.py:6190-6200`, well before `_advance_mission_briefing` is called at
`body.py:6663`) — not a value captured once at mission start. This means the two changed branches
react to *current* ground/air state at the moment the failure fires, not the state the mission
started in. Concretely: a cold start whose route fetch fails while the aircraft is still parked
says "unable" (ground, as intended) — but if the player takes off before `MI_UNREACHABLE_GIVE_UP_S`
elapses, or before a slow route fetch fails, and the failure/give-up only resolves after that
lift-off, the branch sees `on_ground=False` at that moment and stays silent, even though the start
was cold and the player might reasonably expect to be told why no briefing ever arrived.

This is not a defect relative to the plan: the decision row and the "Lines" section both state the
rule as a function of ground/air state at the point the line would be said ("on the ground",
"in the air"), not of how the mission started, and the user's own option A reasoning explicitly
reasons from "he cannot tell hot from cold either" — a statement about what is knowable *at that
moment*, which is exactly what `on_ground` (read live) gives. So the implementation matches the
decision as written. It is worth surfacing to the user as a real, if narrow, behavioural
consequence: a player who starts cold, gets impatient, and lifts off before the give-up timer or a
slow failure resolves will fly with no explanation for a missing briefing, logged only. Whether
that is acceptable is the same judgment call option A already made for the ordinary hot-ramp case
(silence accepted because the ground truth was not knowable in time) — this is the same acceptance
applied to a timing race rather than a start-kind ambiguity, and nothing here suggests the user
was asked about this specific sub-case. Flagging it, not blocking on it: the behaviour is a
faithful implementation of the stated rule, and re-litigating the rule itself is out of scope for
this fix review.

### Test coverage

Ground and air are both covered for both changed branches: `test_route_result_error_on_ground_
says_unable` / `test_route_result_error_in_air_stays_silent` (route-fetch error) and
`test_row9_give_up_timer_fires_unable_from_lookup_on_ground` (renamed from the old
"_regardless_of_cold" test, now passing `on_ground=True` explicitly rather than relying on the
helper's default) / `test_row9_give_up_timer_in_lookup_in_air_stays_silent` (give-up timer). The
pre-existing `"running"`-branch test (`test_row9_give_up_timer_fires_unable_from_running`) and the
`_apply_status_result` tests are untouched and still pass, confirming the fix did not reach past
its intended scope. All four new/renamed tests were run directly and pass (see Checks below);
their assertions match the behaviour read directly from the diff, not only the implementation
note's account of it.

No test in this diff specifically re-asserts "and a second poll against the same failed state does
not say it twice" for the two new branches — see Optional Refinements.

### Required Fixes

None.

### Optional Refinements

- **Add an explicit once-only regression test for the two new branches** (route-result error and
  give-up-from-lookup), mirroring `test_row9_mi_reports_cancelled_does_not_say_unable_twice`'s
  shape: fire the branch once, assert `say_unable`, advance again with the same inputs, assert
  `say_unable is False` the second time. The guarantee already holds structurally (`state.phase`
  leaves `"lookup"`/`"running"` on the first fire), so this is belt-and-suspenders, not a gap in
  current correctness — but it is the kind of thing a later refactor of the phase machine could
  break silently without a direct test naming it (optional).
- **Surface the lift-off-crossing timing edge to the user** (see above) — not because the
  implementation is wrong, but because it is a real, slightly surprising consequence of the rule
  as written that nobody has been asked about directly: a cold start that fails late enough to
  cross a lift-off before resolving goes silent rather than "unable." One sentence alongside the
  next flight card would be enough (optional; does not block this fix).

### Verdict

APPROVED

### Review Confidence

Full read of the scoped diff (`body-layer/src/belief/briefing.py`, `body-layer/src/body.py`,
`body-layer/tests/test_briefing.py`) against `plan-stage2.md`'s option A decision row, "Lines"
section, and Stage 5 test list, and against `implementation-stage2.md`'s own account of the fix
(verified, not trusted) — including an independent grep of every `advance_briefing_state(` call
site and every `on_ground` reference in `briefing.py` and `body.py`'s poll-ordering code around
`crew_console.on_ground`'s refresh point. All checks (`ruff format --check`, `ruff check`, `mypy
src`, the targeted test files, the full fast suite, `check_rules.py`) re-run from this worktree.

### Checks run (option A fix review)

- `ruff format --check src tests`: pass (247 files already formatted)
- `ruff check src tests`: pass (all checks passed)
- `cd body-layer && .venv/bin/mypy src`: pass, 101 source files
- `pytest tests/test_briefing.py tests/test_body.py -q -m "not slow"`: 295 passed
- `pytest tests -q -m "not slow" -n auto` (full fast suite): 4023 passed, 4 xfailed
- `python tools/check_rules.py`: `ok: 2 rule file(s) checked` (same pre-existing
  audio-adapter-venv warning as every prior run on this plan, unrelated)
