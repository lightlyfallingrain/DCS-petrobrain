---
name: recurring-prose-count-of-a-code-set
description: 8th occurrence (MI-10, 2026-12-15) of a prose enumeration/count of a set that lives in code being wrong; derive it by import at writing time and state the decomposition, not the total — at Architect/Implementer, not Reviewer.
metadata:
  type: project
---

**A count or enumeration stated in prose about a set that lives in code is wrong often enough to
treat as a category, not an incident.** On `fix/callout-observability-gate` (2026-10-06) the
breadth claim was wrong **three times across two review rounds** — "two kinds" then "three" then a
tally that was wrong twice inside one paragraph — and was only settled when round 3 derived it by
import (`len(_TEMPLATED_KINDS) == 6`, `len(_OBSERVABILITY_EXEMPT_KINDS) == 1`). Every instance was
caught by a Reviewer, never by the author.

**Why:** this repo already documents the same defect four times over in a different guise — root
`CLAUDE.md` records three subprojects named while six existed, four skills inheriting that list and
reporting PASS while never looking at half the repo, and one recurrence in the commit gate that
itself warns about it. The mechanism is identical: prose asserts the cardinality of a set that is
maintained elsewhere for an unrelated reason, so it reads as an instruction while going stale
silently. It gets *worse* when a gate discriminates on the subject rather than the kind, because
then the set that decides breadth is not at the call site at all — see
[[feedback_subject_discriminating_gate_breadth]] territory in the implementer's own memory.

**How to apply:** when a plan, debug report or roadmap entry is about to state "N of M kinds" /
"covers X, Y, Z" about something enumerable from code, derive it by import or `grep` *at the moment
of writing* and say so in the text. Raise it as a **process** signal in the DoD report when a
feature's required fixes are all of this shape: the check belongs at Architect/Implementer, and
catching it at Reviewer every time is the debt. Related but distinct:
[[project_recurring_plan_test_file_naming]] (a plan citing a wrong file) and
[[project_recurring_keyword_table_vocabulary_mismatch]] (a table under-joining a name source) are
the same family — prose about a code artifact, not checked against it.

**6th occurrence, `feature/doc-conventions-audio-adapter` (2026-10-09), and this one is about
documents rather than code — the pattern is wider than "a set in code".** Round 4 found a sentence
in `world-model/ROADMAP/world-model-roadmap.md` *corrupted into asserting the opposite of the fact
it was written to record* ("several hundred bare `WM-M5`/`WM-M7` mentions", where the measurement
is 0 `WM-M5` and ~425 bare `M5`). The round-4 **replacement** sentence then shipped its own false
negative — *"and no `WM-M5`/`WM-M7` ones"* — falsified by 14 occurrences, all inside the feature's
own plan documents, i.e. **the claim was made false by the act of writing it down.** A document
corpus is as enumerable as a code set and gets checked far less often, because a `grep` over
`plans/` does not feel like a measurement. The same branch also published two counts of its own
gate's output that were off by one (127 vs a real 126) in three separate files, by counting the
word `cited` in `awk '{print $3}'` output as a filename.

**7th occurrence, `fix/air-defence-class-level` (2026-10-10, `BL-B47`) — and it shows the remedy
that actually works.** The Reviewer's *sole* required fix on a one-line code change was a prose
count: the enumeration cited "all 128 keyword entries in `perception.object_model`" where the real
figure is **131**. So a feature whose code was approved first time still took a second round purely
for a number — more evidence the check belongs at Implementer, not Reviewer. What is new is the
*form* of the correction: the fixed text states **what was counted**, not just the total
(`_KEYWORD_PROFILES` 70 + `_REPORTING_NAME_KEYWORD_PROFILES` 61 = 131), and that is what let the
DoD pass re-derive it independently and catch a second, subtler figure in the same sentence — "all
10 declared `op_class` values" is only 10 if you include `object_model.DEFAULT_OP_CLASS`, which
appears in neither profile table; harvesting from the tables alone gives 9 and a total of 1059
rather than 1060. A bare total would have made that unresolvable without guessing the author's
method. **So: state the decomposition, not the total.** It converts an unverifiable assertion into a
reproducible measurement, which is the whole point.

**Added to how to apply:** a prose *negative* ("no X remains", "nothing still asserts Y") is the
highest-risk form, because it is the one a reader cannot falsify by reading further — and root
`CLAUDE.md`'s own graph-vs-`grep` rule already says a trustworthy negative needs `grep`, not the
graph. Re-run the negative's own command immediately before committing the sentence that states
it, including over the file being written.

**8th occurrence, MI-10 (2026-12-15):** the implementation report said "13 bad requests" for a
parametrized test with 14 cases; it was the review's only required fix. Written by hand from the
list while it was being edited (one case had just been removed from a neighbouring list). The
cheap check that would have caught it: `pytest --collect-only | grep -c <test name>` before
writing the number. Non-agentic session, so the same mind wrote and reviewed it -- the pattern
holds without the hand-off.
