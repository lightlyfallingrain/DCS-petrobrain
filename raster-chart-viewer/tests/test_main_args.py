"""`__main__`'s argument defaults: where a fit is read from and written to."""

from __future__ import annotations

from pathlib import Path

from raster_chart_viewer.__main__ import _DEFAULT_FITS_DIR, _parse_args


def test_fits_default_to_the_committed_fits_dir() -> None:
    # U12 reversed (user, 2026-12-15): the accepted fits are committed, so a
    # fresh --state-dir never leaves the viewer without them.
    args = _parse_args(["--dcs-install", "x", "--state-dir", "/some/state"])
    assert args.fits_dir == _DEFAULT_FITS_DIR
    assert _DEFAULT_FITS_DIR.name == "fits"
    assert _DEFAULT_FITS_DIR.parent == Path(__file__).resolve().parent.parent


def test_an_explicit_fits_dir_wins() -> None:
    args = _parse_args(["--dcs-install", "x", "--fits-dir", "/other"])
    assert args.fits_dir == Path("/other")
