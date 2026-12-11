// Paper-sheet calibration overlay (plan `plans/hq-chart-layers/plan.md`, "Stage 2, revised
// (U10/U11)", Stage 2.2): unit tests for calibration.js's pure core -- parsing the server's
// `GET /api/v1/calibration/<terrain>/<tier>` body, the edge and sheet styling, and projecting a
// trace through an injected viewport transform. No DOM; `createController` is DOM-gated and
// untested here, the same convention as the rest of this suite. Video game add-on context -- an
// overlay on DCS World's own RasterCharts, nothing here touches real hardware.
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import Calibration from "../../static/calibration.js";

function segment(overrides) {
  var base = {
    id: "m37:35",
    auto: "seam",
    override: null,
    state: "seam",
    measured: true,
    trace: [[100, 100], [101, 900]]
  };
  return Object.assign(base, overrides || {});
}

function sheet(overrides) {
  var base = {
    id: "P01",
    cells: [[35, 36]],
    outline: [[[0, 0], [10, 0], [10, 10], [0, 10]]],
    label_px: [5, 5],
    rectangular: true,
    unsure: false,
    verdict: null,
    residual_m: null
  };
  return Object.assign(base, overrides || {});
}

function body(results, extra) {
  return Object.assign(
    { revision: 3, clicks_revision: 1, results_revision: 2, chart_changed: false, clicks: [], results: results },
    extra || {}
  );
}

test("parseResults keeps valid segments and sheets", function () {
  var parsed = Calibration.parseResults(
    body({ based_on_clicks_revision: 1, segments: [segment()], sheets: [sheet()] })
  );
  assert.equal(parsed.revision, 3);
  assert.equal(parsed.changed, true);
  assert.equal(parsed.segments.length, 1);
  assert.deepEqual(parsed.segments[0].trace, [[100, 100], [101, 900]]);
  assert.equal(parsed.sheets[0].id, "P01");
  assert.deepEqual(parsed.sheets[0].label, [5, 5]);
});

test("parseResults drops a segment with a non-finite or short trace, keeps the rest", function () {
  var parsed = Calibration.parseResults(
    body({
      based_on_clicks_revision: 1,
      segments: [
        segment({ id: "a", trace: [[NaN, 1], [2, 3]] }),
        segment({ id: "b", trace: [[Infinity, 1], [2, 3]] }),
        segment({ id: "c", trace: [[1, 1]] }),
        segment({ id: "d", state: "maybe" }),
        segment({ id: "e" })
      ],
      sheets: [sheet({ label_px: [NaN, 1] }), sheet({ outline: [[[0, 0], [1, 1]]] }), sheet({ id: "P02" })]
    })
  );
  assert.deepEqual(
    parsed.segments.map(function (s) {
      return s.id;
    }),
    ["e"]
  );
  assert.deepEqual(
    parsed.sheets.map(function (s) {
      return s.id;
    }),
    ["P02"]
  );
});

test("parseResults refuses a body without a revision", function () {
  assert.equal(Calibration.parseResults(null), null);
  assert.equal(Calibration.parseResults({}), null);
  assert.equal(Calibration.parseResults({ revision: NaN }), null);
});

test("parseResults of an unchanged poll replaces nothing", function () {
  var parsed = Calibration.parseResults({ revision: 3, clicks_revision: 1, results_revision: 2 });
  assert.equal(parsed.changed, false);
  assert.deepEqual(parsed.segments, []);
});

test("parseResults reports a changed chart", function () {
  var parsed = Calibration.parseResults(body(null, { chart_changed: true }));
  assert.equal(parsed.chartChanged, true);
  assert.equal(parsed.sheets.length, 0);
});

test("isUpdating while the results lag the clicks", function () {
  var lagging = Calibration.parseResults(body({ based_on_clicks_revision: 0, segments: [], sheets: [] }));
  assert.equal(Calibration.isUpdating(lagging), true);
  var current = Calibration.parseResults(body({ based_on_clicks_revision: 1, segments: [], sheets: [] }));
  assert.equal(Calibration.isUpdating(current), false);
});

test("segmentStyle: seams thick and solid, unsure dashed, other lines only with 'lines'", function () {
  var seam = Calibration.segmentStyle({ state: "seam", measured: true }, false);
  assert.equal(seam.visible, true);
  assert.deepEqual(seam.dash, []);
  var unsure = Calibration.segmentStyle({ state: "unsure", measured: true }, false);
  assert.equal(unsure.visible, true);
  assert.ok(unsure.dash.length > 0);
  assert.equal(unsure.color, seam.color);
  var line = Calibration.segmentStyle({ state: "not_seam", measured: true }, false);
  assert.equal(line.visible, false);
  var lineOn = Calibration.segmentStyle({ state: "not_seam", measured: true }, true);
  assert.equal(lineOn.visible, true);
  assert.ok(lineOn.widthPx < seam.widthPx);
  assert.notEqual(lineOn.color, seam.color);
  var predicted = Calibration.segmentStyle({ state: "no_data", measured: false }, true);
  assert.ok(predicted.dash.length > 0);
});

test("sheetStyle: no fill without a verdict, label carries residual and doubt", function () {
  var plain = Calibration.sheetStyle({ id: "P01", verdict: null, residualM: null, unsure: false });
  assert.equal(plain.fill, null);
  assert.equal(plain.label, "P01");
  var judged = Calibration.sheetStyle({ id: "P07", verdict: "good", residualM: 31.4, unsure: true });
  assert.ok(judged.fill);
  assert.equal(judged.label, "P07 · 31 m ?");
});

test("projectPath maps every point through the viewport transform", function () {
  var scaled = Calibration.projectPath([[100, 200], [300, 400]], function (p) {
    return [p[0] * 0.5 + 10, p[1] * 0.25 - 5];
  });
  assert.deepEqual(scaled, [[60, 45], [160, 95]]);
});

test("parseResults keeps a crossing with a whole-degree lat/lon and a finite px", function () {
  var parsed = Calibration.parseResults(
    body({ based_on_clicks_revision: 1, segments: [], sheets: [], crossings: [{ lat: 36, lon: 37, px: [100, 100] }] })
  );
  assert.deepEqual(parsed.crossings, [{ lat: 36, lon: 37, px: [100, 100] }]);
});

test("parseResults drops a crossing with a fractional lat/lon or a non-finite px", function () {
  var parsed = Calibration.parseResults(
    body({
      based_on_clicks_revision: 1,
      segments: [],
      sheets: [],
      crossings: [
        { lat: 36.5, lon: 37, px: [100, 100] },
        { lat: 36, lon: 37, px: [NaN, 100] },
        { lat: 36, lon: 37, px: [100, 100] }
      ]
    })
  );
  assert.equal(parsed.crossings.length, 1);
});

// --- Stage 2.3: tap vs drag, and nearest-target hit-testing ---------------------------------

test("isTap: within the slop is a tap, past it is a drag", function () {
  assert.equal(Calibration.isTap(0, 0), true);
  assert.equal(Calibration.isTap(3, 0), true);
  assert.equal(Calibration.isTap(3, 3), false); // hypot(3,3) > 4
  assert.equal(Calibration.isTap(10, 0), false);
});

test("nextOverride cycles auto -> seam -> not_seam -> auto", function () {
  assert.equal(Calibration.nextOverride(null), "seam");
  assert.equal(Calibration.nextOverride("seam"), "not_seam");
  assert.equal(Calibration.nextOverride("not_seam"), null);
});

test("hitTest picks the nearest visible segment within the hit radius", function () {
  var near = { id: "near", visible: true, screenTrace: [[0, 0], [100, 0]] };
  var far = { id: "far", visible: true, screenTrace: [[0, 50], [100, 50]] };
  var hit = Calibration.hitTest([10, 3], [far, near], []);
  assert.equal(hit.kind, "segment");
  assert.equal(hit.candidate.id, "near");
});

test("hitTest never targets a segment that is not currently drawn", function () {
  var hidden = { id: "hidden", visible: false, screenTrace: [[0, 0], [100, 0]] };
  assert.equal(Calibration.hitTest([10, 0], [hidden], []), null);
});

test("hitTest returns null past the hit radius", function () {
  var seg = { id: "a", visible: true, screenTrace: [[0, 0], [100, 0]] };
  assert.equal(Calibration.hitTest([10, 100], [seg], []), null); // 25 px radius, 100 px away
});

test("hitTest: a crossing wins a tie against a segment at the same distance", function () {
  var seg = { id: "edge", visible: true, screenTrace: [[0, 0], [100, 0]] };
  var crossing = { id: "x", screenPx: [50, 20] };
  var hit = Calibration.hitTest([50, 10], [seg], [crossing]); // both exactly 10 px away
  assert.equal(hit.kind, "crossing");
  assert.equal(hit.candidate.id, "x");
});

test("hitTest picks the nearer of a segment and a crossing when they are not tied", function () {
  var seg = { id: "edge", visible: true, screenTrace: [[0, 20], [100, 20]] };
  var crossing = { id: "x", screenPx: [50, 5] };
  var hit = Calibration.hitTest([50, 0], [seg], [crossing]);
  assert.equal(hit.kind, "crossing"); // 5 px vs 20 px
  var farCrossing = { id: "y", screenPx: [50, 24] };
  var hit2 = Calibration.hitTest([50, 0], [seg], [farCrossing]);
  assert.equal(hit2.kind, "segment"); // 20 px vs 24 px
});
