# WB-14 definition of done

- **Role** DoD
- **Tested revision** `6d0141c0` against `ec16b6fe`.
- **Verdict** PASSED.

Verified automatic reporting from fresh mission-matched aircraft observations
through the crew poll, speech queue, and radio transport. A carried weapon type
going empty reports once, with restock re-arming it. Rocket and bomb groups keep
the WB-13 named counts compatible. Other ammunition uses DCS descriptors, so a
shared internal gun and pod descriptor yields one report. Below the provisional
200 kg threshold, bingo repeats after 20 seconds from a transmitted warning.
Literal lead acknowledgements match the addressed or most recent eligible
wingman in the same frequency and radio epoch. Regression tests cover delayed
and out-of-order receipts, replacement, recovery, and queued retries. The
implementation and risk reviews approve this runtime, with no open decisions.

Independent full pytest runs passed, including slow cases.

| Subproject | Result |
| --- | --- |
| Aircraft layer | 2316 passed, 6 skipped, 12 expected failures |
| Body layer | 5088 passed, 4 expected failures |
| Audio adapter | 1127 passed, 2 skipped |

Ruff formatting and linting, mypy, changed and embedded Lua 5.1 syntax,
generated defaults, rule validation, generated rules and pronunciation byte
comparisons, and diff whitespace passed. Roadmap ID and link validation passed
with full link search consumption to avoid the existing early-close pipefail
artifact. Live aircraft descriptor granularity, recognition, and radio timing
remain unmeasured.

**Next action** Integrate the tested runtime, close WB-14, and update the
command map.
