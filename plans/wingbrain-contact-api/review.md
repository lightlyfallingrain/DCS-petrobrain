# Wingbrain contact API review

- Role — Reviewer
- Reviewed revision — `2270d2fafbbd2552684ac70251d8bdc4b9549579`
- Verdict — **NEEDS REVISION**

**Required finding — Radio scope assertions can pass when scope is broken.** In `body-layer/tests/test_wingbrain_contact_view.py`, both radio handlers in `test_lua_contact_scope_and_current_mission_gate` call `say(nil)` when the expected scope is violated. The rule engine appends the string `"None"` without marking the outcome as an error. Because this query has no addressing side effect, `WingmanRadio` drops those lines when there is no readback recipient. An in-process replacement of the checked action returned a populated selection array for every explicit or implicit radio query, including the wrong actor and recipient-only handlers. The existing test still passed. Make both radio handlers fail detectably on a scope violation and verify coverage of these two failure modes.

E1–E3 otherwise match the agreed API. I traced the callback from the production body runtime through checked argument dispatch, native Lua tables, scope and mission guards, actor locking and the local store. Tick, command application and radio admission cover contact state writes. Nearby membership uses the queried actor's latest aligned position and returns every resolved member of an included group. The supplied altitude comes through the typed percept estimate or a surface report. Unknown destruction stays absent. No product defect identified.

Independent checks — 48 focused Wingbrain, optics and percept tests passed, including the five new tests. `git diff --check cb26af719..HEAD` passed. The focused run alone does not establish the radio denial test's sensitivity demonstrated above.

Next action — Implementer repairs the Lua assertions, then independent re-review.
