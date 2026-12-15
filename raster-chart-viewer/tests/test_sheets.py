from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from raster_chart_viewer import sheets as sheets_module
from raster_chart_viewer.chartfit import AffinePiece, ChartFit
from raster_chart_viewer.sheets import (
    DEFAULT_WIDTH_M,
    DRAFT_TTL_S,
    DRAFTS_PER_TERRAIN_MAX,
    MARKS_PER_SHEET_MAX,
    POINTS_PER_SHEET_MAX,
    PUBLISHED_PER_TERRAIN_MAX,
    STATE_DRAFT,
    SheetError,
    SheetStore,
    api_point_to_xz,
)

# Identity-ish affine, 1 chart px per DCS metre, over a 100 km x 100 km
# box -- keeps test arithmetic trivial (px == x/z numerically).
_PIECE = AffinePiece(
    x_min=-100_000.0,
    x_max=100_000.0,
    z_min=-100_000.0,
    z_max=100_000.0,
    a=1.0,
    b=0.0,
    c=0.0,
    d=0.0,
    e=1.0,
    f=0.0,
)


def _fit() -> ChartFit:
    return ChartFit(
        terrain="Syria",
        tier="32m",
        fit_id="test-fit",
        pieces=(_PIECE,),
        source="synthetic, for tests",
        confidence="provisional",
        dcs_version="2.9.32",
        accept_median_m=42.0,
        accept_max_m=95.0,
    )


def _store(tmp_path: Path, key: str = "Syria", terrain: str = "Syria") -> SheetStore:
    return SheetStore(key, terrain, _fit(), tmp_path / f"hq-sheets-{key}.json")


def _circle(x: float = 100.0, y: float = 200.0, **extra: object) -> dict[str, object]:
    body: dict[str, object] = {
        "kind": "circle",
        "at": [x, y],
        "radius_m": 500.0,
        "color": "red",
    }
    body.update(extra)
    return body


def _publish_one(store: SheetStore, name: str = "Route") -> str:
    sheet = store.create_draft(name)
    store.add_marks(sheet.id, [_circle()])
    store.publish(sheet.id)
    return sheet.id


# --- api_point_to_xz -------------------------------------------------------


def test_api_point_to_xz_maps_y_to_z() -> None:
    # Pinned against a real beacon's `position` -- the Latakia ILS
    # glideslope quoted verbatim in `world-model/src/dcs_data/
    # beacons.py`'s own module docstring: `position = { 43058.035156,
    # 28.401319, 5704.970703 }` is `{x, elevation, z}` (the DCS-plane
    # `z`, not elevation, is the third value -- that module's own
    # Finding 1). So this beacon's DCS `z` is 5704.970703, and the
    # `.miz` 2-D form calls that same east coordinate `y`: a swapped
    # axis here would land this point ~5.7 km off, not hundreds of km,
    # but still well outside `~100 m` acceptance (plan U6) -- exactly
    # the silent-wrongness this pin exists to catch.
    x, z = api_point_to_xz(x=43058.035156, y=5704.970703)
    assert (x, z) == (43058.035156, 5704.970703)


# --- create_draft ----------------------------------------------------------


def test_create_draft_trims_and_bounds_name(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("  Route   One  ")
    assert sheet.name == "Route One"
    assert sheet.state == STATE_DRAFT


def test_create_draft_rejects_non_string_name(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with pytest.raises(SheetError) as exc:
        store.create_draft(123)
    assert exc.value.status == 400


def test_create_draft_rejects_empty_name(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with pytest.raises(SheetError) as exc:
        store.create_draft("   ")
    assert exc.value.status == 400


def test_create_draft_too_many_drafts(tmp_path: Path) -> None:
    store = _store(tmp_path)
    for i in range(DRAFTS_PER_TERRAIN_MAX):
        store.create_draft(f"draft {i}")
    with pytest.raises(SheetError) as exc:
        store.create_draft("one too many")
    assert exc.value.status == 429
    assert exc.value.error == "too_many_drafts"


def test_create_draft_too_many_published(tmp_path: Path) -> None:
    store = _store(tmp_path)
    for i in range(PUBLISHED_PER_TERRAIN_MAX):
        _publish_one(store, f"sheet {i}")
    with pytest.raises(SheetError) as exc:
        store.create_draft("one too many")
    assert exc.value.status == 429
    assert exc.value.error == "too_many_sheets"


def test_draft_expires_after_ttl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("stale")
    # Simulate time passing without a real sleep: move the sheet's own
    # created_at back past the TTL, then trigger the lazy expiry sweep
    # via another create_draft call.
    sheet.created_at -= DRAFT_TTL_S + 1
    store.create_draft("fresh")
    with pytest.raises(SheetError) as exc:
        store.add_marks(sheet.id, [_circle()])
    assert exc.value.status == 404


# --- add_marks ---------------------------------------------------------


def test_add_marks_converts_to_chart_px(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("Route")
    total = store.add_marks(sheet.id, [_circle(100.0, 200.0, radius_m=50.0)])
    assert total == 1
    listing = store.list_since(0)
    # Not yet published: invisible to GET.
    assert "sheets" not in listing or listing["sheets"] == []


def test_add_marks_unknown_sheet_404(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with pytest.raises(SheetError) as exc:
        store.add_marks("not-a-real-id", [_circle()])
    assert exc.value.status == 404


def test_add_marks_not_a_draft_409(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet_id = _publish_one(store)
    with pytest.raises(SheetError) as exc:
        store.add_marks(sheet_id, [_circle()])
    assert exc.value.status == 409
    assert exc.value.error == "not_a_draft"


def test_add_marks_off_chart_is_422_with_mark_index(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("Route")
    with pytest.raises(SheetError) as exc:
        store.add_marks(sheet.id, [_circle(), _circle(x=10_000_000.0)])
    assert exc.value.status == 422
    assert exc.value.extra["mark_index"] == 1
    assert "reason" in exc.value.extra


def test_add_marks_batch_is_atomic(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("Route")
    store.add_marks(sheet.id, [_circle()])  # one good mark, stored
    with pytest.raises(SheetError):
        # A batch with a bad second mark must store neither -- the
        # sheet keeps exactly the one mark from the earlier call, not
        # two or three.
        store.add_marks(sheet.id, [_circle(), _circle(radius_m=-1.0)])
    store.publish(sheet.id)
    listing = store.list_since(0)
    assert len(listing["sheets"][0]["marks_px"]) == 1


@pytest.mark.parametrize(
    "mark,reason_contains",
    [
        ({"kind": "bogus", "color": "red"}, "kind"),
        ({"kind": "circle", "color": "green", "at": [0, 0], "radius_m": 500}, "color"),
        (
            {"kind": "circle", "color": "red", "at": [0, math.nan], "radius_m": 500},
            "at",
        ),
        ({"kind": "circle", "color": "red", "at": [0, 0], "radius_m": 5}, "radius_m"),
        (
            {"kind": "polyline", "color": "red", "points": [[0, 0]]},
            "points",
        ),
        (
            {"kind": "text", "color": "red", "at": [0, 0], "text": "", "size_m": 100},
            "text",
        ),
    ],
)
def test_add_marks_validation_reasons(
    tmp_path: Path, mark: dict[str, object], reason_contains: str
) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("Route")
    with pytest.raises(SheetError) as exc:
        store.add_marks(sheet.id, [mark])
    assert exc.value.status == 422
    assert reason_contains in exc.value.extra["reason"]


def test_add_marks_polyline_and_text_round_trip_px(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("Route")
    store.add_marks(
        sheet.id,
        [
            {
                "kind": "polyline",
                "color": "blue",
                "points": [[0.0, 0.0], [1000.0, 2000.0]],
            },
            {
                "kind": "text",
                "color": "black",
                "at": [500.0, 500.0],
                "text": "Checkpoint",
                "size_m": 200.0,
            },
        ],
    )
    store.publish(sheet.id)
    marks = store.list_since(0)["sheets"][0]["marks_px"]
    assert marks[0]["kind"] == "polyline"
    assert marks[0]["points"] == [[0.0, 0.0], [1000.0, 2000.0]]
    assert marks[1]["kind"] == "text"
    assert marks[1]["text"] == "Checkpoint"


_BOX = [[0.0, 0.0], [0.0, 2000.0], [1000.0, 2000.0], [1000.0, 0.0], [0.0, 0.0]]


def test_backdrop_fill_on_a_closed_polyline_reaches_the_page_and_survives_restart(
    tmp_path: Path,
) -> None:
    """MI-B12 (user, 2026-12-16): tag boxes get a translucent dark backdrop."""
    store = _store(tmp_path)
    sheet = store.create_draft("Tags")
    store.add_marks(
        sheet.id,
        [
            {"kind": "polyline", "color": "red", "points": _BOX, "fill": "backdrop"},
            {"kind": "polyline", "color": "red", "points": _BOX},
        ],
    )
    store.publish(sheet.id)
    marks = store.list_since(0)["sheets"][0]["marks_px"]
    assert marks[0]["fill"] == "backdrop"
    assert "fill" not in marks[1]
    reloaded = SheetStore("Syria", "Syria", _fit(), tmp_path / "hq-sheets-Syria.json")
    reloaded_marks = reloaded.list_since(0)["sheets"][0]["marks_px"]
    assert reloaded_marks[0]["fill"] == "backdrop"
    assert "fill" not in reloaded_marks[1]


@pytest.mark.parametrize(
    ("fill", "points", "reason"),
    [
        ("pink", _BOX, "fill must be one of"),
        (1, _BOX, "fill must be one of"),
        ("backdrop", _BOX[:-1], "fill needs a closed polyline"),
    ],
)
def test_bad_fill_is_refused(
    tmp_path: Path, fill: object, points: list[list[float]], reason: str
) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("Tags")
    with pytest.raises(SheetError) as exc:
        store.add_marks(
            sheet.id,
            [{"kind": "polyline", "color": "red", "points": points, "fill": fill}],
        )
    assert exc.value.status == 422
    assert reason in exc.value.extra["reason"]


def test_add_marks_too_many_marks(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("Route")
    store.add_marks(sheet.id, [_circle()] * MARKS_PER_SHEET_MAX)
    with pytest.raises(SheetError) as exc:
        store.add_marks(sheet.id, [_circle()])
    assert exc.value.status == 422
    assert "too many marks" in exc.value.extra["reason"]


def test_add_marks_too_many_points(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("Route")
    big_polyline = {
        "kind": "polyline",
        "color": "red",
        "points": [[float(i), 0.0] for i in range(1000)],
    }
    # 5 * 1000 = 5000 == POINTS_PER_SHEET_MAX, the 6th pushes over.
    assert POINTS_PER_SHEET_MAX == 5000
    store.add_marks(sheet.id, [big_polyline] * 5)
    with pytest.raises(SheetError) as exc:
        store.add_marks(
            sheet.id,
            [{"kind": "circle", "color": "red", "at": [0.0, 0.0], "radius_m": 500.0}],
        )
    assert "too many points" in exc.value.extra["reason"]


def test_add_marks_rejects_non_list(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("Route")
    with pytest.raises(SheetError) as exc:
        store.add_marks(sheet.id, "not a list")
    assert exc.value.status == 422


# --- Stage 2.5 (U20): a polyline gains a split point at a fit-piece seam --


def _two_piece_fit() -> ChartFit:
    """Two identity-affine pieces sharing the seam `x = 50` -- px equals
    DCS x/z numerically on both sides, so a test can assert the exact
    inserted split point without doing any projection arithmetic of its
    own."""
    identity = {"a": 1.0, "b": 0.0, "c": 0.0, "d": 0.0, "e": 1.0, "f": 0.0}
    west = AffinePiece(x_min=0.0, x_max=50.0, z_min=-1000.0, z_max=1000.0, **identity)
    east = AffinePiece(x_min=50.0, x_max=100.0, z_min=-1000.0, z_max=1000.0, **identity)
    return ChartFit(
        terrain="Syria",
        tier="32m",
        fit_id="two-piece",
        pieces=(west, east),
        source="synthetic, for tests",
        confidence="provisional",
        dcs_version="2.9.32",
        accept_median_m=42.0,
        accept_max_m=95.0,
    )


def test_add_marks_polyline_gains_a_split_point_at_a_piece_seam(tmp_path: Path) -> None:
    store = SheetStore(
        "Syria", "Syria", _two_piece_fit(), tmp_path / "hq-sheets-seam.json"
    )
    sheet = store.create_draft("Route")
    store.add_marks(
        sheet.id,
        [{"kind": "polyline", "color": "blue", "points": [[10.0, 0.0], [90.0, 0.0]]}],
    )
    store.publish(sheet.id)
    marks = store.list_since(0)["sheets"][0]["marks_px"]
    points = marks[0]["points"]
    assert len(points) == 3
    assert [p[0] for p in points] == pytest.approx([10.0, 50.0, 90.0], abs=1e-3)
    assert [p[1] for p in points] == pytest.approx([0.0, 0.0, 0.0], abs=1e-3)


def test_add_marks_polyline_within_one_piece_gains_no_split_point(
    tmp_path: Path,
) -> None:
    store = SheetStore(
        "Syria", "Syria", _two_piece_fit(), tmp_path / "hq-sheets-noseam.json"
    )
    sheet = store.create_draft("Route")
    store.add_marks(
        sheet.id,
        [{"kind": "polyline", "color": "blue", "points": [[10.0, 0.0], [20.0, 0.0]]}],
    )
    store.publish(sheet.id)
    marks = store.list_since(0)["sheets"][0]["marks_px"]
    assert [tuple(p) for p in marks[0]["points"]] == pytest.approx(
        [(10.0, 0.0), (20.0, 0.0)]
    )


def test_add_marks_polyline_too_many_points_after_seam_splitting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A lowered cap (3) that only the *split* points can push past --
    # the two raw points alone stay within it, so this isolates the
    # seam-splitting overflow guard (`sheets.py`'s own addition) from
    # the pre-existing raw-point-count check above it.
    monkeypatch.setattr(sheets_module, "POLYLINE_POINTS_MAX", 3)
    identity = {"a": 1.0, "b": 0.0, "c": 0.0, "d": 0.0, "e": 1.0, "f": 0.0}
    pieces = tuple(
        AffinePiece(
            x_min=float(i), x_max=float(i + 1), z_min=-1000.0, z_max=1000.0, **identity
        )
        for i in range(5)
    )
    fit = ChartFit(
        terrain="Syria",
        tier="32m",
        fit_id="many-pieces",
        pieces=pieces,
        source="synthetic, for tests",
        confidence="provisional",
        dcs_version="2.9.32",
        accept_median_m=42.0,
        accept_max_m=95.0,
    )
    store = SheetStore("Syria", "Syria", fit, tmp_path / "hq-sheets-overflow.json")
    sheet = store.create_draft("Route")
    with pytest.raises(SheetError) as exc:
        store.add_marks(
            sheet.id,
            [{"kind": "polyline", "color": "blue", "points": [[0.5, 0.0], [4.5, 0.0]]}],
        )
    assert exc.value.status == 422
    assert "after seam-splitting" in exc.value.extra["reason"]


# --- publish -------------------------------------------------------------


def test_publish_requires_at_least_one_mark(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("Route")
    with pytest.raises(SheetError) as exc:
        store.publish(sheet.id)
    assert exc.value.status == 409
    assert exc.value.error == "no_marks"


def test_publish_increments_revision_and_persists(tmp_path: Path) -> None:
    store = _store(tmp_path, "Syria")
    before = store.revision
    sheet_id = _publish_one(store)
    assert store.revision == before + 1
    state_path = tmp_path / "hq-sheets-Syria.json"
    assert state_path.is_file()
    on_disk = json.loads(state_path.read_text())
    assert on_disk["revision"] == before + 1
    assert any(s["id"] == sheet_id for s in on_disk["sheets"])


def test_publish_not_a_draft_409(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet_id = _publish_one(store)
    with pytest.raises(SheetError) as exc:
        store.publish(sheet_id)
    assert exc.value.status == 409


def test_publish_unknown_sheet_404(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with pytest.raises(SheetError) as exc:
        store.publish("nope")
    assert exc.value.status == 404


def test_publish_too_many_sheets(tmp_path: Path) -> None:
    store = _store(tmp_path)
    # A draft created and filled *before* the cap is reached must still
    # be refused at publish time, once filling the cap with other
    # sheets catches up to it -- publish's own check, not just create's.
    sheet = store.create_draft("Route")
    store.add_marks(sheet.id, [_circle()])
    for i in range(PUBLISHED_PER_TERRAIN_MAX):
        _publish_one(store, f"filler {i}")
    with pytest.raises(SheetError) as exc:
        store.publish(sheet.id)
    assert exc.value.status == 429
    assert exc.value.error == "too_many_sheets"


# --- delete_draft --------------------------------------------------------


def test_delete_draft_succeeds(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("Route")
    store.delete_draft(sheet.id)
    with pytest.raises(SheetError) as exc:
        store.add_marks(sheet.id, [_circle()])
    assert exc.value.status == 404


def test_delete_draft_published_409(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet_id = _publish_one(store)
    with pytest.raises(SheetError) as exc:
        store.delete_draft(sheet_id)
    assert exc.value.status == 409
    assert exc.value.error == "published"


def test_delete_draft_unknown_404(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with pytest.raises(SheetError) as exc:
        store.delete_draft("nope")
    assert exc.value.status == 404


# --- bin -----------------------------------------------------------------


def test_bin_removes_from_future_listing(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet_id = _publish_one(store)
    rev_before = store.revision
    store.bin(sheet_id)
    assert store.revision == rev_before + 1
    listing = store.list_since(rev_before)
    assert listing["sheets"] == []


def test_bin_is_idempotent(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet_id = _publish_one(store)
    store.bin(sheet_id)
    rev = store.revision
    store.bin(sheet_id)  # no error, no further revision bump
    assert store.revision == rev


def test_bin_unknown_sheet_404(tmp_path: Path) -> None:
    store = _store(tmp_path)
    with pytest.raises(SheetError) as exc:
        store.bin("nope")
    assert exc.value.status == 404


def test_bin_draft_is_not_published_409(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("Route")
    with pytest.raises(SheetError) as exc:
        store.bin(sheet.id)
    assert exc.value.status == 409


def test_tombstones_capped_oldest_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import raster_chart_viewer.sheets as sheets_module

    monkeypatch.setattr(sheets_module, "TOMBSTONES_MAX", 2)
    store = _store(tmp_path)
    ids = [_publish_one(store, f"sheet {i}") for i in range(3)]
    for sheet_id in ids:
        store.bin(sheet_id)
    # The oldest tombstone (ids[0]) must be the one dropped, not an
    # arbitrary one -- confirmed by re-binning: an evicted id is truly
    # gone (404), the two newer ones are still known (idempotent 200).
    with pytest.raises(SheetError) as exc:
        store.bin(ids[0])
    assert exc.value.status == 404
    store.bin(ids[1])  # still known -- no raise
    store.bin(ids[2])  # still known -- no raise


# --- list_since -----------------------------------------------------------


def test_list_since_unchanged_omits_sheets(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _publish_one(store)
    rev = store.revision
    listing = store.list_since(rev)
    assert listing == {"revision": rev}


def test_list_since_changed_returns_full_list(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet_id = _publish_one(store)
    listing = store.list_since(0)
    assert listing["revision"] == store.revision
    assert [s["id"] for s in listing["sheets"]] == [sheet_id]


def test_list_since_never_shows_drafts(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.create_draft("secret draft")
    listing = store.list_since(0)
    assert listing.get("sheets", []) == []


# --- persistence across restart -------------------------------------------


def test_persistence_across_restart(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet_id = _publish_one(store)
    rev = store.revision

    reloaded = SheetStore("Syria", "Syria", _fit(), tmp_path / "hq-sheets-Syria.json")
    assert reloaded.revision == rev
    listing = reloaded.list_since(0)
    assert [s["id"] for s in listing["sheets"]] == [sheet_id]


# --- reload-time recompute/fallback (Required Fix 1, review-stage3-4.md) ---
#
# `_mark_from_disk` re-derives px from the stored x/z under *this run's*
# fit, falling back to the originally-stored px only when the point is
# off-chart under the newly-loaded fit (module docstring). Every other
# reload test in this file (including `test_persistence_across_restart`
# above) reloads under the *same* fit object, so the recompute always
# trivially succeeds and the fallback branch is never exercised. These
# two cases cover both halves of that branch.


def _fit_with_piece(piece: AffinePiece, fit_id: str = "refit") -> ChartFit:
    return ChartFit(
        terrain="Syria",
        tier="32m",
        fit_id=fit_id,
        pieces=(piece,),
        source="synthetic, for tests",
        confidence="provisional",
        dcs_version="2.9.32",
        accept_median_m=42.0,
        accept_max_m=95.0,
    )


def test_reload_off_chart_under_new_fit_falls_back_to_stored_px(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    sheet_id = _publish_one(store)  # circle at (100.0, 200.0), the only
    # point this sheet has -- under `_fit()`'s identity-scale piece its
    # stored px is (100.0, 200.0), radius_px 500.0, width_px
    # `DEFAULT_WIDTH_M`.

    # A piece whose valid region does not cover (100.0, 200.0) at all --
    # the mark is off-chart under this fit, so `_mark_from_disk` must
    # fall back to the px stored on disk rather than drop the mark.
    excluding_piece = AffinePiece(
        x_min=1_000.0,
        x_max=2_000.0,
        z_min=1_000.0,
        z_max=2_000.0,
        a=1.0,
        b=0.0,
        c=0.0,
        d=0.0,
        e=1.0,
        f=0.0,
    )
    reloaded = SheetStore(
        "Syria",
        "Syria",
        _fit_with_piece(excluding_piece),
        tmp_path / "hq-sheets-Syria.json",
    )
    listing = reloaded.list_since(0)
    marks = listing["sheets"][0]["marks_px"]
    assert [s["id"] for s in listing["sheets"]] == [sheet_id]
    assert marks[0]["at"] == [100.0, 200.0]
    assert marks[0]["radius_px"] == 500.0
    assert marks[0]["width_px"] == DEFAULT_WIDTH_M


def test_reload_on_chart_under_new_fit_recomputes_px(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet_id = _publish_one(store)  # circle at (100.0, 200.0)

    # A piece that still covers (100.0, 200.0) but at double the scale --
    # the point is on-chart, so `_mark_from_disk` must recompute from the
    # stored x/z rather than keep the stale px from the original fit.
    doubled_piece = AffinePiece(
        x_min=-100_000.0,
        x_max=100_000.0,
        z_min=-100_000.0,
        z_max=100_000.0,
        a=2.0,
        b=0.0,
        c=0.0,
        d=0.0,
        e=2.0,
        f=0.0,
    )
    reloaded = SheetStore(
        "Syria",
        "Syria",
        _fit_with_piece(doubled_piece),
        tmp_path / "hq-sheets-Syria.json",
    )
    listing = reloaded.list_since(0)
    marks = listing["sheets"][0]["marks_px"]
    assert [s["id"] for s in listing["sheets"]] == [sheet_id]
    assert marks[0]["at"] == [200.0, 400.0]
    assert marks[0]["radius_px"] == 1000.0
    assert marks[0]["width_px"] == DEFAULT_WIDTH_M * 2.0


def test_has_sheet(tmp_path: Path) -> None:
    store = _store(tmp_path)
    sheet = store.create_draft("Route")
    assert store.has_sheet(sheet.id)
    assert not store.has_sheet("nope")


def test_fit_summary(tmp_path: Path) -> None:
    store = _store(tmp_path)
    summary = store.fit_summary()
    assert summary == {
        "confidence": "provisional",
        "accept_median_m": 42.0,
        "accept_max_m": 95.0,
    }
