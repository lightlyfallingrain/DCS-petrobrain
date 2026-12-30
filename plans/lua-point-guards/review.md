# Independent review

Reviewer · NEEDS REVISION · `7f5d2715d109df7399aa4c69d5cc204351865a16` at `3fcfbced2a5d5601e6b631f15874fa449ccfe0fd`

## Required finding

- **E3** A helper that calls a rule action during initialization can abort the entire load. `_load_rule_file` in `body-layer/src/rules/loader.py` gives the helper the normal action API, then catches Lua and budget errors. A normal action refusal raises `RuleUnable` from `engine.py` as a Python exception outside those catches. I loaded a temporary `tools.lua` containing `local first = mark.get(1)` and `return {}` using the standard `RuleSet.load`, with an importing rule and an unrelated rule. The normal unavailable mark service at initialization raised `RuleUnable NOT_READY` from the whole load. Isolate that initialization failure to the dependent file, identify the helper in the diagnostic, and add an offline regression with the unrelated rule still loading. Preserve normal handler refusal behavior.

## Evidence and next action

E1 import reuse and E2 existing lookups, readbacks and early exits matched the intended rule behavior. The focused run passed 211 tests. The offline Lua checker passed for 14 files, the exported rule JSON matched the adapter fixture byte for byte, and the 89-token command map was current. No simulator session was run. Route the E3 finding to implementation and re-review the resulting revision.
