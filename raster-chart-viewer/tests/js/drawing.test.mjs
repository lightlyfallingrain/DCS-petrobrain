// RC-2: unit tests for drawing.js's pure core (no DOM). Video game add-on context -- this tests a
// browser drawing layer over DCS World's own RasterCharts, nothing here touches real hardware.
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
// (the bare directory form fails to discover .mjs files on Node 22 here)
import { test } from "node:test";
import assert from "node:assert/strict";
import Drawing from "../../static/drawing.js";

test("createStore starts with no strokes", () => {
  const store = Drawing.createStore();
  assert.deepEqual(store.strokes, []);
});

test("beginStroke records the first point and the colour", () => {
  const store = Drawing.createStore();
  const stroke = Drawing.beginStroke(store, "red", [1, 2]);
  assert.ok(stroke);
  assert.equal(stroke.color, "red");
  assert.deepEqual(stroke.points, [[1, 2]]);
  assert.equal(store.strokes.length, 1);
  assert.equal(store.strokes[0], stroke);
});

test("beginStroke rejects a colour outside the allow-list", () => {
  const store = Drawing.createStore();
  const stroke = Drawing.beginStroke(store, "green", [1, 2]);
  assert.equal(stroke, null);
  assert.equal(store.strokes.length, 0);
});

test("beginStroke rejects a non-finite point (sane values)", () => {
  const store = Drawing.createStore();
  assert.equal(Drawing.beginStroke(store, "red", [NaN, 2]), null);
  assert.equal(Drawing.beginStroke(store, "red", [1, Infinity]), null);
  assert.equal(Drawing.beginStroke(store, "red", [1, -Infinity]), null);
  assert.equal(store.strokes.length, 0);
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

test("undoStroke removes the most recently added stroke", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "red", [0, 0]);
  const second = Drawing.beginStroke(store, "blue", [1, 1]);
  const removed = Drawing.undoStroke(store);
  assert.equal(removed, second);
  assert.equal(store.strokes.length, 1);
  assert.equal(store.strokes[0].color, "red");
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
  assert.deepEqual(store.strokes, [kept]);
});

test("cancelStroke of a stroke not in the store is a no-op returning false", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "red", [0, 0]);
  assert.equal(Drawing.cancelStroke(store, { color: "red", points: [[0, 0]] }), false);
  assert.equal(Drawing.cancelStroke(store, null), false);
  assert.equal(store.strokes.length, 1);
});

test("clearStrokes empties the store", () => {
  const store = Drawing.createStore();
  Drawing.beginStroke(store, "red", [0, 0]);
  Drawing.beginStroke(store, "blue", [1, 1]);
  Drawing.clearStrokes(store);
  assert.deepEqual(store.strokes, []);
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

test("serializeStrokes then parseStrokes round-trips a stroke list", () => {
  const strokes = [
    { color: "red", points: [[0, 0], [1, 1]] },
    { color: "black", points: [[5, 5]] }
  ];
  const json = Drawing.serializeStrokes(strokes);
  const parsed = Drawing.parseStrokes(json);
  assert.deepEqual(parsed, strokes);
});

test("parseStrokes returns an empty list for malformed JSON instead of throwing", () => {
  assert.deepEqual(Drawing.parseStrokes("{not valid json"), []);
});

test("parseStrokes returns an empty list for absent/null input instead of throwing", () => {
  assert.deepEqual(Drawing.parseStrokes(null), []);
});

test("parseStrokes returns an empty list when the top-level value is not an array", () => {
  assert.deepEqual(Drawing.parseStrokes(JSON.stringify({ not: "an array" })), []);
});

test("parseStrokes drops a stroke with a colour outside the allow-list", () => {
  const json = JSON.stringify([{ color: "green", points: [[0, 0]] }]);
  assert.deepEqual(Drawing.parseStrokes(json), []);
});

test("parseStrokes drops non-finite points but keeps the sane ones in the same stroke", () => {
  const json = JSON.stringify([
    { color: "red", points: [[0, 0], [NaN, 1], [2, 2], ["x", 3]] }
  ]);
  assert.deepEqual(Drawing.parseStrokes(json), [
    { color: "red", points: [[0, 0], [2, 2]] }
  ]);
});

test("parseStrokes drops a stroke left with zero points after filtering", () => {
  const json = JSON.stringify([{ color: "red", points: [[NaN, NaN]] }]);
  assert.deepEqual(Drawing.parseStrokes(json), []);
});

test("isFinitePoint accepts a finite [x, y] pair and rejects everything else", () => {
  assert.equal(Drawing.isFinitePoint([1, 2]), true);
  assert.equal(Drawing.isFinitePoint([NaN, 2]), false);
  assert.equal(Drawing.isFinitePoint([1, Infinity]), false);
  assert.equal(Drawing.isFinitePoint([1]), false);
  assert.equal(Drawing.isFinitePoint(null), false);
  assert.equal(Drawing.isFinitePoint("1,2"), false);
});
