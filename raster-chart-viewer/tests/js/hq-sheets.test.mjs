// HQ chart layers (plan Stage 4, [[RC-4]]): unit tests for hq-sheets.js's pure core -- parsing
// the server's `GET .../sheets` JSON and merging newly-published sheets into a drawing.js-shaped
// store. No DOM, no fetch; the poll loop itself (`createController`) is DOM-gated and untested
// here, same convention as every other module in this suite. Video game add-on context -- this
// tests a browser overlay drawn over DCS World's own RasterCharts, nothing here touches real
// hardware.
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import HqSheets from "../../static/hq-sheets.js";

function freshStore() {
  return { layers: [{ id: "L1", name: "Layer 1", visible: true, strokes: [], hq: null }], activeLayerId: "L1", hqSeen: [] };
}

function circleMark(overrides) {
  var base = { kind: "circle", color: "red", at: [10, 20], radius_px: 5 };
  for (var key in overrides) {
    base[key] = overrides[key];
  }
  return base;
}

function serverSheet(id, marks) {
  return { id: id, name: "Route " + id, marks_px: marks || [circleMark({})] };
}

// -- parseServerSheets --------------------------------------------------------

test("parseServerSheets drops a sheet with a missing or empty id", () => {
  var raw = [{ name: "no id", marks_px: [] }, { id: "", name: "empty id", marks_px: [] }, serverSheet("ok-1")];
  var result = HqSheets.parseServerSheets(raw);
  assert.deepEqual(result.map((s) => s.id), ["ok-1"]);
});

test("parseServerSheets keeps a sheet's good marks and drops only the bad ones", () => {
  var raw = [serverSheet("s1", [circleMark({}), circleMark({ color: "purple" }), circleMark({ radius_px: -1 })])];
  var result = HqSheets.parseServerSheets(raw);
  assert.equal(result.length, 1);
  assert.equal(result[0].marks.length, 1);
});

test("parseServerSheets never throws on non-array input", () => {
  assert.deepEqual(HqSheets.parseServerSheets(null), []);
  assert.deepEqual(HqSheets.parseServerSheets(undefined), []);
  assert.deepEqual(HqSheets.parseServerSheets({}), []);
});

test("parseServerSheets parses each of the three mark kinds", () => {
  var raw = [
    serverSheet("s1", [
      circleMark({}),
      { kind: "polyline", color: "blue", points: [[0, 0], [1, 1]] },
      { kind: "text", color: "black", at: [5, 5], text: "WP 0", size_px: 12 }
    ])
  ];
  var result = HqSheets.parseServerSheets(raw);
  assert.deepEqual(result[0].marks.map((m) => m.kind), ["circle", "polyline", "text"]);
});

test("parseServerSheets keeps a polyline's backdrop fill and drops an unknown fill (MI-B12)", () => {
  var box = [[0, 0], [0, 4], [2, 4], [2, 0], [0, 0]];
  var raw = [
    serverSheet("s1", [
      { kind: "polyline", color: "red", points: box, fill: "backdrop" },
      { kind: "polyline", color: "red", points: box, fill: "pink" },
      { kind: "polyline", color: "red", points: box }
    ])
  ];
  var marks = HqSheets.parseServerSheets(raw)[0].marks;
  assert.equal(marks.length, 2);
  assert.equal(marks[0].fill, "backdrop");
  assert.equal("fill" in marks[1], false);
});

test("parseServerSheets drops a non-finite or NaN mark field rather than passing it through", () => {
  var raw = [serverSheet("s1", [circleMark({ at: [NaN, 1] }), circleMark({ radius_px: Infinity })])];
  assert.deepEqual(HqSheets.parseServerSheets(raw)[0].marks, []);
});

// -- mergeSheets: U2 (new-at-bottom, visible, never the active layer) --------

test("a new sheet is inserted at the bottom of the stack (index 0), visible, and not the active layer", () => {
  var store = freshStore();
  var result = HqSheets.mergeSheets(store, [serverSheet("sheet-1")]);
  assert.equal(result.added.length, 1);
  assert.equal(store.layers[0].hq.sheetId, "sheet-1");
  assert.equal(store.layers[0].visible, true);
  assert.equal(store.layers[1].id, "L1"); // the pre-existing layer is now above it
  assert.equal(store.activeLayerId, "L1"); // U2: never becomes the pen's layer
});

test("the merged layer carries the sheet's marks and an empty strokes list", () => {
  var store = freshStore();
  HqSheets.mergeSheets(store, [serverSheet("sheet-1", [circleMark({})])]);
  assert.equal(store.layers[0].strokes.length, 0);
  assert.equal(store.layers[0].hq.marks.length, 1);
  assert.equal(store.layers[0].hq.marks[0].kind, "circle");
});

test("a sheet id already in hqSeen is never re-added (U4: binning stops delivery, not a tab's own copy)", () => {
  var store = freshStore();
  HqSheets.mergeSheets(store, [serverSheet("sheet-1")]);
  var before = store.layers.length;
  var result = HqSheets.mergeSheets(store, [serverSheet("sheet-1")]);
  assert.deepEqual(result.added, []);
  assert.equal(store.layers.length, before);
});

test("minted layer ids never collide across repeated merges", () => {
  var store = freshStore();
  HqSheets.mergeSheets(store, [serverSheet("sheet-1")]);
  HqSheets.mergeSheets(store, [serverSheet("sheet-2")]);
  var ids = store.layers.map((l) => l.id);
  assert.equal(new Set(ids).size, ids.length);
});

test("several sheets in one batch each get their own layer and are all recorded in hqSeen", () => {
  var store = freshStore();
  var result = HqSheets.mergeSheets(store, [serverSheet("sheet-1"), serverSheet("sheet-2")]);
  assert.equal(result.added.length, 2);
  assert.equal(store.layers.length, 3);
  assert.deepEqual(store.hqSeen.sort(), ["sheet-1", "sheet-2"]);
});

test("mergeSheets tolerates a store with no hqSeen array yet (pre-Stage-4 shape)", () => {
  var store = { layers: [{ id: "L1", name: "Layer 1", visible: true, strokes: [], hq: null }], activeLayerId: "L1" };
  var result = HqSheets.mergeSheets(store, [serverSheet("sheet-1")]);
  assert.equal(result.added.length, 1);
  assert.deepEqual(store.hqSeen, ["sheet-1"]);
});

test("mergeSheets never throws on a malformed store or serverSheets argument", () => {
  assert.deepEqual(HqSheets.mergeSheets(null, []), { added: [] });
  assert.deepEqual(HqSheets.mergeSheets({ layers: "not an array" }, []), { added: [] });
  assert.deepEqual(HqSheets.mergeSheets(freshStore(), "not an array"), { added: [] });
});

test("a sheet with no valid marks still gets a layer (an empty-marks HQ layer is not an error)", () => {
  var store = freshStore();
  var result = HqSheets.mergeSheets(store, [serverSheet("sheet-1", [])]);
  assert.equal(result.added.length, 1);
  assert.deepEqual(store.layers[0].hq.marks, []);
});
