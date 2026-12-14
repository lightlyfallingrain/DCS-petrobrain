"""`__main__`'s argument defaults: where a fit is read from and written to."""

from __future__ import annotations

from pathlib import Path

from raster_chart_viewer.__main__ import _parse_args


def test_fits_default_to_the_gitignored_state_dir() -> None:
    # U12: a fit is measured off ED's chart pictures, so it must never land
    # in a tracked directory of this public repository.
    args = _parse_args(["--dcs-install", "x", "--state-dir", "/some/state"])
    assert args.fits_dir == Path("/some/state/fits")
    default = _parse_args(["--dcs-install", "x"])
    assert default.fits_dir == default.state_dir / "fits"


def test_an_explicit_fits_dir_wins() -> None:
    args = _parse_args(["--dcs-install", "x", "--fits-dir", "/other"])
    assert args.fits_dir == Path("/other")
