---
name: rc3-chart-measuring-no-ledger-section
description: plans/rc3-chart-measuring/plan.md has no "Decisions Requiring User Input" heading, so accepted-items-ledger.sh returns nothing -- read H<n>/U<n> decisions by hand for this plan family
metadata:
  type: project
---

`plans/rc3-chart-measuring/` (ruler, harppi, snap, compass-rose) numbers its user decisions `U<n>`
inline under headings like "Shape of the code" / "User decisions (2026-12-08)", and the harppi
sub-spec (`harppi-spec.md`) uses its own `H<n>` numbering for the look/click-redesign decisions.
Neither file has a "Decisions Requiring User Input" heading in the exact form
`.claude/scripts/accepted-items-ledger.sh` greps for (case-insensitively), so running it against
`plans/rc3-chart-measuring` prints nothing at all -- not "no gap found", just no section matched.

**Why:** this plan predates (or never adopted) architect.md's `**U<n>` / `**Answered` ledger
convention; it was a live, fast-iterating feature plan driven directly by user chat feedback
(H17-H24, U33 reviewed 2026-12-09 on `feature/rc3-harppi-look`), decisions appended straight into
`plan.md`/`harppi-spec.md` prose rather than a structured "Decisions Requiring User Input" block.

**How to apply:** when reviewing anything under `plans/rc3-chart-measuring/`, don't take the
ledger script's silence as "nothing to check" -- it means the section heading didn't match, not
that every item is accounted for. Read the spec file's own numbered decision list (`H<n>` in
`harppi-spec.md`, `compass-rose-spec.md`, etc., `U<n>` in `plan.md`) by hand against the diff, one
by one, and say in the review that this was done by hand because the ledger script found no
section to check. See `review-harppi-look.md`'s Review Confidence section for the worked example
(H17-H24, U33 each traced to the specific code that built them).
