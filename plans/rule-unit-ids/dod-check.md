# Lua flight unit IDs definition of done

- Role — independent DoD
- Tested revision — `769cc8ea9681db6a969e0151799e4da3abab8224`
- Reviewed code — `8ed99c298d7aa1e9c5e79e387b2a670a8ee21ba8`
- Verdict — **PASSED**

E1–E3 are covered by the Lua census, collector transport and rule dispatch regressions. The live rule context reads the mission-matched roster through the manager. Solo aircraft expose the player ID. The native Lua table pairs each available active wingbrain ID with its existing flight number and stays isolated from rule mutations. Human slots, missing IDs, lost members, failed reads, mission changes and stop are covered. The review and risk approvals match the tested code. No user decision or roadmap milestone remains open for this change.

- Aircraft-layer full suite passed with 2497 passed, 6 skipped and 12 expected failures.
- Body-layer full suite passed with 5304 passed and 4 expected failures.
- Ruff format, Ruff lint and mypy passed in both linked subproject environments. Lua 5.1 syntax passed for the mission-start hook and both changed embedded census chunks. The feature diff passed `git diff --check`.

An earlier full run exhausted the system temporary filesystem. Both suites passed on a fresh run using the workspace volume for temporary files. Verification was offline. The updated hook and collector deploy together, and no live DCS run was performed.

Ready for local integration.
