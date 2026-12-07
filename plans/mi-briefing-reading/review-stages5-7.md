### Review Summary

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; everything
below concerns simulated game systems in a video game, nothing real.

Reviewed Stages 5–7 of `plans/mi-briefing-reading/plan.md` (MI-7) at `29c4904879d920debbbefbb268adcb914bcf7045`
(one commit, `29c49048`, implementation.md's "Stages 5-7" explains why it was not split further
than this — accepted, the five shared files named there genuinely are not independently
separable). Stages 1–4 were already reviewed and approved (`review-stages1-4.md`); this pass
covers Stage 5 (narrative), Stage 6 (territory geometry + legend question, U5), Stage 7 (fixed-
template brief), plus the two passthrough fixes implementation.md discloses as found during this
batch (`type_prior`/`briefing_facts`/`territory` threaded into `RuntimeMissionUnderstanding`,
`BriefingFacts.own_callsign`, `NavLeg` place names).

**Checked and matching the plan/explore-notes/alignment, in full:**

- **The main loop's "Group name: Springfield11" observation is not a defect.** Confirmed directly
  against Flaming Aleppo's real bytes: the Mission Editor's internal group name is
  `01-A-Mi-24P011`; `Unit.callsign` resolves to `{"1": 2, "2": 1, "3": 1, "name": "Springfield11"}`,
  and `_callsign_display`/`_own_callsign` correctly picks the `name` key. This matches the
  explore-notes' own worked layout verbatim: Rescue Angels' "my callsign: 800" is literally labelled
  "group name: 800" under "Take off and departure" on the DCS briefing screen itself — the field
  DCS calls "Group" is the callsign, not the Mission Editor's internal group id, in both missions.
  `_departure_lines`' `f"Group name: {own_callsign}"` is the correct rendering of that DCS
  convention, not a mix-up.
- **No leakage into the printed brief.** Grepped `service/briefing_text.py`/`service/runs.py`:
  neither reads `territory`/`type_prior`/`legend` at all. `render_pilot_briefing` only reads
  `BriefingFacts`/`BriefingNarrative` fields; `friendly_flights` is present on `BriefingFacts` but
  provably never read by the renderer (asserted by test, confirmed by code inspection).
- **Stage 5**: `prompts.py::_build_user_text` reads only `own_task_field = _SIDE_TASK_FIELDS.get(own_side)`
  — the other two sides' task text is never read, closing alignment Finding 1. The model's JSON
  schema forces `epistemic_status` to `INFERENCE`/`ASSUMPTION` only, and `synthesize.py`
  independently re-validates this (defense in depth) rather than trusting Ollama's structured-output
  enforcement. "The model produces no numbers" is enforced by instruction only (not mechanically
  checked) — consistent with the plan's own stated, accepted risk that Stage 5's prose is not
  cross-checked (U3).
- **Stage 6 geometry/legend**: `objects_in_scope` correctly scopes to `Common` + the own-coalition
  named layer (U2), visible objects only. Ran `candidate_legend_colours`/`extract_territory`
  directly against the real Flaming Aleppo file in this worktree: 10 filled areas / 2 lines / 6
  distinct legend colours, matching implementation.md's own "Notable Discoveries" count exactly.
  `rect`/`free`/`Line`/`oval` handling matches the plan's U5 geometry decision precisely (`oval`
  read, never emitted; the `RRGGBBAA` alpha-byte test excludes the zero-alpha reference rectangle).
  Every float parsed from the raw drawing dict goes through `_finite_float`, and a shape with any
  non-finite point is dropped whole, never partially emitted (`_relative_points_absolute`). The
  untested-on-real-data `angle≠0` rotation case the plan flagged as a risk now has a synthetic
  90°-rotation test exercising the formula.
- **MI console regressions**: `console.py`'s diff for this stage is purely additive
  (`legend_candidates` parameter, forwarded unchanged); the blank-line skip, typed-ahead discard,
  "done" header, mission-start announcement, and "using saved reading" printout are all untouched
  by this stage's changes (confirmed by direct diff and by re-running `_print_saved_reading`/
  `announce_mission_start` paths).
- **Comment pruning**: `schema/understanding.py`'s `purpose`/`task` → `narrative` replacement and
  `questions.py`'s `_detect_purpose_or_task_question` → `_detect_narrative_question`/
  `_detect_legend_questions` split both read as a clean prune — no dated quote, user-verbatim line,
  or `#:`-tagged tuning comment was removed; no boundary case silently lost (each removed case has a
  corresponding test in the new suite).
- **`type_prior`/`territory` passthrough**: `runtime/compact.py`/`compile.py` now carry
  `type_prior`/`briefing_facts`/`territory` straight through into `RuntimeMissionUnderstanding`,
  closing the gap implementation.md itself flags (without this, the plan's own "How far
  Petrovich's data travels" section would have been false for the pipeline as actually built) —
  confirmed by grep and by `test_runtime_compile.py`'s passthrough test.
- **Module independence**: grepped for any new `body_layer`/`body-layer` import — none; every hit is
  a comment or docstring cross-reference, same posture Stage 3 already established.
- **Checks**: `ruff format --check`, `ruff check`, `mypy --strict` (42 source files), the full
  `pytest` suite (217 passed, 4 skipped — the real-sample/live-Ollama-guarded tests), and
  `.claude/scripts/fast-tests.sh mission-interpreter` (195 passed, 4 skipped) all pass from inside
  this worktree. No leftover debug/TODO code in anything this stage touched.
- **Ledger** (`accepted-items-ledger.sh plans/mi-briefing-reading`): flags U1/U2/U4 as never named
  literally in `implementation.md`. Checked each by hand: U1 (Stage 3) and U4 (Stage 4) belong to
  the already-reviewed Stage 1–4 batch and were covered by `review-stages1-4.md`. U2 (Stage 6's
  drawing-layer scope) *is* this batch's territory and is in fact built correctly
  (`_SIDE_TO_LAYER_NAME`/`objects_in_scope`, confirmed above) — the gap is a literal-string omission
  in the implementation log, not a missing build. Noted as an optional fix, not a blocker.

### Required Fixes

1. **A stored reading from before this plan's `SCHEMA_VERSION` bump is reported "done" and silently
   renders a near-empty brief — it is never treated as "not current," and nothing re-runs it.**
   `service/store.py`'s own docstring states the invariant: "a stored reading whose own
   `schema_version` differs from this build's `schema.understanding.SCHEMA_VERSION` is not
   current... the caller treats that as 'run again'." That invariant is enforced only inside
   `ReadingStore.load_reading` (used by `server.py`'s `GET /readings/{key}` response's `"reading"`
   field). `ReadingStore.has_reading` — the method `RunManager.state_of`/`request_full`/the
   service's initial "is this key already done" check all actually gate on — is a bare
   `Path.exists()` check with no version awareness at all (`service/service_store.py`'s own test,
   `test_stale_schema_version_reading_is_not_current`, proves this explicitly: its own comment
   reads `assert store.has_reading(_VALID_KEY)  # file exists...` right next to asserting
   `load_reading` returns `None` for the same key). I reproduced the consequence directly in this
   worktree (`RunManager.request_full` against a hand-built pre-bump reading: `schema_version: 1`,
   no `briefing_facts`/`narrative` keys): `state` comes back `"done"`, and the printed output is
   `=== using saved reading... ===\n\n========================================\n` — an entirely
   empty body, no warning, no indication anything is stale, and no re-run ever queued. This is
   newly consequential, not purely theoretical: `SCHEMA_VERSION` went from 1→2 in this plan's own
   Stage 1 — the **first** version bump this mechanism has ever had to survive — and Stage 7's new
   fixed-template renderer (`render_pilot_briefing`) has no fallback for missing keys the way the
   retired generic key-value dump at least partially did (that renderer would have printed whatever
   `purpose`/`task` values were still on the old JSON; this one prints nothing). The plan's own
   Risks section states "`service/store.py` already treats a mismatched version as 'not current'
   (BL-15 Stage 1), so this is a correct, already-handled re-read" — demonstrated above to be true
   only for the one `load_reading` call site, not for the "is this already done" decision every
   other caller in this service actually makes. Fix: make `has_reading` (or its callers)
   schema-version-aware — the smallest change is `has_reading(key) = self.load_reading(key) is not
   None`, so every caller that already relies on "done" meaning "a *current* reading exists" gets
   that guarantee for free, and a stale reading is treated exactly like no reading at all (triggers
   a fresh run), matching the module's own stated contract. Add a test exercising `RunManager`
   (not just `ReadingStore` in isolation) against a pre-bump-shaped stored reading, since no
   existing test (`test_service_store.py`, `test_service_server.py`) covers this path together.

### Optional Refinements

- **Literal `U1`/`U2`/`U4` references in `implementation.md`.** The accepted-items ledger script
  flags these as never named by id in the implementation log (only `U3`/`U5` are). Functionally
  all three are built correctly (U1/U4 in the already-reviewed Stage 1–4 batch; U2 confirmed in
  this pass via `schema/territory.py`'s `_SIDE_TO_LAYER_NAME`/`objects_in_scope`). Naming them
  explicitly would make the ledger's mechanical check pass clean for a future reviewer without
  requiring the hand-trace this review did. (optional)
- **"Radio presets appended at the end" realised as the tail of one section, not a separate
  trailing section** (implementation.md's own Deviation #3) — a defensible reading of ambiguous
  plan wording, already disclosed and justified; no change requested. (optional, already
  self-reported)

### Verdict

NEEDS REVISION

### Review Confidence

Full read — plan.md (including both amendment sections), explore-notes.md, alignment.md,
plan-alignment.md, implementation.md (both passes), and every file this batch touched
(`schema/territory.py`, `player_intent/questions.py`, `player_intent/main.py`, `synth/prompts.py`,
`synth/synthesize.py`, `runtime/compact.py`/`compile.py`, `schema/briefing_facts.py`,
`service/briefing_text.py`, `service/runs.py`, `service/store.py`'s docstring change, and the new/
changed tests). Checks run from inside this worktree (`.venv` symlinked from the main checkout's
mission-interpreter venv, removed before handoff). Rendered the territory/legend extraction
directly against the real Flaming Aleppo `.miz` (via its absolute path in the main checkout,
read-only, nothing copied or committed) to verify the implementer's own reported counts. The
Required Fix above was reproduced directly in this worktree, not inferred from reading alone.

---

### Fix round, 2026-12-07

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; everything
below concerns simulated game systems in a video game, nothing real.

Reviewed the fix for Required Fix 1 above, commit `af25629e6cdf6e708813dca294c861ad95f60720`
(`feature/mi-briefing-reading`'s tip), described in `implementation.md`'s "Review fixes, Stages
5-7". `has_reading(key) = self.load_reading(key) is not None` -- exactly the shape suggested.

**Counterfactual, reproduced myself, not taken on the implementer's word:** reverted `has_reading`
to the bare `Path.exists()` check, ran `tests/test_service_runs.py` -- both new tests fail exactly
as the Required Fix predicted (`assert not True` on `has_reading`; `assert 'done' == 'queued'` on
`request_full`). Restored the one-line fix and confirmed by `shasum` that `store.py` matched its
committed content exactly (no stray diff). Re-ran green.

**Every caller checked, not just the ones implementation.md names:**

- `RunManager.state_of`/`request_full` (`service/runs.py:145,163`) and `announce_mission_start`
  (`:185`) -- all three gated on `has_reading`, all three now schema-aware. Confirmed by grep: no
  other call site exists.
- `server.py`'s `GET /readings/{key}` handler builds its response from `manager.state_of(key)`
  (now fixed) and a **second**, separate `store.load_reading(key)` call for the `"reading"` field
  (which was already schema-aware before this fix -- `load_reading` was never the buggy method).
  So a stale key now correctly surfaces as a non-`"done"` state with a `null` `"reading"` field
  over HTTP, not a mismatched pair.
- `body-layer/src/mission_reading_client.py` -- confirmed directly, not just by implementation.md's
  claim: it only reads the server's own `state`/`reading`/`route`/`reason` JSON fields back
  (`_parse_plain_route` and friends), no local existence check of its own. Nothing here needed to
  change, and nothing here relied on the old "exists means done" shortcut.
- `test_service_server.py`'s four `assert not store.has_reading(...)` calls (cancelled, three
  failure-reason cases) are unaffected -- a cancelled/failed run never writes `reading.json` at
  all, so `Path.exists()` and `load_reading(...) is not None` agree in every case those tests
  cover.

**Performance**: `has_reading` now reads and `json.loads`'s `reading.json` on every call, where it
previously was a bare stat. Call frequency is low by construction, not by luck -- `state_of` is
polled by `body-layer`'s `mission_reading_client.py` every `status_poll_interval_s` (2.0 s default)
only until a terminal state is reached (`_TERMINAL_STATES`), and `request_full`/
`announce_mission_start` fire once per mission (re)start, not per poll. `reading.json` is the
*compact* `RuntimeMissionUnderstanding` (`runtime/compact.py`), not the full `MissionUnderstanding`
(that is `understanding.json`, never touched by `has_reading`) -- a small file. **One real,
pre-existing inefficiency, not introduced by this fix**: `GET /readings/{key}`'s handler now reads
and parses `reading.json` twice per call (once inside `state_of`'s `has_reading`, once directly for
the `"reading"` field) where it read it once before (the old `has_reading` didn't touch the file).
At this call rate and file size this is not worth a required fix -- flagging as optional only.

**No caller relied on existence alone and got missed** -- the review's own "every caller" framing
held up under a second check with grep as the instrument, not memory.

**Checks**, run from inside this worktree (`.venv/bin/mypy`/`ruff`/`pytest`), `.venv` symlinked from
the main checkout's `mission-interpreter/.venv`, removed before handoff:

- `ruff format --check src tests` -- pass (65 files already formatted).
- `ruff check src tests` -- pass.
- `mypy --strict src` -- pass (42 source files).
- `.claude/scripts/fast-tests.sh mission-interpreter` -- 197 passed, 4 skipped.
- Full `pytest` (`fast-tests.sh --full`) -- 219 passed, 4 skipped, matching implementation.md's own
  reported count exactly (two more than the prior pass's 217, both new).

### Optional Refinements (fix round)

- **`GET /readings/{key}` parses `reading.json` twice per call** (once via `state_of`'s
  `has_reading`, once directly for the response's `"reading"` field) -- harmless at this call rate
  (2 s poll, small file, stops at a terminal state) but a one-line tidy (`server.py` could reuse
  one `load_reading` result for both) if anyone is in that function again. (optional)

### Verdict (fix round)

APPROVED

### Review Confidence (fix round)

Full read -- the fix diff (`store.py`, new `tests/test_service_runs.py`, implementation.md's new
section), `service/runs.py` (every `has_reading` call site), `server.py`'s `GET /readings/{key}`
handler, and `body-layer/src/mission_reading_client.py`'s read-side. Counterfactual revert/re-run/
restore performed directly in this worktree, not inferred from implementation.md's own account of
having done so.
