// RC-2/RC-3: unit tests for drawing.js's pure core (no DOM). Video game add-on context -- this
// tests a browser drawing layer over DCS World's own RasterCharts, nothing here touches real
// hardware.
//
// U24 (RC-3, 2026-12-08) rewrote the store's own shape from a flat `{strokes}` list to
// `{layers, activeLayerId}` -- "there still needs to be a drawing layer (support having several
// layers)", the user's own words. beginStroke/undoStroke/cancelStroke/clearStrokes now all act on
// the *active* layer; serializeStrokes/parseStrokes became serializeStore/parseStore, the latter
// also migrating a pre-U24 bare stroke array into one default layer so an existing session is
// never silently dropped. This rewrite was not named in the plan's own "Stages" test-impact list
// (only ruler.test.mjs and chart-tools.test.mjs were) -- flagged in
// plans/rc3-chart-measuring/implementation.md, since it is a direct, unavoidable consequence of
// the store-shape change U24 requires, not a scope decision made here.
//
// RC-3 next stage (snap-spec.md) added the marker-snap-to-ruler-edge pure core (geometry +
// snapped-to-freehand state machine) at the bottom of this file -- see that section's own comment.
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
// (the bare directory form fails to discover .mjs files on Node 22 here)
import { test } from "node:test";
import assert from "node:assert/strict";
import Drawing from "../../static/drawing.js";

test("createStore starts with exactly one layer, empty and active", () => {
  const store = Drawing.createStore();
  assert.equal(store.layers.length, 1);
  assert.deepEqual(store.layers[0].strokes, []);
  assert.equal(store.layers[0].visible, true);
  assert.equal(store.activeLayerId, store.layers[0].id);
});

test("beginStroke records the first point and the colour on the active layer", () => {
  const store = Drawing.createStore();
  const stroke = Drawing.beginStroke(store, "red", [1, 2]);
  assert.ok(stroke);
  assert.equal(stroke.color, "red");
  assert.deepEqual(stroke.points, [[1, 2]]);
  assert.equal(Drawing.activeLayer(store).strokes.length, 1);
  assert.equal(Drawing.activeLayer(store).strokes[0], stroke);
});

test("beginStroke rejects a colour outside the allow-list", () => {
  const store = Drawing.createStore();
  const stroke = Drawing.beginStroke(store, "green", [1, 2]);
  assert.equal(stroke, null);
  assert.equal(Drawing.activeLayer(store).strokes.length, 0);
});

test("beginStroke rejects a non-finite point (sane values)", () => {
  const store = Drawing.createStore();
  assert.equal(Drawing.beginStroke(store, "red", [NaN, 2]), null);
  assert.equal(Drawing.beginStroke(store, "red", [1, Infinity]), null);
  assert.equal(Drawing.beginStroke(store, "red", [1, -Infinity]), null);
  assert.equal(Drawing.activeLayer(store).strokes.length, 0);
});

test("appendPoint adds a point with no prior screen point to compare against", () => {
  const store = Drawing.createStore();
  const stroke = Drawing.beginStroke(store, "blue", [0, 0]);
  const added = Drawing.appendPoint(stroke, [5, 5], null, null, Drawing.POINT_THIN_SCREEN_PX);
  assert.equal(added, true);
  assert.deepEqual(stroke.points, [[0, 0], [5, 5]]);
});

test("appendPoint thins a point too close to the last recorded screen position", () => {
  const store = Drawing.createStore();
  const stroke = Drawing.beginStroke(store, "blue", [0, 0]);
  const added = Drawing.appendPoint(stroke, [0.1, 0.1], [10, 10], [11, 10], 2);
  assert.equal(added, false);
  assert.deepEqual(stroke.points, [[0, 0]]);
});

test("appendPoint keeps a point far enough from the last recorded screen position", () => {
  const store = Drawing.createStore();
  const stroke = Drawing.beginStroke(store, "blue", [0, 0]);
  const added = Drawing.appendPoint(stroke, [1, 1], [10, 10], [20, 10], 2);
  assert.equal(added, true);
  assert.deepEqual(stroke.points, [[0, 0], [1, 1]]);
});

test("appendPoint rejects a non-finite point and leaves the stroke untouched", () => {
  const store = Drawing.createStore();
  const stroke = Drawing.beginStroke(store, "blue", [0, 0]);
  const added = Drawing.appendPoint(stroke, [NaN, 1], null, null, Drawing.POINT_THIN_SCREEN_PX);
  assert.equal(added, false);
  assert.deepEqual(stroke.points, [[0, 0]]);
});

test("appendPoint on a null stroke (no active stroke) is a no-op, not a throw", () => {
  assert.equal(Drawing.appendPoint(null, [1, 1], null, null, 2), false);
});

test("undoStroke removes the most recently added stroke from the active layer", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "red", [0, 0]);
  const second = Drawing.beginStroke(store, "blue", [1, 1]);
  const removed = Drawing.undoStroke(store);
  assert.equal(removed, second);
  assert.equal(Drawing.activeLayer(store).strokes.length, 1);
  assert.equal(Drawing.activeLayer(store).strokes[0].color, "red");
});

test("undoStroke on an empty store returns null rather than throwing", () => {
  const store = Drawing.createStore();
  assert.equal(Drawing.undoStroke(store), null);
});

test("cancelStroke removes that stroke only, leaving earlier strokes (two-finger gesture)", () => {
  const store = Drawing.createStore();
  const kept = Drawing.beginStroke(store, "red", [0, 0]);
  const firstFinger = Drawing.beginStroke(store, "blue", [1, 1]);
  assert.equal(Drawing.cancelStroke(store, firstFinger), true);
  assert.deepEqual(Drawing.activeLayer(store).strokes, [kept]);
});

test("cancelStroke of a stroke not in the store is a no-op returning false", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "red", [0, 0]);
  assert.equal(Drawing.cancelStroke(store, { color: "red", points: [[0, 0]] }), false);
  assert.equal(Drawing.cancelStroke(store, null), false);
  assert.equal(Drawing.activeLayer(store).strokes.length, 1);
});

test("clearStrokes empties only the active layer", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "red", [0, 0]);
  Drawing.beginStroke(store, "blue", [1, 1]);
  Drawing.clearStrokes(store);
  assert.deepEqual(Drawing.activeLayer(store).strokes, []);
});

test("screenLineWidth scales the chart-pixel width by the screen scale", () => {
  const width = Drawing.screenLineWidth(2, 16, 1);
  assert.equal(width, 32);
});

test("screenLineWidth floors to the minimum when the scaled width is below it", () => {
  const width = Drawing.screenLineWidth(0.01, 16, 1);
  assert.equal(width, 1);
});

test("screenLineWidth falls back to the minimum on a non-finite or non-positive scale", () => {
  assert.equal(Drawing.screenLineWidth(NaN, 16, 1), 1);
  assert.equal(Drawing.screenLineWidth(Infinity, 16, 1), 1);
  assert.equal(Drawing.screenLineWidth(-Infinity, 16, 1), 1);
  assert.equal(Drawing.screenLineWidth(0, 16, 1), 1);
  assert.equal(Drawing.screenLineWidth(-2, 16, 1), 1);
});

test("isFinitePoint accepts a finite [x, y] pair and rejects everything else", () => {
  assert.equal(Drawing.isFinitePoint([1, 2]), true);
  assert.equal(Drawing.isFinitePoint([NaN, 2]), false);
  assert.equal(Drawing.isFinitePoint([1, Infinity]), false);
  assert.equal(Drawing.isFinitePoint([1]), false);
  assert.equal(Drawing.isFinitePoint(null), false);
  assert.equal(Drawing.isFinitePoint("1,2"), false);
});

// -- layers (U24) -------------------------------------------------------------------------------

test("addLayer appends a new layer, named by position, and makes it active", () => {
  const store = Drawing.createStore();
  const layer = Drawing.addLayer(store);
  assert.equal(store.layers.length, 2);
  assert.equal(layer.name, "Layer 2");
  assert.equal(store.activeLayerId, layer.id);
  assert.notEqual(layer.id, store.layers[0].id);
});

test("addLayer accepts an explicit name", () => {
  const store = Drawing.createStore();
  const layer = Drawing.addLayer(store, "Targets");
  assert.equal(layer.name, "Targets");
});

test("addLayer never reuses an id, even across several additions", () => {
  const store = Drawing.createStore();
  const a = Drawing.addLayer(store);
  const b = Drawing.addLayer(store);
  const ids = store.layers.map((l) => l.id);
  assert.equal(new Set(ids).size, 3);
  assert.notEqual(a.id, b.id);
});

test("selectLayer switches which layer new strokes, Undo and Clear target", () => {
  const store = Drawing.createStore();
  const firstId = store.activeLayerId;
  const second = Drawing.addLayer(store);
  assert.equal(Drawing.selectLayer(store, firstId), true);
  assert.equal(store.activeLayerId, firstId);
  Drawing.beginStroke(store, "red", [0, 0]);
  assert.equal(Drawing.activeLayer(store).strokes.length, 1);
  assert.equal(second.strokes.length, 0);
});

test("selectLayer returns false and changes nothing for an unknown layer id", () => {
  const store = Drawing.createStore();
  const before = store.activeLayerId;
  assert.equal(Drawing.selectLayer(store, "no-such-layer"), false);
  assert.equal(store.activeLayerId, before);
});

test("setLayerVisible toggles a specific layer's visibility, leaving others untouched", () => {
  const store = Drawing.createStore();
  const firstId = store.layers[0].id;
  assert.equal(Drawing.setLayerVisible(store, firstId, false), true);
  assert.equal(store.layers[0].visible, false);
});

test("setLayerVisible returns false for an unknown layer id", () => {
  const store = Drawing.createStore();
  assert.equal(Drawing.setLayerVisible(store, "no-such-layer", false), false);
});

// Extended for HQ chart layers (plan Stage 4, [[RC-4]]) with `hqSheetId`, a direct consequence of
// that stage's own requirement (listLayers.test below) -- not a scope decision made here, same as
// this file's own module comment on the U24 store-shape rewrite.
test("listLayers reports id/name/visible/active/hqSheetId for every layer, in layer order", () => {
  const store = Drawing.createStore();
  const second = Drawing.addLayer(store, "Targets");
  Drawing.selectLayer(store, store.layers[0].id);
  Drawing.setLayerVisible(store, second.id, false);
  assert.deepEqual(Drawing.listLayers(store), [
    { id: store.layers[0].id, name: "Layer 1", visible: true, active: true, hqSheetId: null },
    { id: second.id, name: "Targets", visible: false, active: false, hqSheetId: null }
  ]);
});

// -- serializeStore / parseStore ----------------------------------------------------------------

test("serializeStore then parseStore round-trips a multi-layer store", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "red", [0, 0]);
  Drawing.appendPoint(Drawing.activeLayer(store).strokes[0], [1, 1], null, null, 0);
  const second = Drawing.addLayer(store, "Targets");
  Drawing.beginStroke(store, "black", [5, 5]);
  Drawing.setLayerVisible(store, second.id, false);

  const parsed = Drawing.parseStore(Drawing.serializeStore(store));
  assert.deepEqual(parsed, store);
});

test("parseStore migrates a pre-U24 bare stroke array into one default layer", () => {
  const legacy = JSON.stringify([
    { color: "red", points: [[0, 0], [1, 1]] },
    { color: "black", points: [[5, 5]] }
  ]);
  const parsed = Drawing.parseStore(legacy);
  assert.equal(parsed.layers.length, 1);
  assert.equal(parsed.layers[0].visible, true);
  assert.equal(parsed.activeLayerId, parsed.layers[0].id);
  assert.deepEqual(parsed.layers[0].strokes, [
    { id: "S1", color: "red", points: [[0, 0], [1, 1]] },
    { id: "S2", color: "black", points: [[5, 5]] }
  ]);
});

test("parseStore drops non-finite points but keeps the sane ones in the same stroke (legacy array)", () => {
  const legacy = JSON.stringify([{ color: "red", points: [[0, 0], [NaN, 1], [2, 2], ["x", 3]] }]);
  const parsed = Drawing.parseStore(legacy);
  assert.deepEqual(parsed.layers[0].strokes, [{ id: "S1", color: "red", points: [[0, 0], [2, 2]] }]);
});

test("parseStore returns a fresh store for malformed JSON instead of throwing", () => {
  assert.deepEqual(Drawing.parseStore("{not valid json"), Drawing.createStore());
});

test("parseStore returns a fresh store for absent/null input instead of throwing", () => {
  assert.deepEqual(Drawing.parseStore(null), Drawing.createStore());
});

test("parseStore returns a fresh store when the top-level value is neither an array nor a {layers} object", () => {
  assert.deepEqual(Drawing.parseStore(JSON.stringify({ not: "a store" })), Drawing.createStore());
});

test("parseStore drops a malformed layer entry (missing/empty id) but keeps the sane ones", () => {
  const data = {
    layers: [
      { id: "L1", name: "Layer 1", visible: true, strokes: [] },
      { name: "no id", visible: true, strokes: [] },
      { id: "", name: "empty id", visible: true, strokes: [] }
    ],
    activeLayerId: "L1"
  };
  const parsed = Drawing.parseStore(JSON.stringify(data));
  assert.equal(parsed.layers.length, 1);
  assert.equal(parsed.layers[0].id, "L1");
});

test("parseStore falls back to the first layer when activeLayerId names a layer that does not exist", () => {
  const data = {
    layers: [{ id: "L1", name: "Layer 1", visible: true, strokes: [] }],
    activeLayerId: "no-such-layer"
  };
  const parsed = Drawing.parseStore(JSON.stringify(data));
  assert.equal(parsed.activeLayerId, "L1");
});

test("parseStore returns a fresh store when every layer entry is malformed", () => {
  const data = { layers: [{ id: "" }, null, "not an object"], activeLayerId: "L1" };
  assert.deepEqual(Drawing.parseStore(JSON.stringify(data)), Drawing.createStore());
});

test("parseStore drops a stroke with a colour outside the allow-list (new-format layer)", () => {
  const data = {
    layers: [{ id: "L1", name: "Layer 1", visible: true, strokes: [{ color: "green", points: [[0, 0]] }] }],
    activeLayerId: "L1"
  };
  assert.deepEqual(Drawing.parseStore(JSON.stringify(data)).layers[0].strokes, []);
});

test("parseStore drops a stroke left with zero points after filtering", () => {
  const data = {
    layers: [{ id: "L1", name: "Layer 1", visible: true, strokes: [{ color: "red", points: [[NaN, NaN]] }] }],
    activeLayerId: "L1"
  };
  assert.deepEqual(Drawing.parseStore(JSON.stringify(data)).layers[0].strokes, []);
});

test("parseStore defaults a missing/non-string name to the layer's own id, and a non-false visible to true", () => {
  const data = {
    layers: [{ id: "L1", strokes: [] }],
    activeLayerId: "L1"
  };
  const parsed = Drawing.parseStore(JSON.stringify(data));
  assert.equal(parsed.layers[0].name, "L1");
  assert.equal(parsed.layers[0].visible, true);
});

// -- HQ chart layers (plan Stage 4, [[RC-4]]): hq.marks / hqSeen round-tripping -------------

test("createStore starts with an empty hqSeen list", () => {
  assert.deepEqual(Drawing.createStore().hqSeen, []);
});

test("makeLayer defaults hq to null; an explicit hq is kept", () => {
  assert.equal(Drawing.makeLayer("L2", "Layer 2").hq, null);
  const hq = { sheetId: "sheet-1", marks: [] };
  assert.equal(Drawing.makeLayer("L2", "Layer 2", hq).hq, hq);
});

test("parseStore round-trips a layer's hq (sheetId and marks) through serializeStore", () => {
  const store = Drawing.createStore();
  store.layers.unshift({
    id: "L0",
    name: "Route",
    visible: true,
    strokes: [],
    hq: { sheetId: "sheet-1", marks: [{ kind: "circle", color: "red", at: [1, 2], radius_px: 5, width_px: null }] }
  });
  store.hqSeen = ["sheet-1"];
  const parsed = Drawing.parseStore(Drawing.serializeStore(store));
  assert.equal(parsed.layers[0].hq.sheetId, "sheet-1");
  assert.equal(parsed.layers[0].hq.marks.length, 1);
  assert.deepEqual(parsed.hqSeen, ["sheet-1"]);
});

test("parseStore drops a malformed hq (no sheetId) to null but keeps the layer's strokes", () => {
  const data = {
    layers: [{ id: "L1", name: "Layer 1", visible: true, strokes: [{ color: "red", points: [[0, 0]] }], hq: { marks: [] } }],
    activeLayerId: "L1"
  };
  const parsed = Drawing.parseStore(JSON.stringify(data));
  assert.equal(parsed.layers[0].hq, null);
  assert.equal(parsed.layers[0].strokes.length, 1);
});

test("parseStore drops only the bad marks within a well-formed hq, keeping the rest", () => {
  const data = {
    layers: [
      {
        id: "L1",
        name: "Route",
        visible: true,
        strokes: [],
        hq: {
          sheetId: "sheet-1",
          marks: [
            { kind: "circle", color: "red", at: [1, 2], radius_px: 5 },
            { kind: "circle", color: "purple", at: [1, 2], radius_px: 5 }, // bad colour
            { kind: "circle", color: "red", at: [NaN, 2], radius_px: 5 } // non-finite point
          ]
        }
      }
    ],
    activeLayerId: "L1"
  };
  const parsed = Drawing.parseStore(JSON.stringify(data));
  assert.equal(parsed.layers[0].hq.sheetId, "sheet-1");
  assert.equal(parsed.layers[0].hq.marks.length, 1);
});

test("parseStore's legacy bare-array migration also produces an hqSeen list", () => {
  const parsed = Drawing.parseStore(JSON.stringify([{ color: "red", points: [[0, 0]] }]));
  assert.deepEqual(parsed.hqSeen, []);
  assert.equal(parsed.layers[0].hq, null);
});

test("listLayers reports hqSheetId: null for an ordinary layer and the sheet id for an HQ layer", () => {
  const store = Drawing.createStore();
  store.layers.unshift(Drawing.makeLayer("L0", "Route", { sheetId: "sheet-1", marks: [] }));
  const summaries = Drawing.listLayers(store);
  assert.equal(summaries[0].hqSheetId, "sheet-1");
  assert.equal(summaries[1].hqSheetId, null);
});

test("undoStroke and clearStrokes never touch a layer's hq marks (E3/U2: the eraser and Undo act on strokes only)", () => {
  const store = Drawing.createStore();
  const hqMarks = [{ kind: "circle", color: "red", at: [1, 2], radius_px: 5, width_px: null }];
  store.layers[0].hq = { sheetId: "sheet-1", marks: hqMarks };
  Drawing.beginStroke(store, "red", [0, 0]);
  Drawing.beginStroke(store, "blue", [1, 1]);
  Drawing.undoStroke(store);
  assert.equal(Drawing.activeLayer(store).strokes.length, 1);
  assert.equal(Drawing.activeLayer(store).hq.marks, hqMarks);
  Drawing.clearStrokes(store);
  assert.equal(Drawing.activeLayer(store).strokes.length, 0);
  assert.equal(Drawing.activeLayer(store).hq.marks, hqMarks);
});

test("an eraser stroke on an HQ layer lands in strokes, never touching hq.marks (drawLayer paints hq.marks first, the eraser composites only over strokes)", () => {
  const store = Drawing.createStore();
  const hqMarks = [{ kind: "circle", color: "red", at: [1, 2], radius_px: 5, width_px: null }];
  store.layers[0].hq = { sheetId: "sheet-1", marks: hqMarks };
  Drawing.beginStroke(store, Drawing.ERASER, [0, 0], 20);
  assert.equal(Drawing.activeLayer(store).strokes.length, 1);
  assert.equal(Drawing.activeLayer(store).strokes[0].color, Drawing.ERASER);
  assert.equal(Drawing.activeLayer(store).hq.marks, hqMarks);
});

// -- RC-3 next stage (snap-spec.md): marker-snap-to-ruler-edge pure core ----
// Duplicated geometry (projectPointOnSegment/distanceBetweenPoints) from chart-tools.js's own --
// see chart-tools.test.mjs for the cross-instance "nearest edge wins" tests (pickNearestEdge),
// which live there since only chart-tools.js has the instance list to aggregate over.

test("projectPointOnSegment is not clamped for a point between the ends", () => {
  const result = Drawing.projectPointOnSegment([50, 10], { x: 0, y: 0 }, { x: 100, y: 0 });
  assert.deepEqual(result, { point: [50, 0], clamped: false });
});

test("projectPointOnSegment clamps a point beyond either end, flagging it", () => {
  const seg = [{ x: 0, y: 0 }, { x: 100, y: 0 }];
  assert.deepEqual(Drawing.projectPointOnSegment([150, 10], seg[0], seg[1]), { point: [100, 0], clamped: true });
  assert.deepEqual(Drawing.projectPointOnSegment([-20, 5], seg[0], seg[1]), { point: [0, 0], clamped: true });
});

test("projectPointOnSegment returns null for non-finite input or a zero-length segment (sane values)", () => {
  assert.equal(Drawing.projectPointOnSegment([NaN, 0], { x: 0, y: 0 }, { x: 100, y: 0 }), null);
  assert.equal(Drawing.projectPointOnSegment([0, 0], null, { x: 100, y: 0 }), null);
  assert.equal(Drawing.projectPointOnSegment([0, 0], { x: 5, y: 5 }, { x: 5, y: 5 }), null);
});

test("distanceBetweenPoints is the ordinary Euclidean distance", () => {
  assert.equal(Drawing.distanceBetweenPoints([0, 0], [3, 4]), 5);
});

test("distanceBetweenPoints returns null for non-finite input (sane values)", () => {
  assert.equal(Drawing.distanceBetweenPoints([NaN, 0], [3, 4]), null);
  assert.equal(Drawing.distanceBetweenPoints(null, [3, 4]), null);
});

test("snapStateFromCandidate builds a snapped state from a well-formed candidate", () => {
  const edge = { zero: { x: 0, y: 0 }, end: { x: 100, y: 0 } };
  const state = Drawing.snapStateFromCandidate({ edge: edge, snapDistancePx: 10, leaveDistancePx: 20 });
  assert.deepEqual(state, { snapped: true, edge: edge, leaveDistancePx: 20 });
});

test("snapStateFromCandidate rejects a missing/malformed candidate to not-snapped (sane values)", () => {
  assert.deepEqual(Drawing.snapStateFromCandidate(null), { snapped: false });
  assert.deepEqual(Drawing.snapStateFromCandidate({ edge: null, leaveDistancePx: 20 }), { snapped: false });
  assert.deepEqual(
    Drawing.snapStateFromCandidate({ edge: { zero: { x: 0, y: 0 }, end: { x: 1, y: 0 } }, leaveDistancePx: NaN }),
    { snapped: false }
  );
});

test("advanceSnap passes a not-snapped state through unchanged, at the raw point (never re-snaps, S4)", () => {
  const result = Drawing.advanceSnap({ snapped: false }, [7, 9]);
  assert.deepEqual(result, { state: { snapped: false }, point: [7, 9] });
});

test("advanceSnap stays snapped and returns the edge projection while within the leave distance and between the ends", () => {
  const edge = { zero: { x: 0, y: 0 }, end: { x: 100, y: 0 } };
  const state = { snapped: true, edge: edge, leaveDistancePx: 24 };
  const result = Drawing.advanceSnap(state, [50, 10]);
  assert.deepEqual(result, { state: state, point: [50, 0] });
});

test("advanceSnap leaves (freehand, at the raw point) once farther than leaveDistancePx from the edge", () => {
  const edge = { zero: { x: 0, y: 0 }, end: { x: 100, y: 0 } };
  const state = { snapped: true, edge: edge, leaveDistancePx: 24 };
  const result = Drawing.advanceSnap(state, [50, 30]);
  assert.deepEqual(result, { state: { snapped: false }, point: [50, 30] });
});

test("advanceSnap leaves (freehand) once its projection passes either end, even if still close", () => {
  const edge = { zero: { x: 0, y: 0 }, end: { x: 100, y: 0 } };
  const state = { snapped: true, edge: edge, leaveDistancePx: 100 };
  const result = Drawing.advanceSnap(state, [150, 1]);
  assert.deepEqual(result, { state: { snapped: false }, point: [150, 1] });
});

test("advanceSnap never re-snaps once freehand, even back at a point that would otherwise qualify (S4)", () => {
  // The caller is responsible for calling advanceSnap again with the resulting {snapped: false}
  // state on the next move -- confirming here that doing so stays freehand rather than
  // re-evaluating the (now-discarded) edge.
  const result = Drawing.advanceSnap({ snapped: false }, [50, 0]);
  assert.deepEqual(result, { state: { snapped: false }, point: [50, 0] });
});

test("advanceSnap returns not-snapped for a non-finite point (sane values)", () => {
  const edge = { zero: { x: 0, y: 0 }, end: { x: 100, y: 0 } };
  const state = { snapped: true, edge: edge, leaveDistancePx: 24 };
  const result = Drawing.advanceSnap(state, [NaN, 10]);
  assert.deepEqual(result, { state: { snapped: false }, point: [NaN, 10] });
});

test("setSnappedEndpoint appends a second point the first time, keeping the start point", () => {
  const stroke = { color: "red", points: [[0, 0]] };
  const changed = Drawing.setSnappedEndpoint(stroke, [50, 0]);
  assert.equal(changed, true);
  assert.deepEqual(stroke.points, [[0, 0], [50, 0]]);
});

test("setSnappedEndpoint replaces the second point on later calls, never growing past two (S3)", () => {
  const stroke = { color: "red", points: [[0, 0], [30, 0]] };
  Drawing.setSnappedEndpoint(stroke, [80, 0]);
  assert.deepEqual(stroke.points, [[0, 0], [80, 0]]);
});

test("setSnappedEndpoint returns false for a malformed stroke/point (sane values)", () => {
  assert.equal(Drawing.setSnappedEndpoint(null, [0, 0]), false);
  assert.equal(Drawing.setSnappedEndpoint({ points: [] }, [NaN, 0]), false);
});

// -- U33: pen colour keys from tools-config.json ----------------------------------------------

test("colorKeysFromConfig: defaults 1/2/3, eraser 0, when keys is left out", () => {
  const r = Drawing.colorKeysFromConfig({});
  assert.equal(r.error, null);
  assert.deepEqual(r.map, { 0: "eraser", 1: "red", 2: "blue", 3: "black" });
});

test("colorKeysFromConfig reads custom keys, letters case-insensitive, a colour may be left out", () => {
  const r = Drawing.colorKeysFromConfig({ keys: { red: "R", black: "k" } });
  assert.equal(r.error, null);
  assert.deepEqual(r.map, { r: "red", k: "black" });
});

test("colorKeysFromConfig falls back to the defaults on a bad entry", () => {
  for (const keys of [{ green: "4" }, { red: "12" }, { red: " " }, { red: 1 }, { red: "a", blue: "A" }, [], "x"]) {
    const r = Drawing.colorKeysFromConfig({ keys });
    assert.ok(r.error, JSON.stringify(keys));
    assert.deepEqual(r.map, { 0: "eraser", 1: "red", 2: "blue", 3: "black" });
  }
});

test("the shipped tools-config.json's keys are valid", async () => {
  const fs = await import("node:fs");
  const { parseCommentedJson } = (await import("../../static/config-comments.js")).default;
  const config = parseCommentedJson(fs.readFileSync(new URL("../../static/tools-config.json", import.meta.url), "utf8"));
  assert.equal(Drawing.colorKeysFromConfig(config).error, null);
});

// -- RC-3 eraser (eraser-spec.md E1-E4) --------------------------------------

const K = Drawing.CHART_PX_PER_KM;

test("eraserWidthFromConfig: default 10 pen widths, a configured width, and fallback on a bad one", () => {
  assert.deepEqual(Drawing.eraserWidthFromConfig({}), { widthPx: 10 * Drawing.MARKER_WIDTH_CHART_PX, error: null });
  assert.deepEqual(Drawing.eraserWidthFromConfig({ eraser: { width_km: 2 } }), { widthPx: 2 * K, error: null });
  assert.deepEqual(Drawing.eraserWidthFromConfig({ eraser: {} }), { widthPx: 10 * Drawing.MARKER_WIDTH_CHART_PX, error: null });
  for (const eraser of [{ width_km: 0.01 }, { width_km: 21 }, { width_km: "1" }, { width_km: NaN }, [], "x", null]) {
    const r = Drawing.eraserWidthFromConfig({ eraser });
    assert.equal(r.widthPx, 10 * Drawing.MARKER_WIDTH_CHART_PX, JSON.stringify(eraser));
    assert.ok(r.error, JSON.stringify(eraser));
  }
});

test("the eraser can have a key and is listed as a keyed mode", () => {
  const r = Drawing.colorKeysFromConfig({ keys: { red: "1", eraser: "e" } });
  assert.equal(r.error, null);
  assert.deepEqual(r.map, { 1: "red", e: "eraser" });
  assert.ok(Drawing.colorKeysFromConfig({ keys: { red: "0", eraser: "0" } }).error);
});

test("an eraser stroke goes into the active layer with its own width; undo removes it", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "red", [0, 0]);
  const e = Drawing.beginStroke(store, Drawing.ERASER, [1, 1], 2 * K);
  assert.deepEqual(e, { id: "S2", color: "eraser", points: [[1, 1]], widthPx: 2 * K });
  assert.equal(Drawing.activeLayer(store).strokes.length, 2);
  Drawing.undoStroke(store);
  assert.deepEqual(Drawing.activeLayer(store).strokes.map((s) => s.color), ["red"]);
});

test("an eraser stroke never lands in another layer", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "red", [0, 0]);
  const second = Drawing.addLayer(store, "Layer 2");
  Drawing.selectLayer(store, second.id);
  Drawing.beginStroke(store, Drawing.ERASER, [0, 0], K);
  assert.deepEqual(store.layers[0].strokes.map((s) => s.color), ["red"]);
  assert.deepEqual(store.layers[1].strokes.map((s) => s.color), ["eraser"]);
});

test("beginStroke refuses an eraser without a sane width; a pen stroke carries no width", () => {
  const store = Drawing.createStore();
  for (const w of [undefined, NaN, 0, 1, 1e6]) {
    assert.equal(Drawing.beginStroke(store, Drawing.ERASER, [0, 0], w), null, String(w));
  }
  assert.equal(Drawing.beginStroke(store, "blue", [0, 0], 5 * K).widthPx, undefined);
});

test("eraser strokes round-trip through storage; an eraser with a bad width is dropped", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "black", [0, 0]);
  Drawing.beginStroke(store, Drawing.ERASER, [2, 2], 1.5 * K);
  const back = Drawing.parseStore(Drawing.serializeStore(store));
  assert.deepEqual(back.layers[0].strokes, [
    { id: "S1", color: "black", points: [[0, 0]] },
    { id: "S2", color: "eraser", points: [[2, 2]], widthPx: 1.5 * K }
  ]);
  const bad = JSON.stringify({ layers: [{ id: "L1", name: "L", strokes: [
    { color: "eraser", points: [[0, 0]] },
    { color: "eraser", points: [[0, 0]], widthPx: 1e9 },
    { color: "eraser", points: [[0, 0]], widthPx: "40" }
  ] }], activeLayerId: "L1" });
  assert.deepEqual(Drawing.parseStore(bad).layers[0].strokes, []);
});

test("the shipped tools-config.json's eraser is valid", async () => {
  const fs = await import("node:fs");
  const { parseCommentedJson } = (await import("../../static/config-comments.js")).default;
  const config = parseCommentedJson(fs.readFileSync(new URL("../../static/tools-config.json", import.meta.url), "utf8"));
  assert.equal(Drawing.eraserWidthFromConfig(config).error, null);
});

test("deleteLayer removes a layer and its lines; the one before becomes active (L3)", () => {
  const store = Drawing.createStore();
  const a = Drawing.addLayer(store, "A");
  Drawing.beginStroke(store, "red", { x: 1, y: 1 });
  const b = Drawing.addLayer(store, "B");
  assert.equal(Drawing.deleteLayer(store, a.id), true);
  assert.deepEqual(Drawing.listLayers(store).map((l) => l.name), ["Layer 1", "B"]);
  assert.equal(store.activeLayerId, b.id); // deleting an inactive layer keeps the active one
  assert.equal(Drawing.deleteLayer(store, b.id), true);
  assert.equal(store.activeLayerId, "L1");
  assert.equal(Drawing.deleteLayer(store, "nope"), false);
});

test("deleteLayer on the only layer leaves a fresh empty Layer 1 (L3)", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "red", { x: 1, y: 1 });
  assert.equal(Drawing.deleteLayer(store, "L1"), true);
  assert.equal(store.layers.length, 1);
  assert.equal(store.layers[0].name, "Layer 1");
  assert.equal(store.layers[0].strokes.length, 0);
  assert.equal(store.activeLayerId, store.layers[0].id);
});

test("activateTopVisible: the last switched-on layer is drawn on; none when all are off (L4)", () => {
  const store = Drawing.createStore();
  const b = Drawing.addLayer(store, "B");
  const c = Drawing.addLayer(store, "C");
  assert.equal(Drawing.activateTopVisible(store), c.id);
  Drawing.setLayerVisible(store, c.id, false);
  assert.equal(Drawing.activateTopVisible(store), b.id);
  Drawing.setLayerVisible(store, b.id, false);
  Drawing.setLayerVisible(store, "L1", false);
  assert.equal(Drawing.activateTopVisible(store), null);
  assert.equal(Drawing.beginStroke(store, "red", { x: 1, y: 1 }), null);
});

test("moveLayer reorders the paint order; the top-most visible layer is then drawn on (L6)", () => {
  const store = Drawing.createStore();
  Drawing.addLayer(store, "B");
  Drawing.addLayer(store, "C");
  assert.equal(Drawing.moveLayer(store, "L1", 2), true);
  assert.deepEqual(store.layers.map((l) => l.name), ["B", "C", "Layer 1"]);
  assert.equal(Drawing.activateTopVisible(store), "L1");
  assert.equal(Drawing.moveLayer(store, "L1", 99), false); // clamped to where it already is
  assert.equal(Drawing.moveLayer(store, "L1", -5), true);
  assert.deepEqual(store.layers.map((l) => l.name), ["Layer 1", "B", "C"]);
  assert.equal(Drawing.moveLayer(store, "nope", 0), false);
  assert.equal(Drawing.moveLayer(store, "L1", NaN), false);
});

test("rollSecondsFromConfig: default 1.2, 0 allowed, bad values fall back (L9)", () => {
  assert.deepEqual(Drawing.rollSecondsFromConfig({}), { seconds: 1.2, error: null });
  assert.deepEqual(Drawing.rollSecondsFromConfig({ layers: { roll_seconds: 0 } }), { seconds: 0, error: null });
  for (const layers of [{ roll_seconds: -1 }, { roll_seconds: 5 }, { roll_seconds: "1" }, null, []]) {
    const r = Drawing.rollSecondsFromConfig({ layers });
    assert.equal(r.seconds, 1.2, JSON.stringify(layers));
    assert.ok(r.error);
  }
});

test("rollCoverage: on goes 0 -> 1, off 1 -> 0, eased, clamped, sane on bad input (L9)", () => {
  assert.equal(Drawing.rollCoverage("on", 0, 0.4), 0);
  assert.equal(Drawing.rollCoverage("on", 0.2, 0.4), 0.5);
  assert.equal(Drawing.rollCoverage("on", 9, 0.4), 1);
  assert.equal(Drawing.rollCoverage("off", 0, 0.4), 1);
  assert.equal(Drawing.rollCoverage("off", 0.4, 0.4), 0);
  assert.ok(Drawing.rollCoverage("on", 0.1, 0.4) < 0.25); // eased in
  assert.equal(Drawing.rollCoverage("on", NaN, 0.4), 1);
  assert.equal(Drawing.rollCoverage("off", 0.1, 0), 0);
});

test("the shipped tools-config.json's layers section is valid (L9)", async () => {
  const fs = await import("node:fs");
  const { parseCommentedJson } = (await import("../../static/config-comments.js")).default;
  const config = parseCommentedJson(fs.readFileSync(new URL("../../static/tools-config.json", import.meta.url), "utf8"));
  assert.deepEqual(Drawing.rollSecondsFromConfig(config), { seconds: 1.2, error: null });
});

test("filmOpacityFromConfig: default 0.06, 0 allowed, bad values fall back (L10)", () => {
  assert.deepEqual(Drawing.filmOpacityFromConfig({}), { opacity: 0.06, error: null });
  assert.deepEqual(Drawing.filmOpacityFromConfig({ layers: { film_opacity: 0 } }), { opacity: 0, error: null });
  for (const film_opacity of [-0.1, 0.9, "0.1", NaN]) {
    const r = Drawing.filmOpacityFromConfig({ layers: { film_opacity } });
    assert.equal(r.opacity, 0.06);
    assert.ok(r.error);
  }
});

test("renameLayer trims, caps the length, refuses empty names and unknown ids (L11)", () => {
  const store = Drawing.createStore();
  assert.equal(Drawing.renameLayer(store, "L1", "  Threat   rings "), true);
  assert.equal(store.layers[0].name, "Threat rings");
  assert.equal(Drawing.renameLayer(store, "L1", "Threat rings"), false);
  assert.equal(Drawing.renameLayer(store, "L1", "   "), false);
  assert.equal(store.layers[0].name, "Threat rings");
  assert.equal(Drawing.renameLayer(store, "L1", "x".repeat(99)), true);
  assert.equal(store.layers[0].name.length, Drawing.LAYER_NAME_MAX);
  assert.equal(Drawing.renameLayer(store, "nope", "A"), false);
  assert.equal(Drawing.renameLayer(store, "L1", null), false);
});

// Until 2026-12-14 the page's own mark painting threw on its first mark (a `scale` not in scope),
// so no HQ sheet ever drew, and no test ran it.
test("paintHqMarks draws every mark kind at the given scale (RC-4)", () => {
  const calls = [];
  const ctx = {
    beginPath: () => calls.push(["beginPath"]),
    arc: (x, y, r) => calls.push(["arc", x, y, r]),
    moveTo: (x, y) => calls.push(["moveTo", x, y]),
    lineTo: (x, y) => calls.push(["lineTo", x, y]),
    stroke: () => calls.push(["stroke", ctx.strokeStyle, ctx.lineWidth]),
    fillText: (text, x, y) => calls.push(["fillText", text, x, y, ctx.font, ctx.fillStyle])
  };
  Drawing.paintHqMarks(
    ctx,
    [
      { kind: "circle", color: "red", at: [10, 20], radius_px: 8, width_px: 4 },
      { kind: "polyline", color: "blue", points: [[0, 0], [5, 5]], width_px: null },
      { kind: "text", color: "black", at: [1, 2], text: "WP1", size_px: 10 }
    ],
    2,
    (p) => [p[0] * 2 + 100, p[1] * 2],
    (px) => px + "px x"
  );
  assert.deepEqual(calls, [
    ["beginPath"],
    ["arc", 120, 40, 16],
    ["stroke", "red", 8],
    ["beginPath"],
    ["moveTo", 100, 0],
    ["lineTo", 110, 10],
    ["stroke", "blue", 32],
    ["fillText", "WP1", 102, 4, "20px x", "black"]
  ]);
});

test("paintHqMarks fills a backdrop polyline under its outline, then restores the pen colour (MI-B12)", () => {
  const calls = [];
  const ctx = {
    beginPath: () => calls.push(["beginPath"]),
    moveTo: () => {},
    lineTo: () => {},
    closePath: () => calls.push(["closePath"]),
    fill: () => calls.push(["fill", ctx.fillStyle]),
    stroke: () => calls.push(["stroke", ctx.strokeStyle]),
    fillText: (text) => calls.push(["fillText", text, ctx.fillStyle])
  };
  Drawing.paintHqMarks(
    ctx,
    [
      { kind: "polyline", color: "red", points: [[0, 0], [0, 4], [2, 4], [0, 0]], width_px: 2, fill: "backdrop" },
      { kind: "text", color: "red", at: [1, 1], text: "63", size_px: 10 }
    ],
    1,
    (p) => p,
    (px) => px + "px x"
  );
  assert.deepEqual(calls, [
    ["beginPath"],
    ["closePath"],
    ["fill", "rgba(255, 255, 255, 0.55)"],
    ["stroke", "red"],
    ["fillText", "63", "red"]
  ]);
});

test("parseStore keeps an HQ polyline's fill through serializeStore and drops an unknown one (MI-B12)", () => {
  const box = [[0, 0], [0, 4], [2, 4], [0, 0]];
  const hq = Drawing.parseHqField({
    sheetId: "s1",
    marks: [
      { kind: "polyline", color: "blue", points: box, fill: "backdrop" },
      { kind: "polyline", color: "blue", points: box, fill: "glitter" }
    ]
  });
  assert.equal(hq.marks.length, 1);
  assert.equal(hq.marks[0].fill, "backdrop");
});

// -- Kneeboard sync (plan Stage 1/3, [[RC-5]]): stroke ids, deleteStroke, ops ---------------------

test("beginStroke mints a stable, per-layer-scoped S<n> id, never colliding with a stroke still on the layer", () => {
  const store = Drawing.createStore();
  const a = Drawing.beginStroke(store, "red", [0, 0]);
  const b = Drawing.beginStroke(store, "blue", [1, 1]);
  assert.equal(a.id, "S1");
  assert.equal(b.id, "S2");
  // Same convention nextLayerId's own comment states (deleteLayer: "ids are internal, nothing
  // outside the store refers to a deleted one") -- a next id is the next unused one among what
  // currently exists, not a forever-incrementing counter, so removing "S2" frees it again.
  Drawing.undoStroke(store);
  const c = Drawing.beginStroke(store, "black", [2, 2]);
  assert.equal(c.id, "S2");
});

test("beginStroke's stroke ids are scoped per layer, not per store", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "red", [0, 0]); // layer 1's "S1"
  const second = Drawing.addLayer(store, "Layer 2");
  Drawing.selectLayer(store, second.id);
  const onSecond = Drawing.beginStroke(store, "blue", [1, 1]);
  assert.equal(onSecond.id, "S1"); // its own layer's first stroke, independent numbering
});

test("parseStrokeList backfills a missing, empty, or duplicate id rather than dropping the stroke", () => {
  const data = {
    layers: [
      {
        id: "L1",
        name: "L1",
        strokes: [
          { color: "red", points: [[0, 0]] }, // no id at all
          { id: "", color: "blue", points: [[1, 1]] }, // empty id
          { id: "S1", color: "black", points: [[2, 2]] }, // collides with the backfilled first id
          { id: 7, color: "red", points: [[3, 3]] } // non-string id
        ]
      }
    ],
    activeLayerId: "L1"
  };
  const parsed = Drawing.parseStore(JSON.stringify(data));
  const ids = parsed.layers[0].strokes.map((s) => s.id);
  assert.equal(ids.length, 4);
  assert.equal(new Set(ids).size, 4, "every id must be unique: " + ids.join(","));
  ids.forEach((id) => assert.match(id, /^S\d+$/));
});

test("deleteStroke removes one stroke by id from the named layer, leaving the rest", () => {
  const store = Drawing.createStore();
  const first = Drawing.beginStroke(store, "red", [0, 0]);
  const second = Drawing.beginStroke(store, "blue", [1, 1]);
  const layerId = Drawing.activeLayer(store).id;
  assert.equal(Drawing.deleteStroke(store, layerId, first.id), true);
  assert.deepEqual(Drawing.activeLayer(store).strokes, [second]);
});

test("deleteStroke returns false for an unknown stroke or layer id, without throwing", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "red", [0, 0]);
  const layerId = Drawing.activeLayer(store).id;
  assert.equal(Drawing.deleteStroke(store, layerId, "no-such-stroke"), false);
  assert.equal(Drawing.deleteStroke(store, "no-such-layer", "S1"), false);
});

test("applyOpLocally: add_layer creates a layer with the given (client-minted) id and name", () => {
  const store = Drawing.createStore();
  const ok = Drawing.applyOpLocally(store, { op: "add_layer", layerId: "L7", name: "Targets" });
  assert.equal(ok, true);
  assert.deepEqual(store.layers[1], { id: "L7", name: "Targets", visible: true, strokes: [], hq: null });
});

test("applyOpLocally: add_layer fails on a duplicate id or a malformed layerId, without mutating the store", () => {
  const store = Drawing.createStore();
  const before = JSON.parse(JSON.stringify(store));
  assert.equal(Drawing.applyOpLocally(store, { op: "add_layer", layerId: "L1", name: "x" }), false);
  assert.equal(Drawing.applyOpLocally(store, { op: "add_layer", layerId: "", name: "x" }), false);
  assert.deepEqual(store, before);
});

test("applyOpLocally: delete_layer, rename_layer, move_layer, set_layer_visible delegate to the pure core", () => {
  const store = Drawing.createStore();
  Drawing.addLayer(store, "Second");
  assert.equal(Drawing.applyOpLocally(store, { op: "rename_layer", layerId: "L1", name: "Base" }), true);
  assert.equal(store.layers[0].name, "Base");
  assert.equal(Drawing.applyOpLocally(store, { op: "move_layer", layerId: "L1", toIndex: 1 }), true);
  assert.equal(store.layers[1].id, "L1");
  assert.equal(Drawing.applyOpLocally(store, { op: "set_layer_visible", layerId: "L1", visible: false }), true);
  assert.equal(store.layers.find((l) => l.id === "L1").visible, false);
  assert.equal(Drawing.applyOpLocally(store, { op: "delete_layer", layerId: "L2" }), true);
  assert.equal(store.layers.length, 1);
});

test("applyOpLocally: set_layer_visible rejects a non-boolean visible (sane values)", () => {
  const store = Drawing.createStore();
  assert.equal(Drawing.applyOpLocally(store, { op: "set_layer_visible", layerId: "L1", visible: "yes" }), false);
});

test("applyOpLocally: add_stroke inserts a stroke with the op's own id/color/points/widthPx", () => {
  const store = Drawing.createStore();
  const ok = Drawing.applyOpLocally(store, {
    op: "add_stroke",
    layerId: "L1",
    strokeId: "S9",
    color: "red",
    points: [[0, 0], [1, 1]]
  });
  assert.equal(ok, true);
  assert.deepEqual(store.layers[0].strokes, [{ id: "S9", color: "red", points: [[0, 0], [1, 1]] }]);
});

test("applyOpLocally: add_stroke is idempotent against its own replay -- a duplicate strokeId is a no-op failure", () => {
  const store = Drawing.createStore();
  const op = { op: "add_stroke", layerId: "L1", strokeId: "S9", color: "red", points: [[0, 0]] };
  assert.equal(Drawing.applyOpLocally(store, op), true);
  assert.equal(Drawing.applyOpLocally(store, op), false); // already applied -- not a second stroke
  assert.equal(store.layers[0].strokes.length, 1);
});

test("applyOpLocally: add_stroke rejects an unknown color, a non-finite point, or a missing eraser width", () => {
  const store = Drawing.createStore();
  assert.equal(
    Drawing.applyOpLocally(store, { op: "add_stroke", layerId: "L1", strokeId: "S1", color: "green", points: [[0, 0]] }),
    false
  );
  assert.equal(
    Drawing.applyOpLocally(store, { op: "add_stroke", layerId: "L1", strokeId: "S1", color: "red", points: [[NaN, 0]] }),
    false
  );
  assert.equal(
    Drawing.applyOpLocally(store, { op: "add_stroke", layerId: "L1", strokeId: "S1", color: Drawing.ERASER, points: [[0, 0]] }),
    false
  );
  assert.equal(store.layers[0].strokes.length, 0);
});

test("applyOpLocally: delete_stroke removes by id; an unknown op kind, a malformed op, or a missing store is a no-op false", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "red", [0, 0]);
  const strokeId = Drawing.activeLayer(store).strokes[0].id;
  assert.equal(Drawing.applyOpLocally(store, { op: "delete_stroke", layerId: "L1", strokeId: strokeId }), true);
  assert.equal(store.layers[0].strokes.length, 0);
  assert.equal(Drawing.applyOpLocally(store, { op: "frobnicate_layer", layerId: "L1" }), false);
  assert.equal(Drawing.applyOpLocally(store, null), false);
  assert.equal(Drawing.applyOpLocally(store, {}), false);
  assert.equal(Drawing.applyOpLocally(null, { op: "add_layer", layerId: "L2" }), false);
});

test("applyMissionSnapshot replaces the store's player-drawn layers with the server document", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "red", [0, 0]); // local-only content the snapshot must replace
  const doc = {
    revision: 3,
    layers: [{ id: "L1", name: "Base", visible: true, strokes: [{ id: "S1", color: "blue", points: [[9, 9]] }] }]
  };
  const ok = Drawing.applyMissionSnapshot(store, doc);
  assert.equal(ok, true);
  assert.equal(store.layers.length, 1);
  assert.deepEqual(store.layers[0].strokes, [{ id: "S1", color: "blue", points: [[9, 9]] }]);
});

test("applyMissionSnapshot keeps every locally-merged HQ layer untouched, at the bottom of paint order", () => {
  const store = Drawing.createStore();
  const hqLayer = { id: "L9", name: "HQ Sheet", visible: true, strokes: [], hq: { sheetId: "sheet-1", marks: [] } };
  store.layers.unshift(hqLayer);
  const doc = { revision: 1, layers: [{ id: "L1", name: "Layer 1", visible: true, strokes: [] }] };
  Drawing.applyMissionSnapshot(store, doc);
  assert.equal(store.layers.length, 2);
  assert.equal(store.layers[0].hq.sheetId, "sheet-1"); // HQ layer kept first (bottom), untouched
  assert.equal(store.layers[1].id, "L1");
});

test("applyMissionSnapshot falls back activeLayerId to the top layer if its own layer no longer exists", () => {
  const store = Drawing.createStore();
  store.activeLayerId = "L1";
  const doc = { revision: 1, layers: [{ id: "L5", name: "Renamed", visible: true, strokes: [] }] };
  Drawing.applyMissionSnapshot(store, doc);
  assert.equal(store.activeLayerId, "L5");
});

test("applyMissionSnapshot is a no-op on malformed input (no layers array), never throwing", () => {
  const store = Drawing.createStore();
  const before = JSON.parse(JSON.stringify(store));
  assert.equal(Drawing.applyMissionSnapshot(store, { revision: 1 }), false);
  assert.equal(Drawing.applyMissionSnapshot(store, null), false);
  assert.deepEqual(store, before);
});

// -- RC-5 review round 1: the two main-loop amendment rules, extracted for testability ------------
// (`onMissionSnapshot`/`applyMissionSnapshotNow` themselves stay inside createController, which
// is DOM-gated and untested here, same convention as hq-sheets.test.mjs/calibration.test.mjs's
// own header comments -- but the branch/replay logic they delegate to is pure core, below.)

test("decideMissionSnapshotAction: a malformed doc, or one with a non-finite revision, is ignored", () => {
  assert.equal(Drawing.decideMissionSnapshotAction(null, 0, false), "ignore");
  assert.equal(Drawing.decideMissionSnapshotAction(undefined, 0, false), "ignore");
  assert.equal(Drawing.decideMissionSnapshotAction({ revision: NaN, layers: [] }, 0, false), "ignore");
  assert.equal(Drawing.decideMissionSnapshotAction({ layers: [] }, 0, false), "ignore"); // no revision field
});

test("decideMissionSnapshotAction: a revision older than this device's own is ignored (sane values: never regress)", () => {
  assert.equal(Drawing.decideMissionSnapshotAction({ revision: 3, layers: [] }, 5, false), "ignore");
});

test("decideMissionSnapshotAction: a valid doc with no layers is revision-only -- unchanged since last poll", () => {
  assert.equal(Drawing.decideMissionSnapshotAction({ revision: 5 }, 5, false), "revisionOnly");
});

test("decideMissionSnapshotAction: amendment -- a valid doc is deferred while a stroke/eraser gesture is in progress", () => {
  assert.equal(Drawing.decideMissionSnapshotAction({ revision: 5, layers: [] }, 0, true), "defer");
});

test("decideMissionSnapshotAction: a valid doc with no gesture in progress is applied immediately", () => {
  assert.equal(Drawing.decideMissionSnapshotAction({ revision: 5, layers: [] }, 0, false), "apply");
});

test("applyMissionSnapshotAndReplay replays every pending ops batch, in order, on top of the snapshot", () => {
  const store = Drawing.createStore();
  const doc = { revision: 2, layers: [{ id: "L1", name: "Layer 1", visible: true, strokes: [] }] };
  const pending = [
    { ops: [{ op: "add_stroke", layerId: "L1", strokeId: "S1", color: "red", points: [[0, 0]] }] },
    { ops: [{ op: "add_stroke", layerId: "L1", strokeId: "S2", color: "blue", points: [[1, 1]] }] }
  ];
  Drawing.applyMissionSnapshotAndReplay(store, doc, pending);
  assert.deepEqual(
    Drawing.activeLayer(store).strokes.map((s) => s.id),
    ["S1", "S2"]
  );
});

test("applyMissionSnapshotAndReplay: amendment -- a snapshot that predates this device's own pending op never undoes it", () => {
  // The server hasn't persisted this device's own add_stroke yet (the snapshot's own `doc` has
  // no S1 at all), but the pending batch is replayed on top anyway, so S1 stays visible -- "a
  // poll must not undo this device's own just-sent edit".
  const store = Drawing.createStore();
  const doc = { revision: 1, layers: [{ id: "L1", name: "Layer 1", visible: true, strokes: [] }] };
  const pending = [{ ops: [{ op: "add_stroke", layerId: "L1", strokeId: "S1", color: "red", points: [[0, 0]] }] }];
  Drawing.applyMissionSnapshotAndReplay(store, doc, pending);
  assert.deepEqual(
    Drawing.activeLayer(store).strokes.map((s) => s.id),
    ["S1"]
  );
});

test("applyMissionSnapshotAndReplay tolerates an empty or absent pending list, without throwing", () => {
  const store = Drawing.createStore();
  const doc = { revision: 1, layers: [{ id: "L1", name: "Layer 1", visible: true, strokes: [] }] };
  Drawing.applyMissionSnapshotAndReplay(store, doc, []);
  assert.equal(Drawing.activeLayer(store).strokes.length, 0);
  Drawing.applyMissionSnapshotAndReplay(store, doc, null);
  assert.equal(Drawing.activeLayer(store).strokes.length, 0);
});

// -- RC-5 review round 1, required fix 1: sendMissionOps's ordering guarantee ----------------------
// sendMissionOps itself stays inside createController (DOM-gated, untested here); the sequential
// queue it relies on (makeSequentialQueue, pure core) is the actual ordering mechanism, and is
// tested directly.

test("makeSequentialQueue: a later task is never started until every earlier task's own promise has settled", async () => {
  const enqueue = Drawing.makeSequentialQueue();
  const order = [];
  let firstSettled = false;
  const first = enqueue(
    () =>
      new Promise((resolve) => {
        order.push("first-start");
        setTimeout(() => {
          firstSettled = true;
          order.push("first-settle");
          resolve();
        }, 10);
      })
  );
  const second = enqueue(() => {
    order.push("second-start");
    assert.equal(firstSettled, true, "second task must not start before the first settles");
    return Promise.resolve();
  });
  await Promise.all([first, second]);
  assert.deepEqual(order, ["first-start", "first-settle", "second-start"]);
});

test("makeSequentialQueue: an earlier task rejecting neither stalls nor skips a later one", async () => {
  const enqueue = Drawing.makeSequentialQueue();
  const order = [];
  const first = enqueue(() => {
    order.push("first");
    return Promise.reject(new Error("boom"));
  });
  first.catch(() => {}); // the caller owns its own task's failure, per the queue's contract
  const second = enqueue(() => {
    order.push("second");
    return Promise.resolve("ok");
  });
  assert.equal(await second, "ok");
  assert.deepEqual(order, ["first", "second"]);
});

// -- RC-5 review round 2, required fix 1: sendMissionOps's fetch must have a bounded lifetime ----
// sendMissionOps itself stays inside createController (DOM-gated, untested here); the helper it
// now wraps every fetch with (fetchWithTimeout, pure core) is the actual bound, tested directly --
// including combined with makeSequentialQueue, which is the exact regression the fix closes: a
// hung fetch must not block every later queued op indefinitely.

test("fetchWithTimeout: a fetch that never settles is rejected once the timeout elapses", async () => {
  const neverSettles = () => new Promise(() => {});
  await assert.rejects(
    Drawing.fetchWithTimeout(neverSettles, "http://example.invalid/ops", {}, 20),
    /no response within/
  );
});

test("fetchWithTimeout: a fetch that settles before the timeout wins, and its result passes through", async () => {
  const resolvesFast = () => Promise.resolve({ ok: true });
  const resp = await Drawing.fetchWithTimeout(resolvesFast, "http://example.invalid/ops", {}, 1000);
  assert.deepEqual(resp, { ok: true });
});

test("fetchWithTimeout: a fetch that rejects before the timeout passes its own error through", async () => {
  const rejectsFast = () => Promise.reject(new Error("network down"));
  await assert.rejects(
    Drawing.fetchWithTimeout(rejectsFast, "http://example.invalid/ops", {}, 1000),
    /network down/
  );
});

test("fetchWithTimeout inside makeSequentialQueue: a hung request does not block a later queued op", async () => {
  const enqueue = Drawing.makeSequentialQueue();
  const order = [];
  const hungFetch = () => new Promise(() => {}); // never settles, as a stalled device would see
  const first = enqueue(() =>
    Drawing.fetchWithTimeout(hungFetch, "http://example.invalid/ops", {}, 20).catch((err) => {
      order.push("first-timed-out");
      throw err; // sendMissionOps's own .catch handles this the same as any other failed POST
    })
  );
  first.catch(() => {}); // the caller owns its own task's failure, per the queue's contract
  const second = enqueue(() => {
    order.push("second-start");
    return Promise.resolve("ok");
  });
  assert.equal(await second, "ok");
  assert.deepEqual(order, ["first-timed-out", "second-start"]);
});
