"""Assertions for historical flight bench samples."""

from __future__ import annotations

import math
from pathlib import Path

_FIXTURES = Path(__file__).parent / "fixtures" / "flight_samples"
# Per-value desktop floating-point drift is enough to change legacy text hashes.
# Lua 5.1 and LuaJIT reference replays differed by at most 2.44e-14 per control.
_TOLERANCE = 1e-12


def assert_samples(
    actual: list[str], fixture: str, *, labels: int = 0, changed: bool = False
) -> None:
    expected = (_FIXTURES / f"{fixture}.txt").read_text(encoding="utf-8").splitlines()
    assert len(actual) == len(expected), fixture
    mismatch = None
    for row, (received, reference) in enumerate(zip(actual, expected, strict=True), 1):
        values, baseline = received.split(), reference.split()
        assert len(values) == len(baseline), f"{fixture} row {row}"
        assert values[:labels] == baseline[:labels], f"{fixture} row {row}"
        for column, (value, wanted) in enumerate(
            zip(values[labels:], baseline[labels:], strict=True), labels + 1
        ):
            location = f"{fixture} row {row}, column {column}"
            if value == "nil" or wanted == "nil":
                assert value == wanted, location
                continue
            number, original = float(value), float(wanted)
            assert math.isfinite(number) and math.isfinite(original), location
            if mismatch is None and not math.isclose(
                number, original, abs_tol=_TOLERANCE, rel_tol=_TOLERANCE
            ):
                mismatch = f"{location}: got {value}, expected {wanted}"
    if changed:
        assert mismatch is not None, f"{fixture}: expected a change above {_TOLERANCE}"
    else:
        assert mismatch is None, mismatch
