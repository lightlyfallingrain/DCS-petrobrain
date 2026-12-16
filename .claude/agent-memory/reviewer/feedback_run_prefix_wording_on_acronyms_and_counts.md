---
name: run-prefix-wording-on-acronyms-and-counts
description: When a change prepends a word to existing speech lines, run the renderer on an acronym-led line and a count-phrase line before approving
type: feedback
---

A change that prepends a word to an existing spoken line ("Enemy", "Danger", "Suspected ...") must be
run, not read, against the two shapes that break it: a line that starts with an acronym (`"SAM and
something"`) and a line that starts with a count phrase (`"several trucks"`). BL-B12's first build
produced `"Enemy, sAM and something"` (first letter lower-cased to join the prefix) and `"Enemy
several trucks."`; both read fine in the diff and both were caught only by calling
`_with_group_iff`/`_contact_report_text` with those facts.

**Why:** the speech module's grammar rule is "fix what a listener hears as a defect", and case/order
defects are invisible in a diff that only shows the common singular path.

**How to apply:** for any lead/suffix added in `belief/speech.py`, run the function with
`cardinality={"lo": 3, "hi": 6}` and with an all-caps first word, and read the output.
