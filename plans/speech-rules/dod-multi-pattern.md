# Definition of Done: BL-17 multi-pattern (video game add-on; DCS World Mi-24P crew simulation)

Branch `feature/bl17-multi-pattern`. **Verdict scoped to tip `e1426b9f29a91596b17dddd70ed9227898f2e8e3`**
(the expected tip; worktree HEAD was `be565839` on entry, a strict ancestor, fast-forwarded with no
conflict — no code changes of my own). If the branch moves past this sha before merge, this
verdict is stale.

## Prerequisite reading

- `plans/speech-rules/plan-multi-pattern.md` (D21-D25, U25 — answered and its own outcome recorded:
  the "level off" proof was *rejected* by the real collision check, not accepted; the mechanism
  ships proven by unit tests regardless).
- `plans/speech-rules/implementation-multi-pattern.md`.
- `plans/speech-rules/review-multi-pattern.md` — Verdict (fix round): **APPROVED**. Three Required
  Fixes from the first pass, all independently re-verified fixed in the fix round (not just trusted
  from the implementation log).
- `plans/speech-rules/security-multi-pattern.md` — Verdict: **APPROVED**. One backlog item filed,
  not blocking: `[[AA-B8]]` (`PUT /rules` has no bound on patterns-per-rule/rules-per-push, same
  class as the already-accepted `[[AA-B3]]`).
- `plans/speech-rules/performance-multi-pattern.md` — Verdict: **APPROVED — MONITOR**. The
  pre-existing `O(n²)` rule×rule collision pass now also scales `O(p²)` with patterns/rule;
  measured directly (25 real rules: 9 ms; 100×3 synthetic: 1.02 s, ~20% of the 5.0 s `PUT /rules`
  timeout). No action now; a concrete numeric threshold is now on record for the next scale
  decision.

Subprojects this branch touches, from the diff (`git diff be565839..HEAD --name-only`, never from
memory): **`body-layer`** and **`audio-adapter`**. (`plans/` and `.claude/agent-memory/` files
also changed — no checks apply to those.)

## Code Quality

| Check | body-layer | audio-adapter |
|---|---|---|
| `ruff format --check .` | 2 files would reformat: `research/2026-10-05-security-audit.md`, `research/2026-11-17-lupa-sandbox.md` — **pre-existing, untouched by this branch** (confirmed: both last touched by the Stage 0 lupa-spike commit `f1b1f7f4`, long before `be565839`; Reviewer's fix-round pass flagged the same two files and reached the same conclusion). Not a defect of this branch. | clean, 83 files |
| `ruff check .` | clean | clean |
| `cd <sub> && .venv/bin/mypy src` (strict) | clean, 102 source files | clean, 17 source files |
| `.claude/scripts/fast-tests.sh --full <sub>` (parallel, xdist) | **4060 passed, 4 xfailed** (152.18s) | **582 passed, 2 skipped** (6.65s) |
| `cd body-layer && .venv/bin/python tools/check_rules.py` | `ok: 3 rule file(s) checked` (standalone) | — |
| same, `--adapter-python <audio-adapter venv>` | `ok: 3 rule file(s) checked` (real cross-process check) | — |

**Tested tree sha: `e1426b9f29a91596b17dddd70ed9227898f2e8e3`.** A merge whose tree matches this
sha can skip its own full run.

Worktree lacked both subprojects' `.venv/` (gitignored); symlinked to the main checkout's real
venvs (`body-layer/.venv` → `/Users/sg/Code/DCS-petrobrain/body-layer/.venv`, same for
`audio-adapter`) to run every check with each subproject's own pinned interpreter. Both symlinks
removed before committing (confirmed by `git status --porcelain` below — neither appears).

No unhandled errors/panics in data paths: `_coerce_patterns`'s `except TypeError` degrades to
`None` → `RuleLoadError`, never a bare crash; `compile_rules`'s `except PatternError` records a
`RuleRejection` naming the pattern index, never swallows or crashes. No debug output or TODO/FIXME
introduced by this feature: grepped the diff for `print(`/`pdb`/`console.log`/`TODO`/`FIXME` —
both `print()` hits are legitimate CLI output (`phrase_bench.py`'s documented dump command,
`body.py`'s `--print-rules` display loop), not debug leftovers.

## Scope & Correctness

- Implementation matches `plan-multi-pattern.md` D21-D25 — Reviewer's full read (both passes)
  confirms this function-for-function, including the one deliberate, harmless signature
  simplification (`match_rule_with_ratio`'s 3-tuple vs. the plan's written 4-tuple, noted in the
  implementation log per the review's own optional suggestion).
- No unplanned scope added. U25 (answered by the coordinator mid-task, bringing Stage 5 into
  scope) is the plan's own decision, not silent drift, and its real outcome (rejected, reverted) is
  recorded verbatim in the plan.
- No `body-layer/CLAUDE.md` invariants violated: the no-omniscience boundary, the ownship-relative
  two-consumer rule, module independence (the world-model seam and `lupa` pin are both unchanged;
  `audio-adapter` stays stdlib-only), and the "no LAN message carries a raw flight-axis value"
  invariant are all outside this diff's surface (speech-grammar/matching/wire shape only — no new
  numeric field, confirmed by Security's own review, which checked specifically for this).
- `git status --porcelain`: clean except the two intentional, now-removed `.venv` symlinks (see
  above) — confirmed empty after removal, below.

## Testing

- Core logic (pattern coercion, rule-level aggregation, the self-comparison exclusion, the wire
  shape) is covered by tests added in both the initial pass and the fix round. Reviewer
  independently verified these are real proofs, not vacuous passes — e.g. the declaration-order
  tie-break test uses the *same two patterns in opposite declared order* to rule out "later pattern
  always wins" as an alternative explanation, and the self-collision-exclusion test uses two
  *identical* patterns with no other rule present, which would score an exact-tie collision if
  `compile_rules` ever compared the rule to itself.
- No existing tests broken: both full suites pass; `test_flight_rules_matching.py`'s fixture was
  *corrected* (Required Fix 3), not broken — it now matches the real shipped `flight.lua` and
  surfaces the real `level_off`/`level_flight` collision truthfully instead of hiding it behind a
  stale fixture.

## Documentation

**Reviewer findings addressed.** All three Required Fixes from the first pass confirmed fixed in
the fix round by the Reviewer's own independent re-verification (reading the production f-string,
the real `flight.lua` lines, `RuleSet`'s current method name — not trusting the implementation
log's claim). Verdict: APPROVED.

**Accepted-items ledger.** `.claude/scripts/accepted-items-ledger.sh plans/speech-rules` checks
`plan.md`'s (not `plan-multi-pattern.md`'s) `U<n>` ids against `implementation.md` (not
`implementation-multi-pattern.md`) by filename, so it does not see this stage's own files at all —
it re-flags U2/U3/U5/U8/U9/U12-U18 as "never named in implementation.md," the same known
false-negative shape every prior BL-17 DoD pass has hit and resolved by hand
(`dod-check.md`, `dod-check-stage3-4.md`, `dod-unable-throw.md` all carry the same table). Nothing
new here: Stage 0-4's own prior DoD passes already resolved every one of U1-U24 by hand in their
own ledger tables, and this stage adds exactly one new accepted decision, **U25**, which *is*
answered and accounted for directly in `plan-multi-pattern.md` itself (built, with its real
rejected-not-accepted outcome recorded verbatim) — the ledger script simply cannot see a
sibling-named plan file to check it against.

**`body-layer/ROADMAP/BL-17.md` updated** — the "Multiple patterns per rule" section changed from
"in progress" to "done," with D21-D25's mechanics, U25's real outcome (rejected, `flight.lua`
reverted), and the Security/Performance verdicts summarized. **BL-17 itself stays `[>]` parked** —
this was one stage built by explicit user instruction while the milestone otherwise stays parked;
nothing here un-parks it.

**Milestone-completion question, answered in the roadmap entry itself**: does this change what
`[[BL-19]]` (next, needs multi-pattern for its own "mark here"/"mark this position"/"remember this
location"/"mark current position" rule) should be? **No invalidation.** BL-19's planned phrasings
are exactly the shape this stage built and proved safe — several near-synonymous phrasings, one
handler, one rule, never disabling each other — so BL-19 can declare its mark rules with a
`patterns` array from the start. One clarification worth carrying forward: U25's own outcome shows
a new pattern can collide with an *unrelated* existing rule's word-set grammar in a way neither
rule's literal surface form reveals (`"level off"` vs. `level_flight`'s `"level <form:flight|off>"`),
so BL-19's own phrasings need a real `tools/check_rules.py` run against the live rule set before
they ship, not just a unit-test proof that the mechanism works in isolation.

**Non-obvious behaviour explained.** The word-set/literal collision class above is now in
`notes/voice-recognition-and-command-matching.md` (see Notes Harvest below) rather than only in
this plan file, since it is a durable fact about the rule grammar any future rule author needs,
not just this stage's own finding.

## Security

`plans/speech-rules/security-multi-pattern.md` exists, verdict **APPROVED**. One non-blocking
backlog item filed (`[[AA-B8]]`); no required fixes.

## Acceptance boundary — what this feature's fixtures structurally cannot reach

This stage's own tests exercise the grammar/matching/wire mechanism with synthetic patterns and
the real `flight.lua`/`README.md` content. What they cannot reach: **a live DCS flight never
speaks a multi-pattern rule, because the one candidate (`level_off` gaining "level off") was
rejected by the real collision check and reverted** — there is no shipped rule with more than one
pattern to fly. The mechanism is proven by unit test and by the real `tools/check_rules.py` run
against the live rule set (both ends: standalone and cross-process against the real audio-adapter
venv), not by a spoken utterance resolving through it in the cockpit. The first rule to actually
carry more than one pattern in flight will be `[[BL-19]]`'s mark rules — that is the first point
this mechanism gets a real live-acceptance test, not this stage.

## Live acceptance

**None needed beyond the existing rule files loading, which was run and passed above
(`check_rules.py`, both standalone and against the real audio-adapter venv).** No flight card is
published for this stage: nothing it ships is reachable by a spoken utterance today (see
Acceptance boundary above) — there is no behaviour difference for the pilot to test, only a
mechanism proven safe for the next rule that will use it. The next genuinely flyable artifact of
this mechanism is `[[BL-19]]`'s own mark rules.

## Notes Harvest

`notes/voice-recognition-and-command-matching.md` — added one entry: *"A word-set alternative can
collide with a plain literal naming the same word, invisibly to anyone reading either rule by
itself"* (the `level_off`/`level_flight` U25 finding), since it is a durable, non-obvious fact
about this project's rule grammar that the next rule author (starting with BL-19) needs, not
specific to this stage. No duplicate found in existing topic files for this specific insight (the
file already holds several related-but-distinct lessons about this same rule engine — fuzzy
tolerance scope, load-time-vs-runtime collision effect, self-match-check blind spots — this is a
new, adjacent one). No new topic file needed; this one already exists and fits exactly.

## Recurring-fix pattern surfaced (process signal, not code debt)

`.claude/agent-memory/dod/project_recurring_plan_test_file_naming.md` already tracked **3 prior**
occurrences of "a plan's named test file/expectation doesn't match reality." This stage produced
**two more on one branch**: (1) the Implementer found an un-named third call site
(`test_command_matcher.py`'s own `_rule()` helper) only by grepping every `CompiledRule(` site
rather than trusting the plan's list; (2) Reviewer's Required Fix 1 found the plan's own named
D22/D23 test-impact list (specific proofs for the tie-break and self-comparison-exclusion
guarantees) simply had not been built — not wrong, not omitted by oversight, just not done, caught
only because Reviewer checked the plan's own list against what existed. **Updated that memory**:
graduated from "watch for a 4th occurrence" to recording the 4th and 5th, and flagged a concrete
process gap for the next retro — there is a mechanical floor for accepted *decisions*
(`accepted-items-ledger.sh`) but none yet for a plan's own named *test* list; a companion check or
a standing Reviewer checklist line is worth proposing, not just another watch-for-it note. This is
process debt (a gap in what mechanically gets checked), not code debt — nothing in this stage's
shipped code is affected.

## Verdict

**PASSED**, scoped to tip `e1426b9f29a91596b17dddd70ed9227898f2e8e3`.
