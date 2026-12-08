---
name: feedback_accepted_items_ledger_misses_non_canonical_heading_phrase
description: accepted-items-ledger.sh found nothing for plans/rc2-chart-drawing because the plan's one and only decisions section is headed "## User decisions (2026-12-08)", never the canonical "Decisions Requiring User Input" string the script's awk anchors on -- fourth distinct shape of the same silent-miss category (see the three sibling memories below)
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

**How to apply:** the mechanical floor this script gives is now demonstrated unreliable across
four independent plans/features. Before trusting a clean `accepted-items-ledger.sh` run, grep the
plan for `\*\*U[0-9]+` directly and confirm every hit sits under a heading the script's regex
would actually match -- a plan whose decisions heading reads "User decisions (<date>)",
"Decisions", or anything not containing the literal phrase "decisions requiring user input" needs
every `U<n>` hand-checked against `implementation.md` regardless of what the script reports.

**Process signal, not just a one-off catch**: four occurrences across Reviewer and DoD is enough
to stop treating this as "noticed and hand-checked each time" and worth either (a) fixing the
script to match on structure (`**Answered` line + `**U<n>` items) rather than exact heading text,
or (b) having Architect enforce the one canonical heading string project-wide so the ledger's
anchor is never wrong. Recommend raising this at the next retro -- it is cheaper to fix once at
the script or at Architect than to keep re-discovering it at Reviewer/DoD on every plan with its
own heading wording.
