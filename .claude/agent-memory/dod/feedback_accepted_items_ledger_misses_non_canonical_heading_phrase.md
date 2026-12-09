---
name: feedback_accepted_items_ledger_misses_non_canonical_heading_phrase
description: accepted-items-ledger.sh misses non-canonical decisions headings ("User decisions (<date>)" etc, never "Decisions Requiring User Input") -- six occurrences now across rc2-chart-drawing and rc3-chart-measuring (the latter hit independently by Reviewer twice and DoD once on the same plan); settled process signal to fix the script or the heading convention, not just hand-ledger again
metadata:
  type: feedback
---

DoD pass on `fix/rc2-multitouch-dot` (2026-12-08), re-checking `plans/rc2-chart-drawing`.
`accepted-items-ledger.sh plans/rc2-chart-drawing` printed nothing at all -- no gap, no
"not yet answered," no "no U<n> ids," nothing on stdout or stderr, exit 0. Not a pass: the
plan's *only* decisions heading is `## User decisions (2026-12-08)` (with a `**Answered`-style
line and `**U1`-`**U5` items underneath, exactly the shape the script wants), and the script's
`awk` only fires on `tolower($0) ~ /^#+ *decisions requiring user input/`. Since that string never
appears in this plan at all, `section` is empty, and the script's own `[ -n "$section" ] ||
return 0` returns silently -- no diagnostic line, unlike the "no U<n> ids" and "not yet answered"
branches which do print something. This is a worse silence than the other three shapes: those at
least leave a trace on stderr saying the ledger didn't check; this one leaves nothing.

Verified by hand: U1 through U5 are each named and accounted for ("built") in
`plans/rc2-chart-drawing/implementation.md` and in the original `dod-check.md` (which already
flagged this exact heading mismatch at the first DoD pass, 2026-12-08, tip `62cc2373`) --
no real gap, same as the other three shapes' outcome.

**This is the fourth distinct shape of one category**, all producing a false "nothing to check"
from the ledger rather than a flagged gap:
1. `.claude/agent-memory/dod/feedback_accepted_items_ledger_misses_indented_answered_line.md` --
   indented `**Answered` continuation line.
2. `.claude/agent-memory/dod/feedback_accepted_items_ledger_only_checks_first_decisions_section.md`
   -- matches only the *first* of several identically-named headings.
3. `.claude/agent-memory/reviewer/feedback_ledger_misses_a_renamed_decisions_heading.md` -- a
   later revision's section renamed to different wording.
4. (this file) -- the plan never used the canonical heading phrase **at all**, for its one and
   only decisions section, and the script's silent-pass branch for "no section found" has no
   stderr line at all, unlike its two neighbouring branches.

**Fifth and sixth occurrences, same shape #4, same project area: `plans/rc3-chart-measuring/plan.md`
(DoD pass on `feature/rc3-chart-measuring`, 2026-12-09, tip `fd37c99b`).** This plan has two
decisions headings, `## User decisions (2026-12-08)` and `## 2026-12-08 (second amendment): tools
on the map, not on a glass -- the glass metaphor abandoned`, neither containing the canonical
phrase; `accepted-items-ledger.sh plans/rc3-chart-measuring` printed nothing, exactly as predicted.
Independently hit and hand-ledgered by **both** Reviewer (`review-3.md`, `review-4.md`) and DoD on
this same plan -- three independent hand-ledgers of the same ~25-item U/C list across one feature's
review passes, not one. Verified by hand again here: every `U1`-`U27`/`C1`-`C11` item traced
against the code and the three reviews' own verification, no gap found, same "no real gap" outcome
as every prior occurrence.

**How to apply:** the mechanical floor this script gives is now demonstrated unreliable across six
independent occurrences on at least three distinct plans (RC-2's fix plan, RC-3's plan, twice).
Before trusting a clean `accepted-items-ledger.sh` run, grep the plan for `\*\*U[0-9]+` directly
and confirm every hit sits under a heading the script's regex would actually match -- a plan whose
decisions heading reads "User decisions (<date>)", "Decisions", or anything not containing the
literal phrase "decisions requiring user input" needs every `U<n>` hand-checked against
`implementation.md`/the review history regardless of what the script reports.

**Process signal, now stronger than "worth raising"**: six occurrences across Reviewer and DoD,
including three independent hand-ledgers of one single plan's ~25-item list within one feature's
own review cycle, is the cost of leaving this unfixed, measured directly -- every Reviewer/DoD pass
on a plan with non-canonical headings re-derives the same list from scratch rather than reusing the
prior pass's verification. Recommend treating this as settled rather than "worth raising at the
next retro": (a) fix the script to match on structure (`**Answered` line + `**U<n>` items) rather
than exact heading text, or (b) have Architect enforce the one canonical heading string
project-wide. Either is cheaper than the sixth hand-ledger that already happened.
