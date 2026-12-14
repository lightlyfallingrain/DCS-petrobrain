---
name: ruff-noqa-placement-on-collapsed-raise
description: ruff format can silently drop a # noqa comment when it collapses a wrapped raise ValueError(...) onto one line, and TRY004 only fires on a standalone isinstance type-check, not one combined with "is not None and" -- causing a format/check ping-pong until the noqa sits on the final collapsed line
metadata:
  type: feedback
---

When `if not isinstance(x, T): raise ValueError(...)` is written across multiple lines with
`# noqa: TRY004` attached to the `raise ValueError(  # noqa: TRY004` opening-paren line, running
`ruff format` to collapse it onto one line (because it now fits under the line-length limit)
silently drops the comment entirely — it does not move it to the end of the collapsed line.
Running `ruff check` afterwards then re-flags `TRY004`, since the collapsed form has no comment.
Re-adding the comment to the open-paren line and re-running `format` repeats the cycle: format
collapses and drops it, check re-flags it.

**Fix:** write the `# noqa: TRY004` on the *final* single-line form directly (after the closing
paren), not on an intermediate wrapped line, before running `ruff format`. Once in that position,
format leaves it alone.

**Also discovered in the same pass:** `TRY004` ("prefer TypeError for invalid type") only fires on
a *standalone* `if not isinstance(x, T): raise ValueError(...)`. The same check combined with a
`None`-guard — `if x is not None and not isinstance(x, T): raise ValueError(...)` — does **not**
trigger it, so no `noqa` is needed (and one placed there gets flagged as *unused* by `RUF100`,
which `ruff check --fix` will remove). Don't blanket-apply `# noqa: TRY004` to every isinstance+raise
site; check each one — `ruff check` after a clean `ruff format` is the arbiter.

**Why:** this project (root `CLAUDE.md` "Sane values, always" / boundary-value rule) raises
`ValueError` rather than `TypeError` at every boundary-parse site, by established convention
(`body-layer/src/belief/mission_phase.py`, `body-layer/src/mission_reading_client.py` already carry
the same `# noqa: TRY004` pattern) — so this isn't a rule to silence project-wide, just to place
correctly case by case.

**How to apply:** when adding a `ValueError`-after-`isinstance` boundary check, run `ruff format`
first, then `ruff check`, and only then decide whether a `noqa` is needed and where it lands —
never add the comment speculatively before the final formatted shape exists.
