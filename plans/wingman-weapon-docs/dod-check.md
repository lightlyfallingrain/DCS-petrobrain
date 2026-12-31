# Wingman weapon names documentation definition of done

**PASSED** in Codex light mode at `cea737b062195ae8a01d66599ae9209230bf41c4`.

- The API lists `"missiles"`, `"guns"`, and `"rockets"`, matching the exact keys the Lua action looks up in `SPOKEN_WEAPONS`. The default matches the runtime order and the simulator hook's fallback to its first choice when none are carried.
- The diff updates only the requested API entry. Independent attack and radio checks passed all 99 tests. `git diff --check` passed.
- This documentation change adds no runtime behavior, dependency, or roadmap work. Offline checks cover the documented contract.

Next action is integration into `main`.
