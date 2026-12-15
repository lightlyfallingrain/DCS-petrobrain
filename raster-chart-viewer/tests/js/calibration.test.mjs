// Paper-sheet calibration overlay (plan `plans/hq-chart-layers/plan.md`, "Stage 2, revised
// (U10/U11)", Stage 2.2/2.3, and the crossing-dot rework that followed user feedback 2026-12-11):
// unit tests for calibration.js's pure core -- parsing the server's
// `GET /api/v1/calibration/<terrain>/<tier>` body (including the clicks list), the edge and sheet
// styling, projecting a trace through an injected viewport transform, and the flag/place/cancel
// tap decision. No DOM; `createController` is DOM-gated and untested here, the same convention as
// the rest of this suite. Video game add-on context -- an overlay on DCS World's own RasterCharts,
// nothing here touches real hardware.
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

// --- Stage 2.4: requested clicks ---------------------------------------------------------

function requestedClick(overrides) {
  var base = { kind: "anchor", lat: 35, lon: 37, px: [200, 300], cell: [35, 37], label: "click 35N 37E" };
  return Object.assign(base, overrides || {});
}

test("parseRequestedClick accepts a well-formed request", function () {
  assert.deepEqual(Calibration.parseRequestedClick(requestedClick()), requestedClick());
});

test("parseRequestedClick refuses an unknown kind, a bad cell, a fractional lat/lon, a non-finite px, or a missing label", function () {
  assert.equal(Calibration.parseRequestedClick(requestedClick({ kind: "navaid" })), null);
  assert.equal(Calibration.parseRequestedClick(requestedClick({ cell: [35] })), null);
  assert.equal(Calibration.parseRequestedClick(requestedClick({ cell: [35.5, 37] })), null);
  assert.equal(Calibration.parseRequestedClick(requestedClick({ lat: 35.5 })), null);
  assert.equal(Calibration.parseRequestedClick(requestedClick({ px: [NaN, 300] })), null);
  assert.equal(Calibration.parseRequestedClick(requestedClick({ label: null })), null);
  assert.equal(Calibration.parseRequestedClick(null), null);
  assert.equal(Calibration.parseRequestedClick("x"), null);
});

test("parseResults keeps a valid requested click and drops a malformed one, leaving the rest", function () {
  var parsed = Calibration.parseResults(
    body({
      based_on_clicks_revision: 1,
      segments: [],
      sheets: [],
      requested_clicks: [requestedClick(), requestedClick({ cell: null })]
    })
  );
  assert.equal(parsed.requestedClicks.length, 1);
  assert.deepEqual(parsed.requestedClicks[0], requestedClick());
});

// --- Stage 2.4b (U20): cell verdicts and the cell-quad lookup ---------------------------------

// The raw server shape (`chartlines.build_results`'s own field names).
function rawCellFit(overrides) {
  return Object.assign({ cell: [35, 37], verdict: "good", held_out_median_m: 12.5 }, overrides || {});
}

test("parseCell accepts a well-formed cell fit, with or without a held-out error", function () {
  assert.deepEqual(Calibration.parseCell(rawCellFit()), { cell: [35, 37], verdict: "good", heldOutMedianM: 12.5 });
  assert.deepEqual(
    Calibration.parseCell({ cell: [35, 37], verdict: "needs_click" }),
    { cell: [35, 37], verdict: "needs_click", heldOutMedianM: null }
  );
});

test("parseResults shows a cell the picture is cut through once, by its worse part", function () {
  var upper = Object.assign(rawCellFit(), { clip: [1, 0, 400] });
  var lower = Object.assign(rawCellFit(), { clip: [1, 400, 900], verdict: "needs_click", held_out_median_m: 60 });
  [[upper, lower], [lower, upper]].forEach(function (cells) {
    assert.deepEqual(Calibration.parseResults({ results_revision: 1, revision: 1, clicks_revision: 1, results: { cells: cells } }).cells, [
      { cell: [35, 37], verdict: "needs_click", heldOutMedianM: 60 }
    ]);
  });
});

test("parseCell refuses a bad cell, an unknown verdict, or a negative held-out error", function () {
  assert.equal(Calibration.parseCell({ cell: [35], verdict: "good" }), null);
  assert.equal(Calibration.parseCell({ cell: [35.5, 37], verdict: "good" }), null);
  assert.equal(Calibration.parseCell({ cell: [35, 37], verdict: "maybe" }), null);
  assert.deepEqual(Calibration.parseCell({ cell: [35, 37], verdict: "good", held_out_median_m: -1 }), {
    cell: [35, 37],
    verdict: "good",
    heldOutMedianM: null
  });
  assert.equal(Calibration.parseCell(null), null);
});

test("parseResults keeps a valid cell fit and drops a malformed one, leaving the rest", function () {
  var parsed = Calibration.parseResults(
    body({
      based_on_clicks_revision: 1,
      segments: [],
      sheets: [],
      cells: [
        { cell: [35, 37], verdict: "good" },
        { cell: [35, 38], verdict: "bogus" }
      ]
    })
  );
  assert.equal(parsed.cells.length, 1);
  assert.deepEqual(parsed.cells[0].cell, [35, 37]);
});

test("cellQuad looks up a cell's four corners from the crossing list, in south-west/east/north-east/north-west order", function () {
  var crossings = [
    { lat: 35, lon: 37, px: [0, 10] },
    { lat: 35, lon: 38, px: [10, 10] },
    { lat: 36, lon: 38, px: [10, 0] },
    { lat: 36, lon: 37, px: [0, 0] }
  ];
  var quad = Calibration.cellQuad([35, 37], Calibration.crossingLookup(crossings));
  assert.deepEqual(quad, [
    [0, 10],
    [10, 10],
    [10, 0],
    [0, 0]
  ]);
});

test("cellQuad is null when any of the cell's four corners was not surveyed", function () {
  var crossings = [
    { lat: 35, lon: 37, px: [0, 10] },
    { lat: 35, lon: 38, px: [10, 10] },
    { lat: 36, lon: 38, px: [10, 0] }
    // (36, 37), the cell's own north-west corner, is missing.
  ];
  assert.equal(Calibration.cellQuad([35, 37], Calibration.crossingLookup(crossings)), null);
});

test("parseResults defaults requestedClicks to an empty list when the field is absent", function () {
  var parsed = Calibration.parseResults(body({ based_on_clicks_revision: 1, segments: [], sheets: [] }));
  assert.deepEqual(parsed.requestedClicks, []);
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

// --- Crossing-dot rework: parsed clicks, derived colour, and the tap decision ---------------

function click(overrides) {
  return Object.assign({ id: "c1", kind: "anchor", lat: 36, lon: 37, px: [10, 20] }, overrides || {});
}

function crossingHit(crossing) {
  return { kind: "crossing", candidate: { crossing: crossing }, distPx: 1 };
}

function segmentHit(seg) {
  return { kind: "segment", candidate: { seg: seg }, distPx: 1 };
}

test("parseResults keeps a well-formed click of every kind, drops a malformed one", function () {
  var parsed = Calibration.parseResults(
    body(null, {
      clicks: [
        click({ id: "a", kind: "anchor" }),
        click({ id: "b", kind: "seam_toggle", lat: undefined, lon: undefined }),
        click({ id: "c", kind: "seed" }),
        click({ id: "d", kind: "check" }),
        // Stage 2.5 (U20 adaptation): a navaid click is identified by `navaid_id`, not
        // `lat`/`lon` -- it is almost never exactly on a whole-degree crossing.
        click({ id: "e", kind: "navaid", lat: undefined, lon: undefined, navaid_id: "ADA" }),
        click({ id: "f", kind: "anchor", px: [NaN, 1] }), // non-finite px
        click({ id: "g", kind: "anchor", lat: 36.5 }), // fractional lat on a crossing kind
        { id: "h", kind: "bogus", px: [1, 2] }, // unknown kind
        click({ id: "i", kind: "seam_toggle" }) // edge click never carries lat/lon anyway
      ]
    })
  );
  assert.deepEqual(
    parsed.clicks.map(function (c) {
      return c.id;
    }),
    ["a", "b", "c", "d", "e", "i"]
  );
});

test("parseResults parses clicks even when results is null (chart changed, or none yet)", function () {
  var parsed = Calibration.parseResults(body(null, { clicks: [click()] }));
  assert.equal(parsed.clicks.length, 1);
  assert.equal(parsed.sheets.length, 0);
});

test("crossingClickFor: the latest matching click wins, a different crossing or kind is ignored", function () {
  var clicks = [
    click({ id: "old", lat: 36, lon: 37, px: [1, 1] }),
    click({ id: "other-crossing", lat: 36, lon: 38, px: [2, 2] }),
    click({ id: "new", lat: 36, lon: 37, px: [3, 3] })
  ];
  var found = Calibration.crossingClickFor(clicks, 36, 37);
  assert.equal(found.id, "new");
  assert.equal(Calibration.crossingClickFor(clicks, 1, 1), null);
});

test("crossingVisual: the dot colour is derived from the clicks list", function () {
  var crossing = { lat: 36, lon: 37, px: [100, 100] };
  var untouched = Calibration.crossingVisual(crossing, [], null);
  assert.equal(untouched.state, "untouched");
  var withOtherClick = Calibration.crossingVisual(crossing, [click({ lat: 36, lon: 38 })], null);
  assert.equal(withOtherClick.state, "untouched"); // a click on a different crossing never colours this one
  var corrected = Calibration.crossingVisual(crossing, [click({ lat: 36, lon: 37, px: [55, 66] })], null);
  assert.equal(corrected.state, "corrected");
  assert.deepEqual(corrected.anchorPx, [55, 66]);
});

test("crossingVisual: a flagged dot reads flagged even with a correction already on record", function () {
  var crossing = { lat: 36, lon: 37, px: [100, 100] };
  var visual = Calibration.crossingVisual(crossing, [click({ lat: 36, lon: 37 })], { lat: 36, lon: 37 });
  assert.equal(visual.state, "flagged");
  var otherFlagged = Calibration.crossingVisual(crossing, [], { lat: 1, lon: 2 });
  assert.equal(otherFlagged.state, "untouched"); // flagged elsewhere does not touch this dot
});

test("decideTap: flag an untouched crossing dot, then place its real crossing on the next tap", function () {
  var crossing = { lat: 36, lon: 37 };
  var flagDecision = Calibration.decideTap(false, null, crossingHit(crossing), [10, 20]);
  assert.deepEqual(flagDecision, { action: "flag", lat: 36, lon: 37 });
  var placeDecision = Calibration.decideTap(false, { lat: 36, lon: 37 }, null, [30, 40]);
  assert.deepEqual(placeDecision, { action: "place", lat: 36, lon: 37, px: [30, 40] });
});

test("decideTap: tapping the flagged dot itself places its crossing at the tap", function () {
  var flagged = { lat: 36, lon: 37 };
  var decision = Calibration.decideTap(false, flagged, crossingHit({ lat: 36, lon: 37 }), [30, 40]);
  assert.deepEqual(decision, { action: "place", lat: 36, lon: 37, px: [30, 40] });
  var otherDot = Calibration.decideTap(false, flagged, crossingHit({ lat: 1, lon: 2 }), [31, 41]);
  assert.deepEqual(otherDot, { action: "place", lat: 36, lon: 37, px: [31, 41] });
});

test("decideTap: a drag is ignored, even while a dot is flagged and lands back on it", function () {
  var flagged = { lat: 36, lon: 37 };
  assert.equal(Calibration.decideTap(true, flagged, crossingHit(flagged), [30, 40]), null);
  assert.equal(Calibration.decideTap(true, null, segmentHit({ id: "m37:35", override: null }), [30, 40]), null);
  assert.equal(Calibration.decideTap(true, null, null, [30, 40]), null);
});

test("decideTap: a flagged dot takes precedence over a seam line underneath", function () {
  var flagged = { lat: 36, lon: 37 };
  var decision = Calibration.decideTap(false, flagged, segmentHit({ id: "m37:35", override: null }), [30, 40]);
  assert.deepEqual(decision, { action: "place", lat: 36, lon: 37, px: [30, 40] });
});

test("decideTap: unflagged, a seam hit toggles and a miss is a no-op", function () {
  var toggled = Calibration.decideTap(false, null, segmentHit({ id: "m37:35", override: null }), [30, 40]);
  assert.deepEqual(toggled, { action: "toggle_seam", edge: "m37:35", override: "seam", px: [30, 40] });
  assert.equal(Calibration.decideTap(false, null, null, [30, 40]), null);
});

test("anchorClickIds: only the anchor clicks, seam toggles and other kinds left out", function () {
  var clicks = [
    click({ id: "a", kind: "anchor" }),
    click({ id: "b", kind: "seam_toggle" }),
    click({ id: "c", kind: "seed" }),
    click({ id: "d", kind: "anchor" })
  ];
  assert.deepEqual(Calibration.anchorClickIds(clicks), ["a", "d"]);
});

// --- Stage 2.5 (U15): the navaid gate --------------------------------------------------------

function navaidClick(overrides) {
  return Object.assign({ id: "n1", kind: "navaid", navaid_id: "ADA", px: [500, 600] }, overrides || {});
}

test("parseNavaidRing accepts a well-formed ring, rejects a non-finite or non-positive radius", function () {
  var ring = Calibration.parseNavaidRing({ id: "ADA", ring_px: [10, 20], radius_px: 90 });
  assert.deepEqual(ring, { id: "ADA", ringPx: [10, 20], radiusPx: 90 });
  assert.equal(Calibration.parseNavaidRing({ id: "ADA", ring_px: [10, 20], radius_px: 0 }), null);
  assert.equal(Calibration.parseNavaidRing({ id: "ADA", ring_px: [10, 20], radius_px: NaN }), null);
  assert.equal(Calibration.parseNavaidRing({ id: "", ring_px: [10, 20], radius_px: 90 }), null);
  assert.equal(Calibration.parseNavaidRing({ id: "ADA", ring_px: [10, NaN], radius_px: 90 }), null);
});

test("parseResults parses navaid_gate rings, dropping a malformed one", function () {
  var parsed = Calibration.parseResults(
    body({
      based_on_clicks_revision: 1,
      navaid_gate: [
        { id: "ADA", ring_px: [10, 20], radius_px: 90 },
        { id: "bad", ring_px: [10, 20], radius_px: -1 }
      ]
    })
  );
  assert.equal(parsed.navaidGate.length, 1);
  assert.equal(parsed.navaidGate[0].id, "ADA");
});

test("parseResults parses a navaid click by navaid_id, not lat/lon", function () {
  var parsed = Calibration.parseResults(body(null, { clicks: [navaidClick()] }));
  assert.equal(parsed.clicks.length, 1);
  assert.equal(parsed.clicks[0].navaidId, "ADA");
  assert.equal(parsed.clicks[0].lat, undefined);
});

test("parseResults drops a navaid click with no navaid_id", function () {
  var parsed = Calibration.parseResults(body(null, { clicks: [navaidClick({ navaid_id: undefined })] }));
  assert.equal(parsed.clicks.length, 0);
});

test("navaidClickFor: the latest click naming this id wins, a different id is ignored", function () {
  // navaidClickFor reads already-parsed clicks (parseClick's own `navaidId`, camelCase),
  // not the raw wire shape `navaidClick()` builds for parseResults above.
  var clicks = [
    { id: "n1", kind: "navaid", navaidId: "ADA", px: [1, 1] },
    { id: "n2", kind: "navaid", navaidId: "KTN", px: [2, 2] },
    { id: "n3", kind: "navaid", navaidId: "ADA", px: [3, 3] }
  ];
  assert.deepEqual(Calibration.navaidClickFor(clicks, "ADA"), clicks[2]);
  assert.equal(Calibration.navaidClickFor(clicks, "NAT"), null);
});

test("hitTestNavaidGate: a tap anywhere inside a ring answers it, not only near its centre", function () {
  var candidates = [{ ring: { id: "ADA" }, screenPx: [100, 100], screenRadius: 200, answered: false }];
  assert.equal(Calibration.hitTestNavaidGate([250, 100], candidates).ring.id, "ADA");
  assert.equal(Calibration.hitTestNavaidGate([301, 100], candidates), null);
});

test("hitTestNavaidGate: in an overlap the nearer centre wins, and an unanswered ring beats an answered one", function () {
  var a = { ring: { id: "ADN" }, screenPx: [100, 100], screenRadius: 100, answered: false };
  var b = { ring: { id: "ADA" }, screenPx: [180, 100], screenRadius: 100, answered: false };
  assert.equal(Calibration.hitTestNavaidGate([130, 100], [a, b]).ring.id, "ADN");
  assert.equal(Calibration.hitTestNavaidGate([160, 100], [a, b]).ring.id, "ADA");
  a.answered = true;
  assert.equal(Calibration.hitTestNavaidGate([130, 100], [a, b]).ring.id, "ADA");
  // Outside the unanswered ring, the answered one is still re-answerable.
  assert.equal(Calibration.hitTestNavaidGate([20, 100], [a, b]).ring.id, "ADN");
});

test("decideNavaidTap: a tap on a ring answers it at the raw tap point, never the ring centre", function () {
  var hit = { ring: { id: "ADA" }, screenPx: [100, 100] };
  var decision = Calibration.decideNavaidTap(false, hit, [250, 260]);
  assert.deepEqual(decision, { action: "navaid", id: "ADA", px: [250, 260] });
});

test("decideNavaidTap: a drag or a miss decides nothing", function () {
  var hit = { ring: { id: "ADA" }, screenPx: [100, 100] };
  assert.equal(Calibration.decideNavaidTap(true, hit, [250, 260]), null);
  assert.equal(Calibration.decideNavaidTap(false, null, [250, 260]), null);
});
