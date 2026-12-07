---
name: reference-pydcs-derived-data-licensing-question
description: weapon_names.py (mission-interpreter) is a pydcs/LGPL-3.0-derived generated data table shipped without pydcs's LICENSE.txt, unlike the existing _vendor/dcs_lua vendoring -- flagged as an open licensing question, not resolved
metadata:
  type: reference
---

`mission-interpreter/src/miz/weapon_names.py` (commit `855156a5`, 2026-12-07) is a generated
CLSID -> display-name table, produced by `tools/generate_weapon_names.py` from pydcs's
`weapons_data.py`/`helicopters.py` (read as text, never imported). Its own docstring and the
generator's docstring both name pydcs/LGPL-3.0 as the source.

This project already vendors a different piece of pydcs under LGPL-3.0 terms:
`mission-interpreter/src/_vendor/dcs_lua/` (the `dcs.lua` parse/serialize subpackage), and that
vendoring **ships pydcs's own `LICENSE.txt` verbatim**, per the module's own docstring ("included
verbatim per the license's own terms for redistributing a (sub-)component of the covered
library").

`weapon_names.py` does not ship any license file alongside it. Whether a ~200-entry data table
(CLSID -> display name strings, which are ultimately DCS's own game data, extracted via pydcs
rather than copied from DCS directly) triggers the same LGPL redistribution obligation as the
vendored parser code is a judgment call this role did not resolve — flagged to the user/DoD as an
optional item in `plans/briefing-give-up-timer/review.md` ("Review (c17e61ee..57f7d0f7)") rather
than treated as a required fix.

Relevant project context: `project_public_open_source_intent` memory states the project's stated
"no GPL deps" policy and CC BY-NC-SA 4.0 public-release intent — this is the reason the question is
worth settling before any public release, even though it is not a code defect.

**How to apply:** if a future diff generates or vendors another pydcs-derived artifact (code or
data), check whether it follows the `_vendor/dcs_lua` precedent (license file included) or this
`weapon_names.py` precedent (no license file) — and surface the inconsistency rather than silently
picking one.
