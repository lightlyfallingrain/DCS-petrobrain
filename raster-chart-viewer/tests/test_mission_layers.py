from __future__ import annotations

import json
import math
from pathlib import Path

from raster_chart_viewer.mission_layers import (
    FIRST_LAYER_ID,
    FIRST_LAYER_NAME,
    MAX_LAYERS_PER_MISSION,
    MAX_OPS_PER_BATCH,
    MAX_POINTS_PER_STROKE,
    MAX_STROKES_PER_LAYER,
    STROKE_WIDTH_PX_MAX,
    MissionLayerStore,
    OpsError,
    _document_json,
    fresh_layers_document,
    is_valid_mission_key,
)

_KEY = "aaaaaaaaaaaa"


def _store(tmp_path: Path, key: str = _KEY) -> MissionLayerStore:
    return MissionLayerStore(key, tmp_path / f"mission-layers-{key}.json")


def _add_stroke_op(
    layer_id: str = FIRST_LAYER_ID,
    stroke_id: str = "S1",
    color: str = "red",
    points: list[list[float]] | None = None,
) -> dict[str, object]:
    return {
        "op": "add_stroke",
        "layerId": layer_id,
        "strokeId": stroke_id,
        "color": color,
        "points": points if points is not None else [[1.0, 2.0], [3.0, 4.0]],
    }


# --- is_valid_mission_key --------------------------------------------------


def test_is_valid_mission_key_accepts_twelve_lowercase_hex() -> None:
    assert is_valid_mission_key("0123456789ab")


def test_is_valid_mission_key_rejects_wrong_length() -> None:
    assert not is_valid_mission_key("0123456789abc")
    assert not is_valid_mission_key("0123456789a")


def test_is_valid_mission_key_rejects_uppercase_or_non_hex() -> None:
    assert not is_valid_mission_key("0123456789AB")
    assert not is_valid_mission_key("zzzzzzzzzzzz")


# --- fresh_layers_document --------------------------------------------------


def test_fresh_layers_document_shape() -> None:
    doc = fresh_layers_document()
    assert doc == {
        "revision": 0,
        "layers": [
            {
                "id": FIRST_LAYER_ID,
                "name": FIRST_LAYER_NAME,
                "visible": True,
                "strokes": [],
            }
        ],
    }


# --- construction / snapshot of an empty store -----------------------------


def test_new_store_has_no_layers_until_first_apply(tmp_path: Path) -> None:
    # A store constructed fresh (no file on disk yet) starts with zero
    # layers internally -- server.py never serves this directly
    # (fresh_layers_document is what an unseen key answers), but
    # snapshot_since must still behave sanely if asked.
    store = _store(tmp_path)
    assert store.revision == 0
    snap = store.snapshot_since(0)
    assert snap == {"revision": 0}
    snap_mismatch = store.snapshot_since(5)
    assert snap_mismatch["revision"] == 0
    assert snap_mismatch["layers"] == []


# --- apply_ops: add_stroke bootstraps a fresh layer -------------------------


def test_apply_ops_add_stroke_on_fresh_store_bootstraps_layer_one(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    rev = store.apply_ops([_add_stroke_op()])
    assert rev == 1
    snap = store.snapshot_since(0)
    assert snap["revision"] == 1
    assert len(snap["layers"]) == 1
    layer = snap["layers"][0]
    assert layer["id"] == FIRST_LAYER_ID
    assert layer["name"] == FIRST_LAYER_NAME
    assert len(layer["strokes"]) == 1
    stroke = layer["strokes"][0]
    assert stroke["id"] == "S1"
    assert stroke["color"] == "red"
    assert stroke["points"] == [[1.0, 2.0], [3.0, 4.0]]
    assert "widthPx" not in stroke


def test_apply_ops_persists_to_disk(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op()])
    state_path = tmp_path / f"mission-layers-{_KEY}.json"
    assert state_path.is_file()
    on_disk = json.loads(state_path.read_text())
    assert on_disk["revision"] == 1
    assert on_disk["layers"][0]["strokes"][0]["id"] == "S1"


def test_apply_ops_empty_batch_errors_and_persists_nothing(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        store.apply_ops([])
        raised = False
    except OpsError as exc:
        raised = True
        assert exc.status == 422
    assert raised
    assert not (tmp_path / f"mission-layers-{_KEY}.json").exists()


def test_apply_ops_not_a_list_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        store.apply_ops({"not": "a list"})
        raised = False
    except OpsError:
        raised = True
    assert raised


def test_apply_ops_over_batch_cap_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    ops = [_add_stroke_op(stroke_id=f"S{i}") for i in range(MAX_OPS_PER_BATCH + 1)]
    try:
        store.apply_ops(ops)
        raised = False
    except OpsError as exc:
        raised = True
        assert exc.status == 422
        assert exc.extra["op_index"] == MAX_OPS_PER_BATCH
    assert raised
    assert store.revision == 0


# --- atomicity: one bad op in a batch stores none of it ---------------------


def test_apply_ops_batch_atomic_on_failure(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op(stroke_id="S1")])
    assert store.revision == 1

    bad_batch = [
        _add_stroke_op(stroke_id="S2"),
        {
            "op": "add_layer",
            "layerId": "L2",
            "name": "x" * 1000,
        },  # too long is trimmed, not bad
        {"op": "rename_layer", "layerId": "does-not-exist", "name": "x"},
    ]
    try:
        store.apply_ops(bad_batch)
        raised = False
    except OpsError as exc:
        raised = True
        assert exc.extra["op_index"] == 2
        assert exc.status == 422
    assert raised
    # Revision and content unchanged -- the batch's first two valid ops
    # were never committed either.
    assert store.revision == 1
    snap = store.snapshot_since(0)
    assert len(snap["layers"]) == 1
    assert len(snap["layers"][0]["strokes"]) == 1


# --- add_layer / delete_layer / rename_layer / move_layer / visibility ------


def test_add_layer_then_add_stroke_on_it(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops(
        [
            {"op": "add_layer", "layerId": "L2", "name": "Second"},
            _add_stroke_op(layer_id="L2", stroke_id="S1"),
        ]
    )
    snap = store.snapshot_since(0)
    assert [l["id"] for l in snap["layers"]] == [FIRST_LAYER_ID, "L2"]
    assert snap["layers"][1]["name"] == "Second"
    assert len(snap["layers"][1]["strokes"]) == 1


def test_add_layer_duplicate_id_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops([{"op": "add_layer", "layerId": "L2", "name": "A"}])
    try:
        store.apply_ops([{"op": "add_layer", "layerId": "L2", "name": "B"}])
        raised = False
    except OpsError:
        raised = True
    assert raised


def test_add_layer_over_cap_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    # The store already has its bootstrap layer (L1) once something is
    # applied -- fill up to the cap, then one more must fail.
    store.apply_ops([_add_stroke_op()])
    ops = [
        {"op": "add_layer", "layerId": f"L{i + 2}", "name": f"Layer {i + 2}"}
        for i in range(MAX_LAYERS_PER_MISSION - 1)
    ]
    store.apply_ops(ops)
    try:
        store.apply_ops([{"op": "add_layer", "layerId": "Lover", "name": "over"}])
        raised = False
    except OpsError as exc:
        raised = True
        assert "layers per mission" in exc.extra["reason"]
    assert raised


def test_delete_last_layer_leaves_a_fresh_one(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op()])
    store.apply_ops([{"op": "delete_layer", "layerId": FIRST_LAYER_ID}])
    snap = store.snapshot_since(0)
    assert len(snap["layers"]) == 1
    fresh = snap["layers"][0]
    assert fresh["name"] == FIRST_LAYER_NAME
    assert fresh["strokes"] == []
    # The document is empty at the moment the fresh layer is minted, so
    # "L1" is unused again and is handed out afresh -- mirrors
    # static/drawing.js's own deleteLayer, which calls nextLayerId after
    # the splice for the same reason.
    assert fresh["id"] == FIRST_LAYER_ID


def test_delete_layer_unknown_id_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op()])
    try:
        store.apply_ops([{"op": "delete_layer", "layerId": "nope"}])
        raised = False
    except OpsError:
        raised = True
    assert raised


def test_rename_layer(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op()])
    store.apply_ops(
        [{"op": "rename_layer", "layerId": FIRST_LAYER_ID, "name": "  My   Plan  "}]
    )
    snap = store.snapshot_since(0)
    assert snap["layers"][0]["name"] == "My Plan"


def test_rename_layer_empty_name_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op()])
    try:
        store.apply_ops(
            [{"op": "rename_layer", "layerId": FIRST_LAYER_ID, "name": "   "}]
        )
        raised = False
    except OpsError:
        raised = True
    assert raised


def test_move_layer_reorders(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops(
        [
            _add_stroke_op(),
            {"op": "add_layer", "layerId": "L2", "name": "Second"},
        ]
    )
    assert [l["id"] for l in store.snapshot_since(0)["layers"]] == [
        FIRST_LAYER_ID,
        "L2",
    ]
    store.apply_ops([{"op": "move_layer", "layerId": "L2", "toIndex": 0}])
    assert [l["id"] for l in store.snapshot_since(0)["layers"]] == [
        "L2",
        FIRST_LAYER_ID,
    ]


def test_move_layer_non_finite_to_index_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op()])
    try:
        store.apply_ops(
            [{"op": "move_layer", "layerId": FIRST_LAYER_ID, "toIndex": math.nan}]
        )
        raised = False
    except OpsError:
        raised = True
    assert raised
    try:
        store.apply_ops(
            [{"op": "move_layer", "layerId": FIRST_LAYER_ID, "toIndex": math.inf}]
        )
        raised = False
    except OpsError:
        raised = True
    assert raised


def test_set_layer_visible(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op()])
    store.apply_ops(
        [{"op": "set_layer_visible", "layerId": FIRST_LAYER_ID, "visible": False}]
    )
    assert store.snapshot_since(0)["layers"][0]["visible"] is False


# --- add_stroke / delete_stroke --------------------------------------------


def test_add_stroke_eraser_with_width(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops(
        [
            {
                "op": "add_stroke",
                "layerId": FIRST_LAYER_ID,
                "strokeId": "S1",
                "color": "eraser",
                "points": [[0.0, 0.0]],
                "widthPx": 160.0,
            }
        ]
    )
    stroke = store.snapshot_since(0)["layers"][0]["strokes"][0]
    assert stroke["color"] == "eraser"
    assert stroke["widthPx"] == 160.0


def test_add_stroke_eraser_missing_width_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        store.apply_ops(
            [
                {
                    "op": "add_stroke",
                    "layerId": FIRST_LAYER_ID,
                    "strokeId": "S1",
                    "color": "eraser",
                    "points": [[0.0, 0.0]],
                }
            ]
        )
        raised = False
    except OpsError:
        raised = True
    assert raised


def test_add_stroke_eraser_width_over_backstop_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        store.apply_ops(
            [
                {
                    "op": "add_stroke",
                    "layerId": FIRST_LAYER_ID,
                    "strokeId": "S1",
                    "color": "eraser",
                    "points": [[0.0, 0.0]],
                    "widthPx": STROKE_WIDTH_PX_MAX + 1.0,
                }
            ]
        )
        raised = False
    except OpsError:
        raised = True
    assert raised


def test_add_stroke_unknown_color_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        store.apply_ops([_add_stroke_op(color="purple")])
        raised = False
    except OpsError:
        raised = True
    assert raised


def test_add_stroke_non_finite_point_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        store.apply_ops([_add_stroke_op(points=[[math.nan, 1.0]])])
        raised = False
    except OpsError:
        raised = True
    assert raised
    try:
        store.apply_ops([_add_stroke_op(points=[[math.inf, 1.0]])])
        raised = False
    except OpsError:
        raised = True
    assert raised


def test_add_stroke_duplicate_id_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op(stroke_id="S1")])
    try:
        store.apply_ops([_add_stroke_op(stroke_id="S1")])
        raised = False
    except OpsError:
        raised = True
    assert raised


def test_add_stroke_over_cap_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    # MAX_OPS_PER_BATCH (200) is well under MAX_STROKES_PER_LAYER (2000),
    # so filling the layer up to the cap takes several batches.
    remaining = MAX_STROKES_PER_LAYER
    sent = 0
    while remaining > 0:
        batch_size = min(remaining, MAX_OPS_PER_BATCH)
        ops = [_add_stroke_op(stroke_id=f"S{sent + i}") for i in range(batch_size)]
        store.apply_ops(ops)
        sent += batch_size
        remaining -= batch_size
    try:
        store.apply_ops([_add_stroke_op(stroke_id="Sover")])
        raised = False
    except OpsError as exc:
        raised = True
        assert "strokes per layer" in exc.extra["reason"]
    assert raised


def test_add_stroke_too_many_points_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    too_many = [[float(i), 0.0] for i in range(MAX_POINTS_PER_STROKE + 1)]
    try:
        store.apply_ops([_add_stroke_op(points=too_many)])
        raised = False
    except OpsError:
        raised = True
    assert raised


def test_add_stroke_unknown_layer_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        store.apply_ops([_add_stroke_op(layer_id="nope")])
        raised = False
    except OpsError:
        raised = True
    assert raised


def test_delete_stroke(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op(stroke_id="S1"), _add_stroke_op(stroke_id="S2")])
    store.apply_ops(
        [{"op": "delete_stroke", "layerId": FIRST_LAYER_ID, "strokeId": "S1"}]
    )
    strokes = store.snapshot_since(0)["layers"][0]["strokes"]
    assert [s["id"] for s in strokes] == ["S2"]


def test_delete_stroke_unknown_id_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op(stroke_id="S1")])
    try:
        store.apply_ops(
            [{"op": "delete_stroke", "layerId": FIRST_LAYER_ID, "strokeId": "nope"}]
        )
        raised = False
    except OpsError:
        raised = True
    assert raised


def test_unknown_op_kind_errors(tmp_path: Path) -> None:
    store = _store(tmp_path)
    try:
        store.apply_ops([{"op": "do_something_else"}])
        raised = False
    except OpsError:
        raised = True
    assert raised


# --- snapshot_since (unchanged vs. changed) ---------------------------------


def test_snapshot_since_matching_revision_omits_layers(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op()])
    snap = store.snapshot_since(1)
    assert snap == {"revision": 1}


def test_snapshot_since_different_revision_returns_whole_document(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op()])
    snap = store.snapshot_since(0)
    assert snap["revision"] == 1
    assert "layers" in snap


# --- persistence across restart --------------------------------------------


def test_persistence_across_restart(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op(stroke_id="S1")])
    store.apply_ops(
        [{"op": "rename_layer", "layerId": FIRST_LAYER_ID, "name": "Renamed"}]
    )
    rev = store.revision

    reloaded = _store(tmp_path)
    assert reloaded.revision == rev
    snap = reloaded.snapshot_since(0)
    assert snap["layers"][0]["name"] == "Renamed"
    assert snap["layers"][0]["strokes"][0]["id"] == "S1"


def test_load_ignores_malformed_file(tmp_path: Path) -> None:
    path = tmp_path / f"mission-layers-{_KEY}.json"
    path.write_text("not json", encoding="utf-8")
    store = MissionLayerStore(_KEY, path)
    assert store.revision == 0
    assert store.snapshot_since(5)["layers"] == []


def test_load_drops_malformed_layers_and_strokes(tmp_path: Path) -> None:
    path = tmp_path / f"mission-layers-{_KEY}.json"
    path.write_text(
        json.dumps(
            {
                "revision": 3,
                "layers": [
                    {
                        "id": "L1",
                        "name": "Good",
                        "visible": True,
                        "strokes": [
                            {"id": "S1", "color": "red", "points": [[1.0, 2.0]]},
                            {"id": "S2", "color": "bogus", "points": [[1.0, 2.0]]},
                            {"id": "", "color": "red", "points": [[1.0, 2.0]]},
                        ],
                    },
                    {"id": "", "name": "Bad"},
                    "not a layer",
                ],
            }
        ),
        encoding="utf-8",
    )
    store = MissionLayerStore(_KEY, path)
    assert store.revision == 3
    layers = store.snapshot_since(0)["layers"]
    assert len(layers) == 1
    assert [s["id"] for s in layers[0]["strokes"]] == ["S1"]


# --- RC-B14: copy-on-write + per-layer wire-JSON cache ----------------------


def test_document_json_matches_json_dumps(tmp_path: Path) -> None:
    """`_document_json`'s manual string-join assembly (used by
    `_persist` and `snapshot_since_json`) must produce the exact same
    bytes `json.dumps` would for the same structure -- reusing a
    layer's cached `wire_json()` instead of re-serializing the whole
    document is only safe if the two never diverge."""
    store = _store(tmp_path)
    store.apply_ops(
        [
            _add_stroke_op(stroke_id="S1"),
            {"op": "add_layer", "layerId": "L2", "name": "Second"},
            {
                "op": "add_stroke",
                "layerId": "L2",
                "strokeId": "S2",
                "color": "eraser",
                "points": [[0.0, 0.0], [1.0, 1.0]],
                "widthPx": 42.0,
            },
            {"op": "set_layer_visible", "layerId": "L2", "visible": False},
        ]
    )
    expected = json.dumps(
        {
            "revision": store.revision,
            "layers": [layer.to_wire() for layer in store._layers],
        }
    )
    assert _document_json(store.revision, store._layers) == expected


def test_persisted_file_bytes_equal_document_json(tmp_path: Path) -> None:
    """The on-disk file's bytes (`_persist`) are exactly
    `_document_json`'s output, and exactly what plain `json.dumps`
    would have written before this fix -- the file format is
    unchanged by caching per-layer JSON instead of rebuilding it."""
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op(stroke_id="S1")])
    on_disk_text = (tmp_path / f"mission-layers-{_KEY}.json").read_text(
        encoding="utf-8"
    )
    assert on_disk_text == _document_json(store.revision, store._layers)
    assert on_disk_text == json.dumps(
        {
            "revision": store.revision,
            "layers": [layer.to_wire() for layer in store._layers],
        }
    )


def test_snapshot_since_json_matches_document_json_and_snapshot_since(
    tmp_path: Path,
) -> None:
    """`snapshot_since_json` (what `server.py`'s GET route now sends
    raw) must carry exactly the same information as the older
    dict-returning `snapshot_since`, for both the changed-document and
    unchanged-revision cases."""
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op(stroke_id="S1")])

    assert store.snapshot_since_json(0) == _document_json(store.revision, store._layers)
    assert json.loads(store.snapshot_since_json(0)) == store.snapshot_since(0)

    assert (
        store.snapshot_since_json(store.revision) == f'{{"revision": {store.revision}}}'
    )
    assert store.snapshot_since_json(store.revision) == json.dumps(
        store.snapshot_since(store.revision)
    )


def test_apply_ops_leaves_unrelated_layer_object_and_cache_untouched(
    tmp_path: Path,
) -> None:
    """Copy-on-write (`_copy_layer_if_targeted`) must only replace the
    layer(s) a batch's own ops name. An untouched layer must stay the
    exact same `Layer` object -- not merely equal content -- so its
    cached `wire_json()` is reused rather than recomputed on the next
    write (`[[RC-B14]]`'s O(batch), not O(document), cost claim)."""
    store = _store(tmp_path)
    store.apply_ops(
        [
            _add_stroke_op(stroke_id="S1"),
            {"op": "add_layer", "layerId": "L2", "name": "Second"},
        ]
    )
    untouched = next(layer for layer in store._layers if layer.id == FIRST_LAYER_ID)
    cached_before = untouched.wire_json()  # populate the cache

    # This batch only names L2 -- L1 must never be copied or have its
    # cache invalidated.
    store.apply_ops(
        [
            {
                "op": "add_stroke",
                "layerId": "L2",
                "strokeId": "S2",
                "color": "blue",
                "points": [[5.0, 6.0]],
            }
        ]
    )

    still_there = next(layer for layer in store._layers if layer.id == FIRST_LAYER_ID)
    assert still_there is untouched
    assert still_there.wire_json() is cached_before  # same cached string, not rebuilt
    assert json.loads(cached_before)["strokes"][0]["id"] == "S1"


def test_apply_ops_changed_layer_is_what_get_and_disk_return_unrelated_unchanged(
    tmp_path: Path,
) -> None:
    """A changed layer's new content is what both the GET snapshot and
    the on-disk file show; an unrelated layer in the same document is
    neither recomputed (same cached `wire_json()` object) nor altered
    on disk."""
    store = _store(tmp_path)
    store.apply_ops(
        [
            _add_stroke_op(stroke_id="S1"),
            {"op": "add_layer", "layerId": "L2", "name": "Second"},
            {
                "op": "add_stroke",
                "layerId": "L2",
                "strokeId": "S2",
                "color": "blue",
                "points": [[1.0, 1.0]],
            },
        ]
    )
    unrelated = next(layer for layer in store._layers if layer.id == "L2")
    unrelated_cached = unrelated.wire_json()

    # Only L1 changes in this batch.
    store.apply_ops(
        [
            {
                "op": "add_stroke",
                "layerId": FIRST_LAYER_ID,
                "strokeId": "S3",
                "color": "black",
                "points": [[9.0, 9.0]],
            }
        ]
    )

    still_unrelated = next(layer for layer in store._layers if layer.id == "L2")
    assert still_unrelated is unrelated
    assert still_unrelated.wire_json() is unrelated_cached

    get_layers = json.loads(store.snapshot_since_json(0))["layers"]
    l1 = next(layer for layer in get_layers if layer["id"] == FIRST_LAYER_ID)
    assert [s["id"] for s in l1["strokes"]] == ["S1", "S3"]

    on_disk = json.loads(
        (tmp_path / f"mission-layers-{_KEY}.json").read_text(encoding="utf-8")
    )
    disk_l1 = next(
        layer for layer in on_disk["layers"] if layer["id"] == FIRST_LAYER_ID
    )
    assert [s["id"] for s in disk_l1["strokes"]] == ["S1", "S3"]
    disk_l2 = next(layer for layer in on_disk["layers"] if layer["id"] == "L2")
    assert [s["id"] for s in disk_l2["strokes"]] == ["S2"]


def test_apply_ops_rejected_batch_changes_nothing_including_cache(
    tmp_path: Path,
) -> None:
    """A batch that fails partway through must leave `self._layers`'s
    own live `Layer` object (and its cached `wire_json()`) completely
    untouched -- the copy-on-write mutation happened only in the
    discarded `working` list, mirroring the whole-document deep copy's
    old atomicity guarantee at a per-layer cost instead."""
    store = _store(tmp_path)
    store.apply_ops([_add_stroke_op(stroke_id="S1")])
    layer_before = next(layer for layer in store._layers if layer.id == FIRST_LAYER_ID)
    cached_before = layer_before.wire_json()
    revision_before = store.revision

    bad_batch = [
        _add_stroke_op(stroke_id="S2"),  # names the same layer, valid on its own
        {"op": "rename_layer", "layerId": "does-not-exist", "name": "x"},
    ]
    try:
        store.apply_ops(bad_batch)
        raised = False
    except OpsError:
        raised = True
    assert raised

    layer_after = next(layer for layer in store._layers if layer.id == FIRST_LAYER_ID)
    assert layer_after is layer_before
    assert layer_after.wire_json() is cached_before
    assert store.revision == revision_before
    assert json.loads(cached_before)["strokes"] == [
        {"id": "S1", "color": "red", "points": [[1.0, 2.0], [3.0, 4.0]]}
    ]
