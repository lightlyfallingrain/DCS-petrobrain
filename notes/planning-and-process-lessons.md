# Planning & Process Lessons

- **A plan whose own workflow is "ship a small user-approved change, commit, move to the next
  one" structurally skips pausing to update that plan's own build log and module listing — three
  occurrences in a row is a process signal, not three unrelated reviewer catches.**
  `plans/rc3-chart-measuring/implementation.md` (and, once a stage added a new module,
  `raster-chart-viewer/CLAUDE.md`'s Testing/Structure listing) went stale after the live-feedback
  round on the ruler stage, then again on the harppi stage ("the backfill did not make the
  pattern stop recurring on later batches"), then again on the rose stage — caught and backfilled
  by Reviewer as a Required Fix each time, which fixes that one batch and not the next one. The
  honest fix isn't a fourth required-fix line: it's either folding the doc update into the same
  commit as the behaviour it describes, or a mechanical check scoped to the plan's own
  `implementation.md`/`CLAUDE.md` pair. Worth watching for on any plan that follows this same
  "approve live, commit immediately, move on" rhythm rather than a staged plan/review/implement
  cycle (`plans/rc3-chart-measuring/review-compass-rose.md`, reviewer agent memory
  `project_rc3_rose_implementation_log_gap_third_recurrence.md`).

- **A trigger precondition phrased as "A was not seen this poll" (`A.last_seen_sim < now`) is nearly tautological, because any candidate a gate match is comparing against necessarily has an earlier timestamp than the percept now being matched — it is true of essentially every gate match by construction, not a narrowing condition at all.** BL-B111's plan wrote the expected-area-look trigger this way, intending "a remembered group he can't see right now"; wired literally it fired on all 18 gate matches of a contact tracked continuously through the gate at 1 s polls, breaking two pre-existing drift tests. The honest fix compared against a *window* instead of a point-in-time ordering — "not seen within one gaze dwell" (`now - last_seen_sim > FOCUS_DWELL_S`) — which is false for continuous tracking and true only once a real gap has elapsed. Lesson: any precondition of the shape "X's last update time is before Y's" is checking causality, not recency, and will read as a real filter while passing on every case; a time-based gate needs a duration threshold, not an ordering comparison (`plans/expected-area-look/plan.md`'s 2026-11-11 amendment, `implementation.md` Pass 1's "central finding").

- **A "declared known state" that overrides a derived decay reading (e.g. forcibly rewinding a belief's own "last seen" timestamp to mark it newly lost) is a pattern worth naming on first use, because the next feature that needs the same thing will otherwise reinvent it with a different, undiscoverable shape.** BL-B111's `ContactStore.mark_lost_now` rewinds a contact's `last_seen_sim` so its certainty decay reads as freshly lost rather than gradually decaying from its true last sighting — correct for "A's expected place was checked and found empty, so he now believes it is gone," but a real, deliberate falsification of a derived field that a future reader could easily mistake for a bug. Flag this pattern explicitly (in `STRUCTURE.md` or a code comment at the write site) the first time a feature needs to force a decayed/derived value to a specific state rather than merely recording a new observation (`plans/expected-area-look/implementation.md`, "Notable Discoveries").

- **When a fixture is fixed by switching from a filtered accessor to the unfiltered one, check whether production code still reads the filtered accessor on that same object — not just whether the test's final assertion reads correctly.** BL-12 Stage 1 narrowed `GroupStore.groups` to "currently observed"; a fixture that injected a `Group` directly (bypassing `reconcile`) lost visibility under the new filter, and was "fixed" by reading `store.remembered_groups` (the unfiltered superset) in the assertion instead. But `CalloutScheduler.tick`'s group-disclosure loop — the actual mechanism the test exists to exercise — iterates `store.groups`, so the loop body never ran for that group; mutation-testing the suppression check it was meant to pin (`return frozenset()` in place of the real check) left the test green. The rewritten assertion was true for a reason unrelated to the mechanism under test. Verify by mutation whenever a fixture dodges a narrowing by switching accessors (`plans/group-contact-identity/review.md`, Stage 1 round).

- **A finding's own suggested fix is a claim to measure, not a spec to implement — print the quantity the fix would test and the threshold it would test against, at the exact edge the defect occurs, before adopting it.** `BL-B58`'s filed option 3 ("exclude a newly-added member whose own gap fails the pair backstop") was accepted by the user over two alternatives on the strength of its description — but the absorbing edge was measured at 81.9 m against an 88.0 m backstop: it already passes, so the proposed re-check is a no-op. Two further candidates (a cluster-extent bound; any tick-local displacement test) failed the same way once measured: extent is identical between the correct and corrupted cluster, and the corrupted position persists across ticks rather than being tick-local. A defect description earns authority from being measured; its proposed remedy usually isn't, and inherits that authority by sitting next to it (`plans/group-cohesion-admission-gate/`, Architect pass).

- **A log claiming a decision's scope is not evidence the decision was built — check the code, not the implementation log's own stage-boundary claim.** BR-2's plan accepted U4 ("fold `BR-B2`/`BR-B3`'s fixes into Stage 2") verbatim, and Stage 0's implementation log correctly deferred the fix ("out of scope for Stage 0... folding into Stage 2 is U4"). Stage 2's own log then made no mention of either backlog item at all, and a NEEDS-REVISION review round passed without raising it — the deferral note was simply never revisited at the stage it named itself for. Only Security's deep analysis caught it, by reading the two call sites directly (`server.py`'s still-unguarded `Content-Length`, `ollama_client.py`'s still-uncapped `response.read()`) rather than trusting that an accepted "yes" plus a stage-numbered deferral note meant the diff existed. The failure direction is the mirror of the already-recorded "accepted debt is only accepted once its unblock condition has been executed" lesson above: there the unblock command existed but had never been run; here the backlog items already had IDs and an accepted fix, and the gap was that acceptance never produced a diff at all (`plans/brain-tool-calls/security-review.md`, "BR-B2 / BR-B3 — status, and a process gap worth naming").

- **A no-evidence trust granted to a single-candidate case (a bare pronoun that deterministically resolves to one referent) does not generalise to the same mechanism once its input can hold two or more candidates with equal footing — re-derive the analogy, don't extend it by similarity of shape.** BR-2's header-seeded "recently mentioned contact" offer was built on the reasoning that it deserved the same no-evidence trust `[[BL-B102]]`'s bare pronoun referent already gets. That holds exactly while the header offers one contact — there is no "which one did it pick" question to ask evidence of, because the referent mechanism never makes a choice. The header, unlike the pronoun, can and does offer multiple genuine candidates, and the implementation silently skipped the ambiguity-evidence check for all of them, not just the single-candidate case the analogy was true for. The plan's own acceptance case (two header-offered contacts, no `because` field) would have validated the wrong one exactly as readily as the right one. General form: an exemption granted because "this is the same shape as an already-trusted mechanism" needs re-checking at the exact point where the input's cardinality can grow past what made the original mechanism trustworthy — the exemption was keyed on the wrong invariant (`plans/brain-tool-calls/review.md` Required Fix).

- **Capping a list for display after a per-item enrichment step pays the enrichment cost on every item the filter admits, not on the items actually shown — the fix is moving where the cap applies, not adding a faster enrichment.** BR-2's two brain-tool adapters called the same `belief.tools.find_contact`/`get_contacts` the phrasebook's `report_all` already uses, which filters, sorts, enriches every admitted contact (world-model `describe_position` + `terrain_divide_qualifier`), and only then hands the result to a 5-item display cap — discarding the enrichment work on everything past the first 5 rather than skipping it. At a realistic 132–142-contact sortie scene, that is 8–18 s mean (up to a measured 30–66 s tail) of the cost paid on units nobody will ever hear about, now reachable on the brain's own model-driven judgement every addressed turn rather than only when the pilot deliberately asks "report everything." The fix threaded an optional `limit` parameter through the two lower-level functions, applied after the existing sort and before the enrichment comprehension, with `None` leaving every other caller byte-for-byte unchanged — the identical shape the sibling `crew-query-path` finding (`project_report_query_enrichment_dominates`) had already identified as MONITOR-only because its fix was entangled with shared slot-filtering logic; BR-2's two call sites had no such entanglement, so "cap before enriching, not after" shipped directly rather than waiting on an architecture decision (`plans/brain-tool-calls/performance-review.md`).

- **A guard stated as a plan sentence with more than one clause ("no heading *or* bearing") has to be checked against every rendering branch the sentence names, not just the branch the implementation log's commit message discusses.** BL-12 Stage 4's extent guard suppressed the spoken heading clause but left a second, pre-existing clause (clock/range bearing) in the same render function unconditional — invisible from the committed test, which supplied no `EnrichmentContext` and so never reached that second clause at all, making "gated" and "never ran" indistinguishable from the test alone. Caught only by constructing the plan's own over-wide scene with real enrichment supplied and reading the actual rendered string (`plans/group-contact-identity/review.md`, Stage 4 round 1).

- **Plan "Affected Modules" sections can become stale if locked decisions are made after the list is drafted.** M7's initial "Affected Modules" list named `src/build/ingest_terrain.py` for SRTM-related work, written before the plan's Locked Decision 5 ("M6's ridge/valley classifier is explicitly NOT rerun here") was finalized. The explicit lockout made the named reference stale, but the reference remained in the plan text — Implementer correctly treated the explicit lockout as authoritative and did not touch `src/terrain/`. Lesson: after freezing a plan with locked decisions, do a final pass over the "Affected Modules" section to remove any stale references introduced by the later constraints, or accept a note explaining the divergence (M7 Stage 2 implementation discovery).

- **Commit boundaries are not always obvious in a multi-stage feature branch.** M7's Stage 3 implementation (control-point validation) was coded into existence but not committed to the branch immediately; Stage 4's implementation caught it during testing and prompted a commit. The delay didn't cause a defect, but it meant a single `git log` read across the branch didn't show complete Stage 3 work until Stage 4 was reviewed. Lesson: commit each feature stage as soon as its tests pass and checks clear, not when "the next stage makes sense to combine." Per-stage commits give Reviewer/DoD/future-sessions better visibility into the incremental development (M7 implementation timeline note).

- **Full-rebuild-only pipeline architecture should be surfaced during Architect's planning phase, not discovered as a gap during DoD acceptance testing.** M7's user raised a real architectural limitation ("destructive full-rebuild" per `build_region`'s current design) during DoD acceptance testing, after code and tests were complete. The user explicitly deferred it as not blocking M7, but the discovery pattern is worth noting: for future multi-stage pipeline features, Architect should explicitly ask "will the user want to run individual stages incrementally, or always full-rebuild?" and document the answer in the plan's constraints section. This surfaces the question when scoping is still cheap, not when implementation is done (M7 DoD acceptance-testing finding).

- **Never undo a live-patch-and-revert sanity check with `git checkout -- <tracked file>` if that file carries unstaged work.** Proving a new tripwire test actually fails on a reverted implementation (patch a constant/behavior, run the test, confirm red, then undo) is good practice — but `git checkout --` on a file with unstaged edits silently discards everything back to `HEAD`, not just the temporary patch. Happened live during binocular-optic Stage 3b: all of `optic_policy.py`'s Stage 3b edits were lost this way and had to be reconstructed from memory of the diff — the file looked "restored" (green tests) but was actually reverted past the pre-patch state. Use a scratch copy instead (`cp file /tmp/backup`, patch, test, `cp /tmp/backup file`) for this class of check, unconditionally (binocular-optic Stage 3b implementation, 2026-09-23).

- **A verification/inspection tool that doesn't exercise the real code path proves nothing about
  it, even when its output looks plausible for weeks.** `world-model/tools/inspect_terrain.py`
  rendered `comp.points` — the raw traced skeleton before smoothing or decimation — while the
  pipeline actually stored Chaikin-smoothed, later decimated `feature.geometry`. Every landform
  judgement call this project made by eye (including the 2026-10-01 "choose geomorphons" decision
  and the 2026-10-02 acceptance renders) was looking at something other than what the store held.
  Caught only when the relief-gate/decimation fix needed a render that matched the real output
  (`fix/landform-relief-gate`, 2026-10-04). Lesson: an inspection tool that reimplements "roughly
  what the pipeline does" instead of calling the pipeline's own functions is a liability that
  compounds the longer it goes unnoticed, because each use builds more confidence in the wrong
  picture.

- **A safety/deviation check can fail *toward* safety and still be a real defect.** An early
  version of `terrain.features._decimate_for_storage`'s deviation guard measured each original
  point against only the one decimated segment a windowing shortcut assigned it to, rather than
  the whole decimated polyline — this *overstated* true deviation by up to 5x on real traced
  lines near a genuine turn, so it never let through a decimation it should have rejected, it just
  rejected almost every decimation outright, neutering the fix while looking conservative. The
  check's own tests all passed throughout, because "never exceeds the cap" was never false — it
  was caught only by noticing an unrelated number (the real built output's point-density
  reduction) stayed far below the expected ~37x. Lesson: a safety check passing tells you it is
  safe, not that the thing it's supposed to enable is actually happening — verify the feature's
  own effect size independently, not just that its guard never trips (`fix/landform-relief-gate`,
  2026-10-04).

- **An approved plan can be wrong in a way only real data shows.** `contact-report-flood`'s plan
  specified a `CONTACT_DETECTED` suppression check ("suppress if any other not-yet-`lost`,
  plausibly-same contact exists") that reads correctly and passed Architect review. Implemented
  literally, it has a failure mode no synthetic fixture caught: when N contacts are founded in the
  *same poll* and are pairwise plausibly-same, each sees every other as a live peer and suppresses
  — a 4-vehicle cluster founded together produced zero spoken lines, directly violating the plan's
  own stated acceptance bound. Found only by running the real scheduler against a real sortie
  snapshot; the fix (exclude same-poll peers) cost one boolean clause. General shape: any "does
  another live X already exist" dedup check scored once per batch must explicitly exclude peers
  from the *same* batch unless the guarded-against mechanism can originate within one batch — a
  hand-picked fixture with contacts founded on different polls will never exercise this. Second
  time in one week real data overturned a design that had already passed review (see the
  geomorphons deviation-check entry above) — a pattern worth treating as recurring rather than
  isolated (`plans/contact-report-flood/plan.md`, `implementation.md`).
- **When a public constant changes shape (e.g. int → dict-keyed-by-theatre), grep every real call
  site of the functions that read it, not just the plan's named "Affected Modules" list — tests
  that call the function directly are easy to miss alongside the ones that only monkeypatch it.**
  `multi-theatre-afghanistan`'s plan named the three pipeline tests that monkeypatch
  `parse_towns_lua`/`parse_beacons_lua`'s now-dict `EXPECTED_*_COUNT` constants, but missed
  `test_towns_lua.py`/`test_beacons_lua.py`, which call the real parsers directly and
  `monkeypatch.setattr` the old bare-int constant — a pattern that would have silently replaced
  the new dict with an int rather than failing loudly. Caught by grepping every call site across
  both `src/` and `tests/` before starting, not by trusting the plan's own list.

- **A plan's "context already established" section (meant to avoid re-deriving prior findings)
  can itself overstate how far existing wiring actually reaches — verify the real consumer
  function before treating the plan's forward-reference as confirmed.** `multi-theatre-
  afghanistan`'s plan stated the mission-interpreter `theatre` field "carries through to ... the
  runtime artifact body-layer already loads at startup ... → `load_mission_understanding`",
  reading as if that function already parsed it. It did not — the field existed in the JSON
  artifact, but body-layer's own loader only ever parsed `phases`/`route`; the Stage 5 code to
  read `theatre` had to be written, not merely wired through. The plan's own Stage 5 prose
  already assumed this field would be readable, so the gap was implemented in scope rather than
  escalated, but it would have been worth catching before implementation began by actually
  reading `mission_phase.py` rather than trusting the context section's forward-reference.

- **Accepted debt is only accepted once its unblock condition has been *executed*.** A declined
  review fix can be the right call and still leave the project worse off, if the escape route it
  names has never been run. `doc-provenance-gate.sh` was deliberately left unwired with a
  carefully-argued comment, a reproducible counterfactual measurement, and an explicit exit — *"one
  command, `.claude/scripts/doc-provenance-refresh.sh`, when the document-graph work unpauses."*
  Running that command aborts `rc=1` on its first validated citation and writes nothing, so the
  condition could never have been met as written; the debt was recorded as temporary while being
  permanent. The reasoning for a departure gets scrutinised because it is an argument; the
  one-line remedy attached to it reads as housekeeping and gets none. **Run the unblock command at
  the moment the debt is accepted, and paste what it did** — the cost is one command, against a
  caveat that otherwise expires silently (`plans/obsidian-links-and-tags/dod-check.md` §2).

- **Generalising a hardcoded scope has two halves — discovery and resolution — and fixing one
  reads as fixing both.** `doc_provenance.py`'s entry *discovery* was widened from a hardcoded
  `audio-adapter/ROADMAP` to all seven split directories, verified by a measured 22→245 entry
  count; the same file's *path resolution* kept `f"audio-adapter/research/{filename}"` as the
  default for a bare `research/<file>.md` citation, so 17 citations now resolve confidently into
  the wrong subproject. The widened half makes the symptom appear only *after* the fix, which
  invites reading it as a new defect rather than the old one's remainder. When removing a
  hardcoded scope, grep the whole module for the literal rather than the function — and where a
  bare basename could exist under more than one subproject (`2026-10-05-security-audit.md` does),
  a fixed prefix is unfixable by any default: it has to resolve relative to the citing document
  and reject the ambiguous case rather than guess (`plans/obsidian-links-and-tags/dod-check.md`
  §2c).

- **A plan's own cost table can cite the wrong column of its own measured data and still read as internally consistent — check which depth the caller actually requests, not which depth the headline number assumes.** `group-collapse`'s plan multiplied a realistic roster size by the *group*-depth (shallowest) column of its own measured per-member cost table to produce "~5 µs/tick shallow," but the push-path caller it was describing actually requests *sub-class* depth, a different column 5–47x larger. The arithmetic was self-consistent and the conclusion ("depth is affordable") still held at the correct figure, but the understated number would have been cited later as headroom that does not exist. Caught by Performance Review re-deriving the figure from the same measured table rather than trusting the plan's own multiplication (`plans/group-collapse/performance-review.md`, `plans/group-collapse/plan.md` §1 correction note). Same failure shape as the forest-occlusion poll-rate bullet above — a plan's numeric claim needs its inputs checked against the actual call site/constant, not just checked for internal arithmetic consistency.

- **A number cited from a docstring's neighbouring paragraph is not the same claim as the number the code path actually computes — recompute `size_m / threshold` directly rather than reusing a nearby figure that reads as though it answers the same question.** `visibility.py`'s own docstring carries "~9.3 km" as an unrelated S-300 atmospheric-limit observation, explicitly flagged there as not usable to bound the naked-eye presence threshold. It was nonetheless cited as that threshold's upper bound twice — once in `configurable-constants/review.md` (corrected in the same review, to ~2.3 km) and again in `emitter-visibility/review.md`'s own Required Fix #2 (corrected by the implementer, to 5469 m, the real `RESOLUTION_ANGULAR_RADIUS_RAD` bound). Both corrections required recomputing `size_m / threshold` from the live constant rather than trusting a figure that was adjacent to the right paragraph. A stale or borrowed number reads as more authoritative the more official-sounding its source sentence is — check what question it was actually answering, not just whether it looks like the answer to the question in front of you.

- **A free-form string field that is "self-description today" is only a discipline, not a guard, the moment something more convenient starts riding it — add a closed field instead, even when it costs one more assignment site.** `Observation.provenance`'s first production use was every value a project-chosen description string, which made widening it into `Percept` (an otherwise-truth-free boundary type) look safe by inspection. It was not: the field's *declared type* was unconstrained `str`, one existing value (`hybrid_source.py`'s `"...ambiguous_association"`) already carried internal pipeline detail rather than perception, and nothing mechanical would have stopped the next producer going further. The fix that held was a closed mapping (`Percept.emitter_kind`, `_EMITTER_KIND_BY_PROVENANCE.get(...)` with no override) rather than loosening the boundary test to match what had already crossed — confirmed by mutation twice (Reviewer's fix-pass, Security's deep analysis) that the restored guard is live, not a comment (`plans/emitter-visibility/review.md` Required Fix #1, `security.md` finding 3). When a boundary type's guard test needs editing to let a change through, that is usually the signal to narrow the field being added, not the test.

- **Retrofitting a "defer the speaking" mechanism onto several existing handlers can silently defer the action too, when a handler's side effect and its spoken acknowledgment were written as one step.** Voice-latency-instrumentation's Stage 6 added a shared `_speak_or_defer` helper so a positional readback waits for the channel to clear rather than speaking over another utterance; five of six handlers already resolved/acted unconditionally before rendering text, so wrapping only the render was safe. The sixth (`_handle_mark_target`) had always written the mission-memory mark and spoken its acknowledgment as adjacent lines in one method, and the first draft moved the *write* inside the deferred closure along with the text — so a pending entry dropped by a later refusal or mission reset discarded the mark the pilot asked for, not just its echo, with no error anywhere. Caught only by running the refusal/reset path and checking the write actually happened, not by reading the diff (`plans/voice-latency-instrumentation/review.md`, Required Fix 1). Lesson: when wrapping several existing handlers in a new defer mechanism, check each one's side effect independently — a handler whose action and acknowledgment look like one step is the one most likely to get bundled into the deferred half by accident.

- **A completeness/parity invariant drafted against an *inferred* structure for an external file can undercount by a whole term once the real structure is read — a plan that says "heads = handled + unhandled" is a guess about how many ways a unit can resolve, not a fact.** BL-B90 Stage 0's plan specified the effector-registry generator's fail-closed completeness check as two-way (every `elements[...]` head is either emitted or unhandled), written against `mi24p-command-surface.md`'s own prior inference about the real Lua file. Live recon (`aircraft-layer/research/2026-10-23-mi24p-clickabledata-forms.md`) found a third, large category the plan never considered: 235 of the file's 749 heads are post-assignment field *patches* on an already-defined element, not new definitions — a generator built strictly to the plan's two-way text would have silently misclassified all 235 as either spurious unhandled entries or an undercount. The fix was a third arithmetic term (`heads == handled + unhandled + patches`), caught before the real run rather than after. General shape: when a plan's "fails closed" invariant is written before the external format it checks has been read firsthand, treat the arithmetic itself as an open question for the recon pass to confirm or correct, not just the field names and helper list.

- **A plan's own illustrative code snippet is a sketch of the mechanism, not a literal spec for order-sensitive behaviour — when the plan says "the order must not change," trace the real file's actual order, don't transcribe the example.** `ac-b12-export-modules`'s plan sketched `LuaExportAfterNextFrame`'s post-split composition with the ownship and world-objects sends grouped as one call, ahead of the watched-args/payload/Petrovich pushes. The real pre-split file's order was different — ownship → watched_args → payload → world_objects → Petrovich — and load-bearing: a failed world-objects send could null the shared `client`, and following the snippet literally would have let that failure retroactively suppress watched-args/payload pushes that, in the original, had already gone out before world_objects was ever polled. The implementer caught it by re-reading the real file's call order rather than coding to the plan's own example, and split the illustrated single call into two (`send_ownship` + `send_world_objects`) to preserve it. The plan's own disclaimer ("illustrative only... the order must not change") is the tell: an example given alongside an order-preservation requirement is not itself authoritative over that order (`plans/ac-b12-export-modules/plan.md` "Load mechanism", `implementation.md` "Notable Discoveries").

- **"Two states are mutually exclusive by construction" is a claim about the precondition sets
  that reach each state, and has to be checked against both sets directly — a plan that
  reasons from the state names (`HVRT` can't also be `FLT`/`HVR`) can still be wrong if the
  *gates* that admit each caller accept an overlapping input.** BL-16 Stage P2's plan argued a
  heading/altitude/speed goal and an HVRT translate "cannot collide" because a wheel can't be in
  `HVRT` and `FLT`/`HVR` at once — true of the wheel's own mode, but `ai_pilot_goal_mode_ready`
  (the FLT/HVR goal channel's own readiness gate) and `_ai_pilot_hvrt_ready` (HVRT's) both accept
  `HVR`, so a player hovering with an active altitude goal who then says "left" gets both an
  `active_param` and an `hvrt_direction` set on the same message, pressing the same button codes
  in the same tick. Caught only by Reviewer reading the two gate functions side by side, not by
  re-deriving the state machine from its name. General shape: when a plan asserts exclusivity
  between two code paths from the *state names* involved, verify it by reading each path's own
  entry guard, not by trusting that the states themselves sound disjoint
  (`plans/flight-control/review-p2.md`, Required Fix 2).

- **A mutator that changes a field but forgets to bump the same object's own "has this changed"
  sequence number is invisible to every test that only checks the field, because the field is
  right — only the gate that decides whether to send it is wrong.** `set_hvrt_direction`/
  `clear_hvrt_direction` (BL-16 Stage P2) each wrote `AiPilotWheelGoal.hvrt_direction` correctly
  but did not bump `goal_seq`, the field `body.py`'s own wire-send guard
  (`final_goal.goal_seq != last_sent_seq`) actually gates on. The practical effect: saying "Hold"
  to cancel a translate would clear the belief-side field exactly as intended, and
  `Export.lua` would never learn about it — the goal channel reads as fixed in every unit test of
  `clear_hvrt_direction` alone, because none of them exercise the send gate, and only breaks at
  the `_apply_ai_pilot_wheel_goal` integration level. Found and fixed by the implementer while
  building an unrelated required fix, not by the original review. General shape: whenever a
  "send only on change" gate rides a single sequence/dirty field shared across several setters,
  every setter that changes state the gate is supposed to notice needs its own test at the
  integration level (does a message actually get sent), not just a unit test of the field it set
  (`plans/flight-control/review-p2.md`'s re-review, Fix 2).

- **A docstring claiming a tunable bound applies "unconditionally"/"regardless of X" is a per-branch claim, and per-key `lo`/`hi` bounds cannot verify it — this has now recurred three times under three different shapes.** X-T26 (`belief/decay.py`'s bare `assert OBSERVED_WINDOW_S < POSITION_HALF_LIFE_S`) and its recurrence on `9k113-narrow-search`/`BL-B85` (`SIGHT_STALL_COOLDOWN_S` reproducing the same import-time crash from one in-bounds key) were both *module-level assertions coupling two existing tunables*. `BL-B118`'s instance is the same failure in a cheaper-to-miss shape: two *new* constants in the same commit, where `ALTIMETER_QNH_MAX_STEP`'s own docstring said it "bounds any single write regardless of a bad gain estimate," but the clamp was wired into only one branch of an if/else — the no-gain-yet branch wrote `ALTIMETER_QNH_CALIBRATION_STEP` unclamped, and the two constants' declared `lo`/`hi` ranges (not just their defaults) could invert the intended ordering. All three instances were invisible to every test that ran at code defaults, and all three were caught by Reviewer, never earlier. Three occurrences in two months is a process signal, not a code-quality one: a plan that introduces (or extends) a tunable whose prose states a cross-branch or cross-key ordering should be required, at Architect or Implementer time, to either wire a `tuning._check_*_coupling` function or an inline clamp that makes the claim true by construction — not rediscovered by Reviewer reading every branch by hand each time (`plans/configurable-constants/plan.md`, `plans/9k113-narrow-search/`, `plans/bl16-qnh-mission-start/review.md`).

- **A Co-moving Fields table built by enumerating "every rule the plan itself introduces" can miss
  a pre-existing writer of the same shared field under a different name family, and even once the
  named sites are fixed, the field's own re-issue can still trip an arbitration rule that lives on
  a *different* field's write path.** BL-20 "fly to mark" (`plans/use-marks/review-fly.md`): the
  plan's table covered `turn_*`/`heading_*`/`level_*` rules, so it missed that `cbtm_break`/
  `axes_break_turn` (pre-existing, a different name family) wrote the same transition field
  without clearing `mark_flight_goal` — found only by grepping every writer of the underlying wire
  field directly, not by trusting the table's own rule list. Fixing those four sites still left a
  second gap: `hvrt_translate`/`hvrt_hold`/`hvrt_step` didn't clear it either, judged low-risk
  because "an HVRT translate isn't itself a heading/turn command" — true at the Python-field level,
  but `mark_flight_goal`'s automatic re-issue goes through the same `ai_pilot_goal_transition` →
  `request_goal` path a spoken heading command does, and `request_goal`'s own docstring states any
  new heading clears an outstanding HVRT translate — so the mark-flight driver silently ended a
  hover slide with no voice command and no readback. **General shape: audit a co-moving/standing
  field two ways, not one** — grep every writer of the underlying wire channel (not just the rules
  the plan names), and trace the field's own re-issue/driver forward through whatever applies it to
  the end of the chain, checking for an arbitration rule stated on the *other* field's write path.
