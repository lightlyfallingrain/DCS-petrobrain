# mi-b12-labels — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume mi-b12-labels`)

Branch: `feature/mi-b12-labels` · worktree `/Users/sg/Code/DCS-petrobrain-mi-b12` · base `main` at `955e3a3a`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done (aligners skipped) | plan.md |
| 2 Implement/Debug + review | done, APPROVED (self-review) | implementation.md, review.md |
| 3 Perf + security | not started | |
| 4 DoD + merge | not started | |

## Next action
User is looking at it on the branch ("let me see it first"). On their word: perf/sec/DoD or straight merge, as they say.

## User decisions this session
- Request verbatim in plan.md (2026-12-15).
- U1 size = WP circle diameter (1200 m); U2 ground label = up to 3 categories armor/AAA/SAM/INF via filter.type_prior ("just use armor for now"); U3 callsign → type fallback.
- "let me see it first": no merge until the user has looked.

## Open questions for the user
- None.

## Things a resuming session would otherwise get wrong
- Viewer text is left-aligned, vertically centred on the anchor; `.miz` y is east, so "beside" = +y.
- An off-chart label anchor refuses the whole sheet (422 off_chart).
- Root may be parked off `main` by the user: never switch it without asking.
- The user said "just merge" for MI-B13 (skipping perf/sec/DoD); ask again here, do not assume.
