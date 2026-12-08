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

test("listLayers reports id/name/visible/active for every layer, in layer order", () => {
  const store = Drawing.createStore();
  const second = Drawing.addLayer(store, "Targets");
  Drawing.selectLayer(store, store.layers[0].id);
  Drawing.setLayerVisible(store, second.id, false);
  assert.deepEqual(Drawing.listLayers(store), [
    { id: store.layers[0].id, name: "Layer 1", visible: true, active: true },
    { id: second.id, name: "Targets", visible: false, active: false }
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
    { color: "red", points: [[0, 0], [1, 1]] },
    { color: "black", points: [[5, 5]] }
  ]);
});

test("parseStore drops non-finite points but keeps the sane ones in the same stroke (legacy array)", () => {
  const legacy = JSON.stringify([{ color: "red", points: [[0, 0], [NaN, 1], [2, 2], ["x", 3]] }]);
  const parsed = Drawing.parseStore(legacy);
  assert.deepEqual(parsed.layers[0].strokes, [{ color: "red", points: [[0, 0], [2, 2]] }]);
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
