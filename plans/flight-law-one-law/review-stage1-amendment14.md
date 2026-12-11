# Review: BL-B154 amendment 14 build (Stage 7, slow flight and hover)

DCS World video game add-on; the simulated Mi-24P. Reviewed commit `98dbce01` on
`feature/bl-b154-one-law` (diff `d4a4532e..98dbce01`, one commit; `d4a4532e` and its parent are
main-loop testing-aid edits to `body-layer/tools/flight_test.py`, out of scope here) against
`plans/flight-law-one-law/plan.md` section 1.25 (including "The lowering's sink bound (U105...)"
paragraph after D14-7), the "Amendment 14 answered 2026-12-11" decisions (U104–U106), the explore
answers after 1.24, `plans/flight-law-one-law/alignment.md` "Amendment 14, 2026-12-11", and the
build record in `plans/flight-law-one-law/implementation-stage1.md` ("Amendment 14 build").

### Review Summary

The build carries today's law's hover/slow-flight content into the one law behind λ, as the user
directed ("the older law ... did hover and slow speed behaviour well. Use that as reference"),
and answers U104–U106 as decided. Every deviation from the plan's literal text is disclosed in
"Built differently from the plan, with the reason" in `implementation-stage1.md`, and each one I
traced in the code is a genuine, well-grounded correction — not scope drift:

- **The ground clause of the speed-up trigger (D14-8c) reads `floor_binding`/`terrain_binding`**,
  not `a_need > 0` as the plan's prose said. `a_need`/`floor_need` is positive on *any* sink at any
  height, so the plan's literal clause would have fired at 500 m AGL on the bench's first run — a
  goal, not a real protective need. Reading the *binding* flag instead (the need's bound actually
  constraining the solve) is exactly "a need must be real before it is acted on" (root `CLAUDE.md`,
  "Sane values, always"). Correct fix, correctly reasoned.
- **The speed-up's forward acceleration takes no lift share** (`slack_targets`, D14-8). Not in the
  plan, but without it the toy "never sped up" — with the pedal line holding the collective, the
  acceleration-sharing mechanism (1.4) took the forward ask away to feed the climb, so the one
  mechanism built to restore pedal authority could starve itself forever. The fix mirrors existing
  precedent (D10-3's ground-slowing exemption) rather than inventing a new mechanism, and ranks
  controllability above the routine profile exactly as the invariant requires.
- **`sink_room` reads the sink the collective is heading for** (`−w − a_u / lift_per_vs(IAS)`),
  not the sink *now*, and **the sink bound at rest is 2.0 m/s, not the plan prose's 2.5 m/s.**
  Both are improvements on the plan's literal text, not weakenings of U105: the plan's own alignment
  check (Finding 1) flagged that a height-band gate alone does not bound the resulting sink *rate*,
  and asked whether the sink-by-speed table was really wired to the pedal line's effect or only
  gated the trigger. The build answers that concretely: `sink_room` reads a *predicted* sink
  (justified because sink keeps growing for ~1/`lift_per_vs` seconds after the collective stops —
  measured on the bench, 2.85 m/s against a 2.0 m/s bound using "now", 2.003 m/s using the
  prediction) and the bound it checks against is `vrs_tight_max_descent_mps` (2.0 m/s at rest, the
  height row's own existing table — the same old-law VRS limit the task description names: 2 m/s at
  hover). The plan prose's 2.5 is simply wrong against the table it says it reuses; the code is
  right. Test (cq) (`test_cq_the_pedal_on_its_stop_never_sinks_past_the_bound`) asserts the 2.0
  bound directly and includes the counterfactual (`sink_room` forced to 1 → 2.86 m/s, i.e. the
  bound does real work). This resolves the alignment check's open Finding 1 and does so in the
  user's favour (tighter, not looser, than the plan's own number) — see "Optional Refinements"
  for the one place this now needs a documentation correction.
- **The schema gains `fc_law_kind`** (`aircraft-layer/src/schema/flight_control.py`,
  `body-layer`'s `FlightControlState`), against plan (8)'s "not touched: the wire and the schema."
  Checked: `fc_law_kind` is an **existing wire field** (present in `flight_control.lua` since an
  earlier BL-B154 stage, per `aircraft-layer/CLAUDE.md`'s own stage-0 account) that was simply
  never parsed into the schema. This amendment needed it to tell the one law's speed-up apart from
  today's law's pedal-ease on the `pedal_binding` status bit (otherwise today's law would speak the
  new hover line at cruise — a real, named defect, "the 2026-11-29 defect"). Adding the parse for
  an already-existing field is a correct, minimal exception to the letter of plan (8), consistent
  with its spirit ("no new field").
- **The take measures the sideslip trim at any λ**, not only at λ = 1 as first built. The narrower
  gate caused a visible defect (a take at 60 km/h started the heading plan 4.5° off the nose and
  rolled 0.019 in a step) and is caught by test (cu). The *ongoing* trim learners correctly keep the
  λ = 1 gate the plan specifies (confirmed at `flight_law_one.lua:1843`, `:1854`) — only the
  one-time take measurement was loosened, and that's the right scope for the fix.
- **(co)'s "no overshoot past 2°" is `xfail(strict=True)`**, with the actual numbers in the reason
  string (2.13°/2.23° at the toy's damping) and an explicit pointer to card 12 B2 as the real-flight
  check. This is the right way to carry a known, measured gap through review without hiding it —
  `strict=True` means the test breaks loudly if the xfail is accidentally fixed or regresses
  further, and the toy is declared "sanity only" per existing project direction.
- **Existing tests edited** are each named and minimal, each forced by a stated decision (D14-1
  superseding D13-1's bound, the ramp's own name, trailing trace fields, key counts) — I spot-
  checked the diff and found nothing beyond what the implementation record claims.

**Digest and seam checks, verified directly (not just trusted from the record):**
- `min_take_ias_kmh` default is still **100 km/h** (`flight_profile.lua:1174`) — the take seam is
  untouched in this build, as D14-1 specifies; its move to 0 is deferred to "after card 12 part B."
- With `slow = 0`, the law is bit-for-bit the law of 1.23: `test_cl_slow_off_is_the_law_of_1_23_and_at_80_and_up_nothing_moves`
  checks three pre-existing scenario digests (`_DIGEST9`, `_DIGEST12`, `_DIGEST10A`) plus a new one
  (`_DIGEST14`) against a recorded hash from the pre-amendment-14 tip (`e41def36`), both with
  `slow=0` and with the shipped profile at/above 80 km/h. I read this test in full; it does what the
  record claims.
- `decide_pedal_binding_speech`'s restructuring (body-layer) preserves today's law's exact old
  behaviour (silent at/above 25 km/h ground speed) on the `law_kind != "one"` branch, and only the
  one-law branch gained the "speaks above 25 km/h too" behaviour D14-8 calls for. Both `ground` and
  `speed_goal_kmh` are `math.isfinite`-checked before use, satisfying the standing float-parse rule.

**Checks run** (both subprojects' venvs symlinked from the main checkout for this review, never
staged, and present only in this worktree):
- `aircraft-layer`: `ruff format --check` / `ruff check` clean; `mypy --strict src` clean (32
  files); `mypy --strict tools/replay_one_law.py` clean; `fast-tests.sh aircraft-layer` →
  **2281 passed, 18 xfailed** (matches the implementation record exactly).
- `body-layer`: `ruff format --check` / `ruff check` clean; `mypy --strict src` clean (102 files);
  `fast-tests.sh body-layer` → **2963 passed, 4 xfailed** (matches); `test_flight_authority.py`
  alone → **138 passed** (matches).

### Required Fixes

None.

### Optional Refinements

- **Card 12 B6's printed go-criterion ("sink never over 2.5 m/s", plan.md 1.25 (7)) and the "The
  lowering's sink bound" paragraph's stated figure (2.5 m/s at hover) don't match the actual
  enforced bound, 2.0 m/s** (`vrs_tight_max_descent_mps`, the height row's own existing table,
  confirmed read directly and confirmed by test (cq)). This isn't a safety gap — the built bound is
  *tighter* than the plan's stated number, so B6 will still pass on a sink that never exceeds the
  real 2.0 m/s limit — but it's worth correcting the plan prose before the user flies card 12,
  since B6 is the user's own acceptance criterion and reading "2.5" while the law actually holds
  "2.0" could cause confusion if the flown number lands between the two. A one-line fix to the plan
  text (not the code), whenever is convenient before that card is flown.

### Verdict

APPROVED

### Review Confidence

Full read. Read plan section 1.25 in full, the alignment.md "Amendment 14" section and its
"Whole-plan check," the full "Amendment 14 build" entry in implementation-stage1.md, and the
relevant Lua (`flight_law_one.lua`'s `band_hold`/`sink_room`/`line_ped`/`collective_rates`/
`slack_targets`/`step_yaw_out`/`init_at_take`) and Python (`schema/flight_control.py`,
`belief/flight_authority.py`, the `body.py` call-site reorder) diffs directly against the plan and
the implementation record's own claims, rather than trusting the record alone. Spot-checked (not
exhaustively read) the test-file diff for the "existing tests edited" list and the toy-plant
changes; these matched the record everywhere sampled. Did not re-derive the toy's numeric constants
(n_d, kap, n_r, n_b) from first principles — the record states the toy is "sanity only" and the
real proof is card 12, which has not yet been flown.
