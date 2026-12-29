# Roadmap TOC statuses

Role: DoD  
Tested revision: `317d4330` against `89165ac8`  
Verdict: PASSED

Bash syntax and Git whitespace checks passed. Eleven fixture rows verified all requested statuses, both rejection sources, existing checked and unchecked output, fallback, first-checkbox precedence, fence skipping and index exclusion. An unbalanced fence still produced a warning and exit status 1. Live repository entries confirmed the deferred, in-progress and rejection output, including an ordinary title about rejected writes that retained its checkbox.

The patch touches only the TOC script. Runtime and flight checks do not apply. No roadmap milestone is affected.

Next action: merge into main.
