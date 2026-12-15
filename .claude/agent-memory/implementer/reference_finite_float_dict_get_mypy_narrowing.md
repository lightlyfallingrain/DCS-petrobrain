---
name: reference-finite-float-dict-get-mypy-narrowing
description: mypy cannot narrow Any|None from dict.get(key) across two calls (_is_finite_number then float()) -- use a single _finite_float(value) -> float | None helper instead
metadata:
  type: reference
---

When validating an untrusted `dict[str, Any]` field that must be a finite number (wire parse,
JSON body, Lua/Hook payload -- root `CLAUDE.md`'s "every float that crosses a boundary" rule),
calling `_is_finite_number(value)` and then separately `float(value)` on the same `raw.get(key)`
result fails `mypy --strict`: the dict lookup's `Any | None` is never narrowed by an `isinstance`
check performed through a separate function call, only by an inline `isinstance(...)` in the same
expression.

**Fix**: one helper that does both steps and returns the narrowed type directly:

```python
def _finite_float(value: Any) -> float | None:
    return float(value) if _is_finite_number(value) else None
```

Call sites become `raw = _finite_float(op.get("toIndex")); if raw is None: raise ...` — one call,
no repeated `_is_finite_number` + `float()` pair on the same `Any`-typed value.

Seen twice in this codebase doing the exact same validation independently: `raster-chart-viewer/
src/raster_chart_viewer/sheets.py` had it first; `mission_layers.py` (RC-5 Stage 2,
`plans/kneeboard-sync/plan.md`) hit the identical mypy errors and fixed it the same way. Check for
an existing `_finite_float`/equivalent in the module (or a sibling module in the same subproject)
before re-deriving this from scratch -- it is a recurring trap, not a one-off.
