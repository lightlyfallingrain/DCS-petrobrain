---
name: schema-version-bump-breaks-hardcoded-probe-fixtures
description: Bumping world-model store.schema.SCHEMA_VERSION breaks any test that hardcodes a base_schema_version literal for open_probe_store, not just real on-disk probe stores
metadata:
  type: project
---

WM-M11 Stage 3 (2026-12-07) bumped `store.schema.SCHEMA_VERSION` 3 -> 4 (new
`feature.name_ascii` column/indexes). The plan's test-impact list did not mention
`test_describe_position.py`, but three of its fixtures (`test_describe_position_probe_
store_answers_inside_probed_cell_falls_back_outside`,
`..._wrong_theatre_falls_back_to_base`, `..._wrong_chunk_lattice_falls_back_to_base`)
hardcoded `open_probe_store(probe_path, "Syria", 3)` -- a literal `base_schema_version`
meant to represent "the current schema version" at the time they were written.
`probe_store.schema.check_probe_paired_with_base` compares that stored value against
the *live* base store's real `SCHEMA_VERSION` at `describe_position` time, so after the
bump these fixtures silently mismatched and `describe_position` fell back to base-only
-- the test still ran, but asserted the wrong branch (`elevation.source == "dcs_probe"`
instead of `"probe"`), caught only by running the full suite, not by reading the diff.

**Why:** [[base-schema-bump-orphans-probe-store]] (architect memory) already names the
production-side risk (a real on-disk `<region>-probe.sqlite` gets orphaned by a schema
bump). This is the same mechanism hitting a *test fixture* instead of a real store --
not covered by that memory's "prefer derived tags" advice, because this bump (a new
indexed column) had no derived-tag alternative; the fix here is narrower: keep the
fixture's `base_schema_version` argument pointed at the live constant, not a copied
literal.

**How to apply:** before bumping `store.schema.SCHEMA_VERSION` for any reason, `grep -n
"open_probe_store(" world-model/tests/*.py` and check every hardcoded integer argument
against the *new* version, not just the schema/DDL callers the plan named. Fix by
importing `from store.schema import SCHEMA_VERSION` and passing that symbol instead of
a literal -- this is not a behaviour change to the test (it still asserts "same schema
version" exactly as before), just un-hardcoding a value that was already implicitly
"whatever SCHEMA_VERSION is right now" when the test was written. A fixture that
deliberately tests the *mismatch* case (e.g. a literal `999`) is correct to leave alone
-- only the "matching" fixtures need the fix. This is also a second instance of
[[verify_full_suite_not_just_new_files]]: the plan's own test-impact list missed this
file entirely, and only running the full `pytest tests/ -q` (not just the files named in
the plan) caught it.
