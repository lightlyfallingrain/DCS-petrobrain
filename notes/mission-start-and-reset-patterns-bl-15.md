# Mission Start & Reset Patterns (BL-15)

- **A dataclass field declared `field(default=X, init=False)` (a plain `default`, not
  `default_factory`) is never reset by re-invoking `__init__` on an existing instance.** Python's
  generated `__init__` only emits a `self.attr = X` assignment for an `init=False` field when the
  default is a *factory* — a plain default lives only as a class-level attribute, so once an
  instance attribute of the same name is set (shadowing it), calling `__init__()` again has no
  statement that touches it back. `field(default_factory=X, init=False)` does not have this trap —
  it always gets a fresh assignment. This matters for any "reset by re-invoking `__init__`"
  pattern: check every `init=False` field for a plain default before trusting the pattern covers
  it; a completeness test that poisons every field via `dataclasses.fields()` and diffs against a
  fresh instance (rather than a hand-written list of fields to check) is what catches this
  automatically (`plans/bl15-mission-start/implementation.md`, `review.md`).
- **The "re-invoke `__init__` to reset" pattern only gives a genuine completeness guarantee for
  classes whose constructor can be called with no/preservable-only arguments.** A class needing
  live collaborators it cannot re-synthesize (a database connection, a theatre string, a network
  client) has to fall back to a hand-picked list of attributes to clear directly — and a new
  dedup/counter field added to that class later has no test that would catch its omission from
  that list. Worth stating explicitly which classes in a reset mechanism get the strong guarantee
  and which get the weaker one, rather than letting "there's a reset test for this class too" read
  as equivalent coverage (`plans/bl15-mission-start/review.md`).
- **A closure or function parameter that captures a mutable piece of state by value (a `theatre`
  string, an open writer, a connection) goes stale the moment that state can change at runtime
  without the closure being rebuilt.** Safe while the value is set once at process start; becomes
  a live hazard the instant a feature adds a runtime mechanism to change it (here: theatre
  switching, log re-roll). The fix pattern is uniform — read the live field off its owning object
  at call time (`runner.theatre`, not a captured `theatre: str` parameter) rather than capturing a
  value — and the hunt for every instance has to be a grep of every reader of the field/writer in
  question, not just the ones a dispatching brief happens to name
  (`plans/bl15-mission-start/implementation.md`, `review.md`).
- **When a degrade/refusal mode is added, check every way the system can *speak* — not just every
  way it can be *commanded*.** A gate placed only on command-dispatch entry points (the ones a
  human operates) leaves any autonomous/proactive output path (a scheduled callout, an async
  reply drain) silently ungated, and whether that currently matters can depend on an invariant
  elsewhere in the call graph that nobody wrote down — which fails silently (no crash, no test
  red, just the system speaking about state that should have been wiped) the moment a future
  change reaches the degrade mode by a different path than the one that currently makes it safe
  (`plans/bl15-mission-start/review.md`).
- **DCS loads every mission from a temp copy it re-serialises, not the original file —
  byte-identity across a restart cannot be assumed even when the content is unchanged.**
  `DCS.getMissionFilename()` names the original (confirmed 5/5 probe starts), but the file DCS
  actually flies from (`lfs.tempdir() .. "tempMission.miz"`) has a different key order, dropped
  empty countries, added default fields, and overwritten `options` — so hashing the temp copy and
  hashing the original diverge even for the identical mission. A cache/reuse key keyed on
  "the file DCS is running" has to pick deliberately between *which* file supplies content (what
  DCS actually flies — the temp copy) and *which* file supplies the reuse key (stable across
  re-serialisation — the original); conflating the two breaks either the reuse guarantee or the
  "read what's actually flying" guarantee (`plans/bl15-mission-start/plan-stage2.md`, "The reuse
  key (U1) — REVISED", Stage 0 probe).
- **A risk judged "not worth filing" while a parser only ran offline from a CLI needs
  re-judging, not just re-citing, the moment that same code gets a network-facing caller.**
  A decompression-bomb guard on `.miz` zip-member reads was explicitly declined on
  2026-10-16 ("judged not worth it at current scope") when mission-interpreter only ran as an
  offline CLI a human invoked directly; BL-15 Stage 2 put the identical parser behind
  `PUT /missions/{key}`, a LAN-facing HTTP endpoint, and the same risk was re-filed for real
  (`[[MI-B5]]`) rather than assumed still covered by the old judgement. Exposure surface is part
  of a risk's acceptance, not a one-time property of the code — a milestone that moves existing
  code onto a new caller should re-ask every previously-declined finding on that code, not only
  review what the milestone itself added (`plans/bl15-mission-start/security-deep-analysis-stage2.md`,
  `[[MI-B2]]`, `[[MI-B5]]`).
- **A stored-reading "is this done" check and its own "load it" check can silently diverge on what
  "current" means, and only the first schema-version bump the mechanism ever survives proves it.**
  MI-7's `ReadingStore.has_reading` was a bare `Path.exists()`, while `load_reading` (the method the
  module's own docstring actually described the "not current" invariant for) correctly treated a
  mismatched `schema_version` as absent. Every caller that gated on "is this already done"
  (`RunManager.state_of`/`request_full`/`announce_mission_start`) used the first, unguarded method —
  invisible through MI-7's own prior history, because nothing had ever bumped the schema version
  before. The first real bump turned a pre-change stored reading into a permanent "done," silently
  served forever with an empty body, with no re-run ever queued. Two lessons: (1) when a module
  states an invariant ("a stale record is treated as absent"), grep every method that makes the
  same existence-shaped decision, not just the one whose docstring states it; (2) a mechanism that
  has never actually been exercised by the event it exists to handle (here: a schema bump) is
  unverified by construction, however long it has sat in the codebase looking correct
  (`plans/mi-briefing-reading/review-stages5-7.md`, Required Fix 1).
- **A give-up/timeout clock's anchor event has to match what the clock is actually meant to
  measure, and only a multi-sample test proves it does.** `BriefingState.resolving_since_wall` was
  set once, at the moment the full MI run was first requested, and never restarted — so it measured
  "time since the run was requested" (bounded by model run length, which can be minutes) when the
  constant it was checked against (`MI_UNREACHABLE_GIVE_UP_S`, 30 s) was meant to bound "time since
  the MI *service* last answered" (bounded by network/process health, not model speed). Found on a
  live sortie, not by a role pass: every pre-fix unit test exercised only one short-lived
  `status_result`, never a sequence of several spanning longer than the timeout, so the missing
  restart was invisible at the test level — the fix (`_apply_status_result` restarts the clock on
  every status answer while `state.phase == "running"`) needed a new test built specifically to
  span past the old bound. For any give-up/timeout/staleness clock: name explicitly which
  *recurring* event resets it (not just which event starts it), and write at least one test with
  several samples spanning longer than the bound (`plans/briefing-give-up-timer/review.md`).

- **A short grid reference typed on the brief page completes from WP0's zone and 100 km square** (MGRS shorthand and snail alike, `nav_edit`). A place in another UTM zone or square must be typed in full — in the synthetic test mission WP0 sat in 36S while ground 30 km away was in 37S, and the short form was (correctly) refused (`plans/bl-b12-iff/implementation.md`).
