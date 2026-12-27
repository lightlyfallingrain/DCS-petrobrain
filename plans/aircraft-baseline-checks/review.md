# Aircraft baseline fixes review

Role: Reviewer  
Assessed revision: `89617aadc22616cd048c4c3d4e054bc07f0dc3f9`  
Verdict: **APPROVED.**

- Collector shutdown marks intent before waking a pending accept and always closes the listener after an OS shutdown error. Genuine accept errors still log and retry. The loopback check covers repeated closure on an ephemeral port.
- All six fixture files match the recovered historical streams token for token. Comparison keeps exact sample counts, row widths, frame labels, nils, and trace parity. Numeric tolerance covers measured roundoff. Counterfactuals require a numeric difference beyond that tolerance. Production flight Lua is outside the diff.
- Independently passed seven selected Lua 5.1 and collector checks, five LuaJIT flight checks, and `git diff --check`. Full-suite and non-Linux socket behavior were outside this review run.
