# Definition of Done — `fix/miz-read-guards` (MI-B2/MI-B5/MI-B6)

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. `.miz`
mission files, "decompression bomb" and "zip member" below are video-game mission-file formats;
nothing here controls real hardware.

**Verdict scoped to**: tip `918c835d0d274f06b82126bf2cb15ad6b9db26ff` (full sha). Fast-forwarded
onto it cleanly from `49afe1b8` (strict ancestor, clean tree) before any check below ran. If the
branch moves past this sha before merge, this verdict is stale.

## Code Quality

- **Touched subprojects** (derived from `git diff --name-only 49afe1b8 918c835d`, not from
  memory): `mission-interpreter`, `aircraft-layer`. Matches the dispatch brief.
- **mission-interpreter** — all from inside the subproject, `.venv` symlinked in from the main
  checkout for this run and removed before committing:
  - `ruff format --check src tests` — 76 files already formatted. PASS
  - `ruff check src tests` — All checks passed. PASS
  - `.venv/bin/mypy src` (run from inside `mission-interpreter/`, CWD-only config discovery) —
    Success: no issues found in 48 source files. PASS
  - `.claude/scripts/fast-tests.sh --full mission-interpreter` (full suite, parallel via
    pytest-xdist, including `slow`) — **322 passed, 5 skipped** (the usual gitignored-real-sample
    skips). PASS
- **aircraft-layer** — same pattern:
  - `ruff format --check src tests` — 100 files already formatted. PASS
  - `ruff check src tests` — All checks passed. PASS
  - `.venv/bin/mypy src` — Success: no issues found in 32 source files. PASS
  - `.claude/scripts/fast-tests.sh --full aircraft-layer` (full suite, including the `slow`
    `TestLv3RunawayToyPlant` simulation tests the implementer's own fast-path run skipped) —
    **1875 passed, 2 xfailed**. PASS — this is the one place those slow tests ran before merge.
- No unhandled errors/panics in data paths: this is exactly what the fix closes (`RecursionError`/
  `TypeError` escaping `read_miz`, unguarded `archive.read(member)` escaping as unhandled
  decompression-time exceptions) — confirmed by Reviewer and Security independently, and by this
  pass's own full test run.
- No debug output / leftover debug code / TODOs introduced: `git diff 49afe1b8 918c835d --
  aircraft-layer/src mission-interpreter/src` grepped for `print(`, `TODO`, `FIXME`,
  `console.log`, `debugger`, `pdb.set_trace` — no hits.
- All new/modified files staged: fast-forward merge brought a clean tree; `git status --porcelain`
  confirmed clean immediately after merge, before any DoD-authored edit.

## Scope & Correctness

- No `plans/miz-read-guards/plan.md` exists, and that is correct, not a gap: this is a bundled bug
  fix closing three already-filed ROADMAP backlog items (MI-B2, MI-B5, MI-B6), not an
  Architect-planned feature — Reviewer's own report says the same and the accepted-items ledger
  confirms it has nothing to check:
  `.claude/scripts/accepted-items-ledger.sh plans/miz-read-guards` → no output, no `U<n>` lines.
- Implementation matches all three ROADMAP entries' own "Fix" wording in substance, improves on it
  in one load-bearing way (the lying-header finding — see below), and both entries now say so in
  their own "Fixed on `fix/miz-read-guards`" paragraphs, read in full before this pass.
- No unplanned scope added: Reviewer's full read found none; Security's deep analysis found none;
  my own read of the diff (13 files, matches both subprojects' own change lists) found nothing
  beyond the three filed items plus their shared regression tests and roadmap/plan bookkeeping.
- No CLAUDE.md invariants violated: stdlib-only (`zipfile`, `zlib`, `hashlib`, `io`, `os`, `stat`,
  per Security's own dependency check), no cross-subproject import introduced (module independence
  held — Reviewer grepped for it), no float-from-outside-process parsing, no tuning-mechanism
  applicability outside body-layer (correctly declared as plain module constants, per root
  CLAUDE.md's "Outside body-layer the loader does not exist").

## Testing

- Core logic (the capped-read mechanism itself) is covered, not just the three filed symptoms:
  `test_read_capped_zip_member_bounds_memory_against_a_lying_header` (mission-interpreter) and its
  aircraft-layer sibling actually prove the memory bound against a crafted lying header, not just
  the honest-oversized case — confirmed by reading both tests directly.
  `test_deeply_nested_mission_table_raises_miz_parse_error` /
  `test_mixed_key_table_raises_miz_parse_error` cover MI-B2's two shapes directly against
  `read_miz`. `test_service_server.py` covers the `GET /brief/<key>/images/<n>.png` route's
  oversized-member and unsupported-compression-method cases end to end (404, not a crash).
- Tests are meaningful, not decorative: each new test asserts the specific failure mode it names
  (memory bound via a crafted lying-header fixture, not just "doesn't crash"), per Reviewer's and
  Security's independent reads of the test bodies, and per my own full-suite run above (nothing
  skipped that should have run).
- No existing tests broken: both full suites pass at their pre-existing counts
  (mission-interpreter 322/5, aircraft-layer 1875p/2xfail — matches the implementer's and
  Reviewer's own recorded counts exactly).

## Documentation

- Reviewer findings addressed: **Required Fixes: None** — nothing to address. Two Optional
  Refinements, both read and judged correct-as-shipped by Reviewer itself (the `EOFError` superset
  and the cap-value self-flagging); no further action needed.
- Accepted-items ledger: no `U<n>` entries exist for this branch (no `plan.md`) — confirmed by
  running the ledger script above, zero output. Nothing to mark built or deferred.
- Non-obvious behaviour explained: the lying-header `ZipExtFile` finding — the single load-bearing
  fact the whole fix rests on — is documented in `plans/miz-read-guards/implementation.md` with the
  live measurement that produced it, and now also harvested to
  `notes/untrusted-zip-member-reads.md` (new topic, added to `notes/notes-index.md`) since it is a
  reusable Python/zipfile gotcha, not specific to this one fix site.

## Security

- `plans/miz-read-guards/security.md` exists, **Verdict: APPROVED**, Required Fixes: None. Read in
  full. Its one informational note (repeated-decompression cost on the `GET` brief-image route,
  already-accepted MI-B6 shape, now bounded rather than unbounded) is correctly not filed as a new
  item — agreed, it is this fix's own improvement over the pre-existing posture, not a new gap.

## Milestone-boundary question

Not a milestone (a backlog bug fix). Does it change what's next or invalidate a downstream
assumption? **No** — it closes three already-known, already-scoped gaps without changing any
interface `BL-15`/`MI-8`/anything downstream depends on (`BAD_MISSION_FILE_EXCEPTIONS` needed no
change; `read_capped_zip_member`'s signature is additive). The one thing worth carrying forward:
the lying-header finding (now in `notes/`) applies to *any* future untrusted-zip-reading code in
this project, not just these three sites — worth a glance if another `.miz`/zip-reading site is
ever added.

## Acceptance boundary (what this cannot structurally verify)

**Fixtures prove the mechanism bounds memory against a crafted header; they cannot prove a real
DCS-produced `.miz` is unaffected by the cap, or that the service behaves correctly end to end on
a live mission.** The cap values (32 MB Lua members, 64 MB images) are a first cut with ~12x
headroom over five measured real samples, explicitly flagged in `implementation.md` as "not a
measured worst case." A fixture cannot discover: (a) a real mission whose legitimate content
happens to exceed a cap (would now reject what used to work — a false positive the fixtures cannot
produce because they only construct content under or over the cap by design, never a genuine edge
case DCS itself might generate); (b) whether `_handle_get_brief_image`'s widened `except` tuple
still lets through some decompression-time exception shape a real corrupted/unusual `.miz` can
produce that the crafted fixtures didn't think to construct. Both are exactly the class of gap a
live mission start and a loaded brief page would surface and a unit test cannot.

## Acceptance testing

**Live, not performable from here** — needs a Windows DCS session with Ollama reachable. Per
project direction (2026-10-26: features test in batches, DoD does not block on live acceptance),
this does not gate merge.

**No new card published.** This fix's live-acceptance surface is identical to the one MI-8's own
card (`docs/acceptance/2026-12-08-mi8-brief-prose-card.md`, artifact
https://claude.ai/artifact/EBo7zEnVipKs6zrisrZWjW) already asks the user to fly: a normal mission
start exercises MI-B2/MI-B5 (the `mission`/`dictionary`/`mapResource` capped reads), and that
card's own check 8 ("Briefing images show") exercises MI-B6. Rather than publish a near-duplicate
card for the same sortie, that card and its artifact were both updated in place — the "Known,
filed, non-blocking" section now says the gap is fixed on `main` as of this pass and that flying
the existing card's mission start clears `#needs-flight` for MI-B2/MI-B5/MI-B6 too (one sortie
clearing several items — root CLAUDE.md's "batch what a single flight can clear").

**Acceptance: PENDING (live).** `#needs-flight` set on all three entries
(`mission-interpreter/ROADMAP/MI-B2.md`, `MI-B5.md`, `MI-B6.md`); root `ROADMAP.md`'s
Mission Interpreter row updated to name the fix and list it alongside MI-7/MI-8 as
`#needs-flight`.

## Result

**DoD: PASSED.**
