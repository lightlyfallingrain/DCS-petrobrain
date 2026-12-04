---
name: reuse-test-harness-for-independent-digest-check
description: How to independently verify a pinned "no behaviour change" Lua digest beyond the implementer's one scenario, by reusing test_flight_control_lua.py's own harness against two file versions.
metadata:
  type: reference
---

When a Stage 0 (or any "no new flying behaviour") commit pins a single SHA-256 digest of
`LoSetCommand` writes as proof of bit-identity, don't take the one scenario on trust — the project's
own precedent (BL-B150 review addendum, 24 seeded random flights/2,500 steps each) is to widen the
check yourself before approving.

**Recipe** (used on BL-B154 Stage 0, `plans/flight-law-one-law/review-stage0.md`):

1. `git show <base-sha>:aircraft-layer/dcs-export/Petrobrain/flight_control.lua > base.lua` and the
   same for the new commit's file, into a scratch dir outside the repo.
2. From a Python script run via the **aircraft-layer venv** (`aircraft-layer/.venv/bin/python3` —
   the system Python lacks `pytest`), `sys.path.insert` the subproject's `tests/` and `src/` dirs and
   `import test_flight_control_lua as m`. Its `_run()`/`_PREAMBLE`/`_CORE_HELPERS` machinery already
   assembles a full mock-DCS Lua harness; you don't need to rebuild it.
3. Monkeypatch `m._FLIGHT_CONTROL_LUA = Path(...)` to point at `base.lua` or `new.lua` before calling
   `m._run(driver)` — the module-level `Path` constant is read fresh inside `_run`, so this swap works
   cleanly between calls.
4. Generate many randomised drivers (varying entry speed/heading, 0–3 random goals among
   altitude/heading/speed at random times, random attitude-rate sinusoids, gusts, AGL variation,
   several hundred to ~1200 steps each) and compare the `W ...` (write) lines between base and new,
   full `%.17g` precision, across ~24+ seeds.
5. Also run the "flag present but no new law"/"new modules + trace on" variants (self-comparison on
   the new file only, via `m._run(driver, patches={...})`) across several random seeds, not just the
   implementer's one pinned scenario.

Caveat discovered while building this: a random "turn" goal (`set_desired({turn = "left"})`) crashes
the harness — `law_apply_goal` expects `goal.turn` to be a signed number (sign of a rate), not the
`turn_dir` string the test file's own `set_desired` helper writes elsewhere; drop "turn" from the
randomised goal kinds and stick to alt/heading/speed goals, which all work through the real wire
shape (`goal.alt_m`, `goal.heading_deg`, `goal.ias_kmh`).

24 random flights (~20,800 steps) + 10 flag/trace-variant flights found zero mismatches on BL-B154
Stage 0 — materially stronger evidence than the implementer's single 600-step digest, for about 15
minutes of extra work. Worth doing on every "pinned digest proves no change" claim, not just when the
digest looks thin.
