## Definition of Done: MI-7 — Mission reading from the briefing

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Everything
below concerns simulated game systems; nothing here controls real hardware.

**Scope**: all seven built stages of `plans/mi-briefing-reading/plan.md`. Stage 8 (fog of war for
visible enemy/neutral units) is deliberately deferred by the user and out of scope for this DoD —
Stage 2's own-side filter is its current structural stand-in.

**Verdict scoped to tip `5a8006fc3ed5c67ec63aef9c4da988f9f1356335`**, `feature/mi-briefing-reading`.
Fast-forwarded this worktree from main's prior tip (`6c7b8d6f`, a strict ancestor, clean tree) to
exactly this sha before running any check — confirmed by `git rev-parse HEAD` after the merge. If
the branch moves again before merge, this verdict no longer covers it.

### Code Quality

Touched subprojects, derived from `git diff --name-only main...HEAD`, not from memory:
mission-interpreter, body-layer (one new test file), plus `.claude/`/`plans/` bookkeeping.

All commands run **from inside this worktree**, each subproject's own `.venv` symlinked from the
main checkout and removed before hand-off (confirmed: `git status --porcelain` clean, no `.venv`
entries, after every check batch):

| subproject | format | lint | mypy --strict | full test suite (`fast-tests.sh --full`) |
|---|---|---|---|---|
| mission-interpreter | pass (65 files) | pass | pass (42 src files) | **219 passed, 4 skipped** |
| body-layer | pass (249 files) | pass | pass (102 src files) | **4053 passed, 4 xfailed** |

mission-interpreter's full-suite count matches `implementation.md`'s own final reported count
exactly (219/4). body-layer's full run took ~152s in the background; the "background brain reply
poll failed (retrying)" lines in its output are an existing retry-logic test's own expected noise,
not a failure — exit code 0, no `FAILED`/`ERROR` lines.

- **No unhandled errors/panics in data paths**: checked the diff for bare `except:`/broad
  `except Exception` — none introduced. Security's deep analysis independently confirmed every new
  float/int conversion from `.miz`-sourced data (`briefing_facts.py`, `territory.py`) goes through
  `_finite_float`/`_finite_or_none` before use ("Sane values, always").
- **No debug output left in committed code**: grepped the diff for `print(`/`pdb`/`console.log` —
  the one hit is a quoted phrase ("front line (XXX)") inside a research-note sentence, not code.
- **No leftover debug code or TODO comments introduced by this feature**: none found.

### Scope & Correctness

- **Matches the plan**: `plan-alignment.md`'s whole-plan check (both amendments, U1–U5) reads
  **ALIGNED**; the one open fork it leaves (`legend: None` vs. "no territory") is explicitly
  deferred to the future consumer plan that doesn't exist yet, not a gap in this one.
  `implementation.md` discloses seven deviations from the plan's own wording, each with a stated
  reason (JSON-serializability of `categories`, `build_briefing_facts`'s real signature vs. the
  plan's sketch, a real 2-unit friendly-flight group, which fixture the nav-table test uses, the
  `runtime/compact.py`/`compile.py` passthrough gap the plan's own "how far Petrovich's data
  travels" section required, how the nearest-label clause is omitted, and why Stages 5–7 landed as
  one commit) — read each; none hides scope, each closes a real gap the plan's own text implied.
- **No unplanned scope added silently**: the one addition not named as its own plan stage
  (`type_prior`/`briefing_facts`/`territory` passthrough into `RuntimeMissionUnderstanding`) is
  disclosed as deviation #5, and is required for the plan's own "How far Petrovich's data travels"
  section to be true of the pipeline as built — not scope creep, a closed gap.
- **No invariants violated**: `filter/type_prior.py`'s past-every-marker walk is a **named,
  scoped exception** to the no-omniscience filter (plan's own "Invariants" section, Security's
  independent confirmation that the only thing it ever emits is a category set, never a position/
  count/name/timing). Module independence holds — no new `body-layer` import from
  mission-interpreter; the shared `op_class` vocabulary is copied, pinned both ways (see Testing).
  "Sane values, always" — no plausible-looking default; a missing/non-finite source value omits the
  line rather than guessing (confirmed in both reviews, by mutation).
- **All new/modified files staged**: `git status --porcelain` clean throughout (checked after
  every check batch; the two transient `.venv` symlinks used for checks were removed before each
  status check).

### Testing

- **Core logic covered**: `tests/test_filter_type_prior.py`, `tests/test_schema_briefing_facts.py`,
  `tests/test_schema_territory.py`, `tests/test_synth_synthesize.py`,
  `tests/test_player_intent_questions.py`/`test_player_intent_console.py`,
  `tests/test_runtime_compile.py`/`test_runtime_compact.py`, `tests/test_service_briefing_text.py`,
  `tests/test_service_runs.py` (new), plus `body-layer/tests/test_object_model_type_prior_pin.py`
  (new).
- **Meaningful, not decorative**: both reviews report mutation-based verification (edit the guarded
  code, confirm red, revert) rather than reading alone, for both required fixes (the cross-table
  pinning test and the `has_reading` schema-awareness fix). I independently re-verified the second
  one directly, below.
- **No existing tests broken**: pass counts climbed stage over stage (160→170→197→219 for
  mission-interpreter across the two review passes and the final state) with no regression; reviews
  independently re-ran the full suite at each checkpoint and matched the implementer's own reported
  counts exactly, not taken on word.
- **My own independent verification, beyond reading the reports**:
  - Re-derived Flaming Aleppo's legend-question candidates and both coalitions' `type_prior`
    categories directly against the real `.miz` file in `win-mac-sync/` (not the implementer's or
    reviewer's say-so): **6 distinct legend colours**, **red**: `OP_ARMORED, OP_GROUPSOMETHING,
    OP_INFANTRY, OP_MRSAM, OP_SRSAM, OP_ZU23`; **blue**: `OP_ARMORED, OP_GROUPSOMETHING,
    OP_INFANTRY, OP_SPAAG, OP_TRUCK, OP_ZU23`; **neutrals**: none present. Matches
    `implementation.md`'s own reported "6 distinct legend colours" exactly.
  - Confirmed Rescue Angels produces **zero** legend candidates (no drawings in that mission),
    matching the plan's own expectation.
  - **Ran the real `has_reading` fix against three genuinely pre-change readings sitting on this
    machine's actual store right now** (`~/dcs-petrobrain-mission-readings/{3b78f5ae…,
    90acb18579…, 974c607c51…}/reading.json`, all `schema_version: 1`, from earlier today) — not the
    implementer's hand-built fixture. All three: `has_reading()` → `False`,
    `load_reading()` → `None`, with the module's own log line confirming why
    ("schema_version 1, this build is 2 -- treating as not current"). This is the live case the
    user's acceptance item names, verified mechanically rather than only by the test suite's
    synthetic case.
  - Ran `python -m service --help` from inside `mission-interpreter/` with this worktree's own
    venv — confirms the restart command in the test card is executable, not just plausible.

### Documentation

- **Reviewer findings addressed**: both `review-stages1-4.md` and `review-stages5-7.md` ended
  APPROVED after one required-fix round each; both fix rounds show counterfactual verification
  (revert, confirm red, restore, confirm green), not just a re-read.
- **Accepted-items ledger** (`.claude/scripts/accepted-items-ledger.sh plans/mi-briefing-reading`)
  flags U1/U2/U4 as never named literally in `implementation.md`. Checked each by hand, against the
  built code, not just the log text:
  - **U1** (type-prior categories = body-layer's `op_class`, copied not imported) — **built**,
    Stage 3 (`7e929265`), `filter/type_prior.py`. Verified directly: `derive_type_priors` against
    both real sample missions reproduces the op_class categories shown above.
  - **U2** (drawing scope: `Common` + own coalition, visible only) — **built**, Stage 6
    (`29c49048`/the Stages 5–7 commit), `schema/territory.py`'s `objects_in_scope`/
    `_SIDE_TO_LAYER_NAME`. Confirmed by `review-stages5-7.md`'s own direct run and by my own
    reproduction above.
  - **U3** (`friendly_flights`: carried structured, not rendered) — **built**, Stage 4
    (`a9a44ba7`), named explicitly in `implementation.md` and tested
    (`test_schema_briefing_facts.py`, `test_service_briefing_text.py`'s "never rendered" assertion).
  - **U4** (bullseye via code, moved to Stage 4) — **built**, Stage 4 (`a9a44ba7`); `BriefingFacts.
    bullseye_name`, `BriefingNarrative` carries no such field (confirmed by grep: Stage 5's
    `briefing_narrative.py` has no `bullseye` field at all).
  - **U5** (territory carries real outline geometry, joined to legend by colour) — **built**,
    Stage 6, `schema/territory.py`'s `FilledArea`/`TerritoryLine`/`Territory`, confirmed against
    real drawing bytes by both the implementer and reviewer, and by my own legend-colour
    reproduction above.
  The ledger's gap is a literal-string omission in the implementation log (U1/U2/U4 not quoted by
  id), not a missing build — `review-stages5-7.md` already reached the same conclusion and logged
  it as an optional refinement, not a required fix. Agreeing with that assessment here rather than
  re-opening it.
- **Non-obvious behaviour explained**: every deviation in `implementation.md` states its reason;
  `research/2026-12-07-briefing-fields-real-bytes.md` records the real-bytes field names this plan
  depends on; module docstrings (`type_prior.py`, `territory.py`, `briefing_facts.py`,
  `service/briefing_text.py`) each carry the design reasoning a future reader would otherwise have
  to re-derive.
- **mission-interpreter/CLAUDE.md is now stale** against this change (still describes the deleted
  `filter/threat_signals.py` as the MI-4 author-only-knowledge boundary, doesn't mention
  `briefing_facts.py`/`territory.py`/`type_prior.py`). Not a DoD blocker — the subproject's own
  Structure section documents modules as they're built, and this plan's own `plan.md`/
  `implementation.md` carry the authoritative account for now — but flagging so it isn't mistaken
  for current by the next reader; worth a pass next time that file is touched.

### Security

`plans/mi-briefing-reading/security-deep-analysis.md` — **APPROVED**. No dependency change,
prompt-injection surface structurally bounded (no tool-calling, hard schema, independent
re-validation), author-only-knowledge boundary re-checked end to end for both the re-scoped
`crew_available` filter and the new `type_prior` exception, no new leak. The two backlog items it
cites (`[[MI-B2]]`, `[[MI-B5]]`) are pre-existing and unaffected either way.

**Two "passed to Reviewer" notes in the security report were raised after Reviewer's own final
approval** (security's commit range starts at `f26bf95f`, Reviewer's own Stage 5–7 approval
commit) — a genuine sequencing gap worth naming rather than silently accepting. Checked both myself
rather than re-opening a review round, since security's own verdict on each was APPROVED/not a
defect:
1. *Prompt-injection could still land as misleading narrative prose in the brief* — already named
   as an accepted risk in the plan's own Risks section (Support/Friendly-operations prose is "not
   cross-checked," U3), not a new discovery; no action needed beyond what the plan already accepts.
2. *`schema/territory.py`'s drawing walk is unfiltered by `crew_available`, by design* — this is the
   same U2 scope Reviewer already confirmed built correctly (own coalition's layer + `Common`,
   visible only) in `review-stages5-7.md`'s own direct check; the "is this the right judgment"
   question is answered by the plan's own reasoning (it mirrors what the pilot's own F10 map legend
   already shows), which Reviewer independently traced. Not re-opening Reviewer for this.

### Performance

`plans/mi-briefing-reading/performance-review.md` — **APPROVED**, all MONITOR (no NOW items). The
one correctness-over-cost tradeoff flagged (`has_reading` now parses JSON per poll instead of a bare
stat) is at a 2 s poll interval against a small file — correctly not worth reverting.

### Milestone-completion question (root `CLAUDE.md`)

**Does this change what the next milestone should be, or invalidate a downstream assumption?**

Yes, in one direction, no in another:

- **Settles, doesn't invalidate**: this plan's own "Second-order effect" section is accurate —
  `type_prior`/`territory`/`friendly_flights` now exist as stable, versioned, transported fields on
  `RuntimeMissionUnderstanding` before any identification consumer is designed. A future
  identification plan (BL-7-shaped) can now assume this shape rather than discovering mid-plan that
  the old `threat_signals` position-bearing shape needs reworking first.
- **One real near-term gap carried forward, not hidden**: body-layer's `perception.object_model.
  profile_for` has **no distinct `op_class` row for any aircraft type** today (confirmed directly by
  the implementer, re-confirmed by the pinning table above) — every Mi-24P/MiG-21/L-39/etc. entry
  resolves to the same default bucket. This means `type_prior`'s own-side/enemy-side "aircraft-only"
  rows (the exact rows Flaming Aleppo's explore notes flagged as useful: "only own: MiG-21, L-39,
  Mi-24P, Mi-8") carry **no real identification signal yet**. Any future plan that designs the
  `type_prior` consumer needs this as a known precondition, not a surprise found mid-build — worth a
  body-layer `op_class` table addition before (or as part of) that future plan, not before this one
  merges.
- **The identification consumer itself remains unbuilt and undesigned**, deliberately (plan's own
  "How far Petrovich's data travels" section) — this DoD does not treat that as a gap in *this*
  plan; it is explicitly out of scope here.
- **Three open brief-format questions, found while verifying the render, not yet put to the user**:
  (a) loadout renders as raw DCS `CLSID` strings (`unit.payload.pylons[*].CLSID`), not weapon names —
  already a named, accepted gap (plan Risks, "a later lookup table is a pure addition"); (b)
  `render_pilot_briefing` prints the same `flight_line` string **twice** — once under the top
  Mission/Flight/Route block, once under the "start date-time/side/flight/task" block
  (`service/briefing_text.py:69` and `:101`) — this mirrors the explore-notes' own two-section
  worked layout (a "Flight" line and a separate "my flight" line from the raw DCS screen), but the
  implementation renders the *identical* string in both places rather than the two differently-
  worded lines the user's own worked example shows ("1 * Mi-8 callsign 800" vs. "Mi-8 x 1") — worth
  asking the user whether the literal duplication reads right or should differ; (c) wind at 8000 m
  is rendered whenever the file defines that level (`briefing_facts.py`'s `at8000` constant), but
  the user's own worked DCS-briefing-screen example only showed ground and 2000 m — unclear whether
  the DCS screen simply didn't have an 8000 m entry in that mission, or whether 8000 m is meant to
  be left off entirely. None of these three block merge; they are concrete, answerable questions for
  the next live session, carried on the test card below rather than guessed at here.

### Acceptance boundary — what these fixtures structurally cannot reach

Two real sample `.miz` files plus synthetic fixtures prove the deterministic code (parsing,
filtering, type-prior, facts, territory geometry, rendering) and the model path against a fake
Ollama HTTP double. They **cannot** reach:

- Whether the MI console's autostart hook actually fires correctly on a real DCS mission start and
  prints the brief at the right moment (BL-15's own concern, not re-tested here).
- The real `inkling-2-mini` model's actual narrative output — only a scripted fake double is
  exercised in the test suite; Stage 5's prompt/schema design is sound on paper and against the fake,
  not against what the live model actually says on these two real briefing texts.
- Whether the fixed-template brief, as printed to a real terminal over the MI console's actual
  stdout, reads the way the pilot wants at the controls — line wrapping, length, whether the
  duplicated "Flight" line above reads as redundant rather than intentional.
- The real interactive console Q&A loop typed by a human pilot under time pressure, including the
  legend question's actual answerability against the real F10 map (fixtures assert the *shape* of
  the question, not a human's experience answering it).
- Cross-machine LAN behaviour (Mac MI service ↔ Windows DCS/body-layer) for this specific change —
  BL-15's own plumbing, unchanged here, but not re-exercised end to end by this DoD.
- Whether a real mission restart, in-game, actually re-runs a stale pre-change reading end to end
  (model call included) rather than just the `has_reading`/`state_of` decision I verified directly
  above against real stale files.

### Verdict

**PASSED.**

Acceptance testing: **PENDING (live)** — requires the user's Mac (Ollama) and a DCS mission start,
neither available to this agent. Published as a test card (below), `#needs-flight` on the roadmap
entry. Per root `CLAUDE.md` "Workflow" (2026-10-26 direction), this does not gate the merge.
