# WB-6 — Self-review

Role: self-review (non-agentic workflow; not an independent review or DoD). Assessed revision:
`6c3ddc79` (`feature/wb-6-attack`). **Verdict: PASS.**

## Decision coverage

| Decision | Where |
|---|---|
| U1 no end-of-attack triggers | none added |
| U2 dropped order logged only | hook logs `ERR|...` / DCS drop not reported; risk in plan |
| U3 synthetic only | no flight card |
| U4 no time limit | `Wingbrain._check_attack` ends on life ≤ 0 or target gone only; `test_no_time_limit` (600 s) |
| U5 named weapon used alone | body sends one-item list; hook skips the ammo check for one weapon; `test_named_weapon_is_used_alone_even_if_not_carried` |
| Design (`%q` splice, friendly/missing refused, default order) | hook `ATTACK_BODY`, `buildGoal`; tests below |

## Findings

- Fixed: a missing `Weapon.MissileCategory` enum would have failed every default-order attack; now
  treated as "no AAM to exclude" (`6c3ddc79`, test added).
- Accepted limit: a refused order (friendly or missing target) or a DCS-dropped one leaves the wingbrain
  holding `attack` while the target lives, until a new goal (U2/U4). WB-7 resolves targets from belief.

## Security and performance

- Target name crosses LAN → collector → loopback hook. Checked at all three layers: string, 1–128 UTF-8
  bytes, no control characters; spliced with `%q` inside a pcall'd chunk. `test_quoted_name_is_data_not_code`
  shows a quote-breaking name stays data. Weapon splices are hook-side indices, never input.
- Cost: one `getAmmo` per new attack goal; per-tick work is one dict lookup.

## Checks run

- aircraft-layer at `6c3ddc79`: `subproject-checks.sh --verify` passed; full suite 2312 passed, 12 xfailed;
  `luac5.1 -p` on the hook; bridged chunks compiled and run by the Lua tests.
- body-layer at `e260b8ff` (unchanged since): `--verify` passed; full suite 5041 passed, 4 xfailed.
