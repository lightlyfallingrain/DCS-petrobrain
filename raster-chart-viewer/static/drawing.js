"use strict";

// RC-2: freehand marker drawing over the 32m chart tier. Video game add-on context -- this is a
// browser drawing layer over DCS World's own RasterCharts, nothing here touches real hardware.
//
// Two layers in one file (plans/rc2-chart-drawing/plan.md; RC-3 next stage, snap-spec.md, adds
// marker-snap-to-ruler-edge without changing this split):
//   - a pure core (stroke list, undo/clear, point thinning, screen-width maths, JSON
//     serialize/parse, and the marker-snap geometry/state machine) with no DOM, exported for
//     `node --test`;
//   - a DOM/OpenSeadragon wiring layer on top, built only when a browser `document` exists.
// No build step: `var`, no arrow functions/template literals, plain `module.exports` /
// `window` global -- matching index.html's own inline script style.
(function () {
  "use strict";

  // The three pens the user picks from (plan U2). Also the allow-list a parsed stroke's colour
  // is checked against, so a malformed/foreign sessionStorage value can never reach
  // ctx.strokeStyle with an arbitrary string.
  var ALLOWED_COLORS = ["red", "blue", "black"];

  // U3 -- fixed width in *chart* pixels, so a stroke looks thicker zoomed in and thinner zoomed
  // out, like a real marker on paper. First cut, chosen by eye and still to be tuned ("width
  // TBD", user 2026-12-08): 16 chart px is about 0.5 km at the 32 m/px tier, about 1 mm on a
  // 1:500k paper chart.
  var MARKER_WIDTH_CHART_PX = 16;

  // RC-3 eraser (eraser-spec.md E1-E4): a mode beside the pens. An eraser stroke is stored in the
  // active layer like a pen stroke, with its own width, and drawn with "destination-out" so it
  // clears that layer's lines under it to transparent. Width in chart px, from
  // tools-config.json `eraser.width_km` (E7, user 2026-12-09: "default eraser size to 10*pen size" -- 5.12 km), bounded so a stored
  // or configured value stays sane.
  var ERASER = "eraser";
  var CHART_PX_PER_KM = 1000 / 32; // the 32m tier, ruler.js's measured CHART_M_PER_PX
  var DEFAULT_ERASER_WIDTH_KM = 10 * (MARKER_WIDTH_CHART_PX / CHART_PX_PER_KM); // 160 chart px, 5.12 km
  var ERASER_WIDTH_MIN_KM = 0.05;
  var ERASER_WIDTH_MAX_KM = 20;
  var ERASER_WIDTH_MIN_PX = ERASER_WIDTH_MIN_KM * CHART_PX_PER_KM;
  var ERASER_WIDTH_MAX_PX = ERASER_WIDTH_MAX_KM * CHART_PX_PER_KM;

  // Floor on the on-screen stroke width in CSS px. Without it, a stroke zoomed far out would
  // render below one screen pixel and vanish entirely. First cut, chosen by eye.
  var MIN_SCREEN_WIDTH_PX = 1;

  // Skip a new point closer than this to the last *recorded* point, in screen (CSS) pixels, so a
  // slow drag does not bloat the stored stroke with near-duplicate points. First cut, chosen by
  // eye.
  var POINT_THIN_SCREEN_PX = 2;

  function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  // A point is a plain [x, y] pair of finite numbers -- never NaN/Infinity (sane values: a
  // non-finite point must never reach storage or the canvas).
  function isFinitePoint(point) {
    return (
      Array.isArray(point) &&
      point.length === 2 &&
      isFiniteNumber(point[0]) &&
      isFiniteNumber(point[1])
    );
  }

  function isAllowedColor(color) {
    return ALLOWED_COLORS.indexOf(color) !== -1;
  }

  function isSaneEraserWidth(widthPx) {
    return isFiniteNumber(widthPx) && widthPx >= ERASER_WIDTH_MIN_PX && widthPx <= ERASER_WIDTH_MAX_PX;
  }

  // The eraser width (chart px) from a parsed tools-config.json object's optional `eraser`.
  // Returns {widthPx, error}; invalid -> the default with the reason (same posture as the tools).
  // L9 (user, 2026-12-09: "an animation for layer on/off ... like a sheet of transparent film
  // being rolled onto/off the map" -- "yes, do it, use recommendations"): how long a roll takes,
  // from tools-config.json `layers.roll_seconds`. 0 switches the animation off. Returns
  // {seconds, error}; invalid -> the default with the reason.
  var DEFAULT_ROLL_SECONDS = 1.2; // user, 2026-12-09: "roll time: 1.2 s"
  var ROLL_SECONDS_MAX = 3;
  function rollSecondsFromConfig(config) {
    if (!config || typeof config !== "object" || config.layers === undefined) {
      return { seconds: DEFAULT_ROLL_SECONDS, error: null };
    }
    var l = config.layers;
    if (!l || typeof l !== "object" || Array.isArray(l)) {
      return { seconds: DEFAULT_ROLL_SECONDS, error: "layers must be an object" };
    }
    var s = l.roll_seconds === undefined ? DEFAULT_ROLL_SECONDS : l.roll_seconds;
    if (!isFiniteNumber(s) || s < 0 || s > ROLL_SECONDS_MAX) {
      return { seconds: DEFAULT_ROLL_SECONDS, error: "layers.roll_seconds must be a number from 0 to " + ROLL_SECONDS_MAX };
    }
    return { seconds: s, error: null };
  }

  // L10 (user, 2026-12-09, on "If you want the sheet to stay faintly visible while the layer is
  // on, that's a small addition": "do this"): each layer that is on lays a faint film tint over
  // the map, under its lines. `layers.film_opacity` in tools-config.json; 0 = no tint.
  var DEFAULT_FILM_OPACITY = 0.06;
  var FILM_OPACITY_MAX = 0.5;
  function filmOpacityFromConfig(config) {
    var l = config && typeof config === "object" ? config.layers : undefined;
    if (l === undefined || l === null || typeof l !== "object" || Array.isArray(l) || l.film_opacity === undefined) {
      return { opacity: DEFAULT_FILM_OPACITY, error: null }; // a bad `layers` is reported by rollSecondsFromConfig
    }
    var o = l.film_opacity;
    if (!isFiniteNumber(o) || o < 0 || o > FILM_OPACITY_MAX) {
      return { opacity: DEFAULT_FILM_OPACITY, error: "layers.film_opacity must be a number from 0 to " + FILM_OPACITY_MAX };
    }
    return { opacity: o, error: null };
  }

  // L9: how far across the map (0..1, from the left) a layer's film covers, `t` seconds into a
  // roll of `seconds`, rolling "on" (left to right) or "off" (back to the left). Eased in and
  // out. A finished (or zero-length) roll gives 1 for on and 0 for off.
  function rollCoverage(direction, t, seconds) {
    var p = seconds > 0 && isFiniteNumber(t) ? Math.min(1, Math.max(0, t / seconds)) : 1;
    var eased = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
    return direction === "on" ? eased : 1 - eased;
  }

  function eraserWidthFromConfig(config) {
    var fallbackPx = DEFAULT_ERASER_WIDTH_KM * CHART_PX_PER_KM;
    if (!config || typeof config !== "object" || config.eraser === undefined) {
      return { widthPx: fallbackPx, error: null };
    }
    var e = config.eraser;
    if (!e || typeof e !== "object" || Array.isArray(e)) {
      return { widthPx: fallbackPx, error: "eraser must be an object" };
    }
    var km = e.width_km === undefined ? DEFAULT_ERASER_WIDTH_KM : e.width_km;
    if (!isFiniteNumber(km) || km < ERASER_WIDTH_MIN_KM || km > ERASER_WIDTH_MAX_KM) {
      return {
        widthPx: fallbackPx,
        error: "eraser.width_km must be a number from " + ERASER_WIDTH_MIN_KM + " to " + ERASER_WIDTH_MAX_KM
      };
    }
    return { widthPx: km * CHART_PX_PER_KM, error: null };
  }

  // Default/first layer id. Layer ids are never reused or renumbered within a store (matching
  // this project's own ID convention elsewhere); see nextLayerId below.
  var FIRST_LAYER_ID = "L1";

  // `hq` (plan Stage 4, [[RC-4]]) is `null` for an ordinary, player-made layer, or
  // `{sheetId, marks}` for one that arrived from an HQ sheet (hq-sheets.js's own `mergeSheets`,
  // which calls this directly to build the layer it inserts -- see that module for why it reuses
  // this rather than its own id-minting).
  function makeLayer(id, name, hq) {
    return { id: id, name: name, visible: true, strokes: [], hq: hq || null };
  }

  // U24: a store is a list of layers plus which one is active (new strokes, Undo and Clear all
  // act on the active layer only -- "drawing to top most active layer only", user 2026-12-08). A
  // fresh store always has exactly one layer, so beginStroke/undoStroke/clearStrokes never need to
  // special-case "no layer yet". `hqSeen` (plan Stage 4) is every HQ sheet id ever merged into this
  // store, so a bin never lets the same sheet reappear in this tab (E7/U4).
  function createStore() {
    var layer = makeLayer(FIRST_LAYER_ID, "Layer 1");
    return { layers: [layer], activeLayerId: layer.id, hqSeen: [] };
  }

  function activeLayer(store) {
    for (var i = 0; i < store.layers.length; i++) {
      if (store.layers[i].id === store.activeLayerId) {
        return store.layers[i];
      }
    }
    return null;
  }

  // The next unused "L<n>" id in `store` -- ids are never reused within a store, even across a
  // layer that no longer exists (this stage has no delete, but addLayer alone must still never
  // collide if layers are added repeatedly).
  function nextLayerId(store) {
    var maxN = 0;
    store.layers.forEach(function (layer) {
      var m = /^L(\d+)$/.exec(layer.id);
      if (m) {
        maxN = Math.max(maxN, parseInt(m[1], 10));
      }
    });
    return "L" + (maxN + 1);
  }

  // The next unused "S<n>" id on `layer` -- same algorithm as nextLayerId above, scoped to one
  // layer's own strokes rather than the whole store (plan Stage 1, [[RC-5]]: a stroke id only
  // has to be unique within the layer it lives on, mirroring `mission_layers.py`'s own
  // per-layer duplicate check). Never reused, even across a deleted stroke.
  function nextStrokeId(layer) {
    var maxN = 0;
    layer.strokes.forEach(function (stroke) {
      var m = /^S(\d+)$/.exec(stroke.id || "");
      if (m) {
        maxN = Math.max(maxN, parseInt(m[1], 10));
      }
    });
    return "S" + (maxN + 1);
  }

  // Adds a new layer, makes it the active one (so "add a layer" and "draw on it" is one action,
  // not two), and returns it. `name` defaults to "Layer <n>" (n = how many layers exist after
  // adding, so the first default layer and this one are never both "Layer 1").
  function addLayer(store, name) {
    var layer = makeLayer(nextLayerId(store), name || "Layer " + (store.layers.length + 1));
    store.layers.push(layer);
    store.activeLayerId = layer.id;
    return layer;
  }

  // Makes `layerId` the active layer (new strokes, Undo and Clear all target it from then on).
  // Returns whether `layerId` names a layer that exists -- a stale id (e.g. from a UI built before
  // a layer was removed, if that is ever added) is a no-op, not a thrown error.
  function selectLayer(store, layerId) {
    for (var i = 0; i < store.layers.length; i++) {
      if (store.layers[i].id === layerId) {
        store.activeLayerId = layerId;
        return true;
      }
    }
    return false;
  }

  // L3 (user, 2026-12-09: "each layer tab gets a small trash can icon at bottom. Clicking on it
  // deletes layer."): removes `layerId` and its lines. If it was the active layer, the one before
  // it (else the one after) becomes active. Deleting the only layer leaves a fresh empty
  // "Layer 1" in its place, so a store always has one layer. Returns whether a layer was removed.
  // (nextLayerId may then hand out a deleted layer's id again; ids are internal, nothing outside
  // the store refers to a deleted one.)
  function deleteLayer(store, layerId) {
    var index = -1;
    for (var i = 0; i < store.layers.length; i++) {
      if (store.layers[i].id === layerId) {
        index = i;
      }
    }
    if (index < 0) {
      return false;
    }
    store.layers.splice(index, 1);
    if (store.layers.length === 0) {
      var fresh = makeLayer(nextLayerId(store), "Layer 1");
      store.layers.push(fresh);
      store.activeLayerId = fresh.id;
    } else if (store.activeLayerId === layerId) {
      store.activeLayerId = store.layers[Math.max(0, index - 1)].id;
    }
    return true;
  }

  // L11 (user, 2026-12-10: "double clip on layer name -> rename"): sets a layer's name, trimmed
  // and cut to LAYER_NAME_MAX characters. An empty name is refused (the layer keeps its own).
  // Returns whether the name changed.
  var LAYER_NAME_MAX = 40;
  function renameLayer(store, layerId, name) {
    if (typeof name !== "string") {
      return false;
    }
    var clean = name.replace(/\s+/g, " ").trim().slice(0, LAYER_NAME_MAX);
    if (!clean) {
      return false;
    }
    for (var i = 0; i < store.layers.length; i++) {
      if (store.layers[i].id === layerId) {
        var changed = store.layers[i].name !== clean;
        store.layers[i].name = clean;
        return changed;
      }
    }
    return false;
  }

  // L6 (user, 2026-12-09: "layers can be reordered by dragging on the tab. layer order defines
  // drawing order, bottom layer first, then in order upwards"): moves `layerId` to array index
  // `toIndex` (counted after taking it out, clamped). Array order is paint order, first = bottom.
  // Returns whether the order changed.
  function moveLayer(store, layerId, toIndex) {
    var from = -1;
    for (var i = 0; i < store.layers.length; i++) {
      if (store.layers[i].id === layerId) {
        from = i;
      }
    }
    if (from < 0 || typeof toIndex !== "number" || !isFinite(toIndex)) {
      return false;
    }
    var layer = store.layers.splice(from, 1)[0];
    var to = Math.max(0, Math.min(store.layers.length, Math.round(toIndex)));
    store.layers.splice(to, 0, layer);
    return to !== from;
  }

  // L4 (user, 2026-12-09: "remove layer checkbox - click on tab enables/disables. gray out
  // inactive tabs." ... "top-most only. reordering will come next. Treat layer that is on top in
  // tab order as active."): the layer drawn on is the top-most one that is switched on. Layers
  // paint in array order, so the top-most is the *last* visible one (the page lists the tabs
  // last-first). With every layer off there is none (activeLayerId null), and nothing is drawn.
  // Returns the new active id.
  function activateTopVisible(store) {
    store.activeLayerId = null;
    for (var i = store.layers.length - 1; i >= 0; i--) {
      if (store.layers[i].visible) {
        store.activeLayerId = store.layers[i].id;
        break;
      }
    }
    return store.activeLayerId;
  }

  function setLayerVisible(store, layerId, visible) {
    for (var i = 0; i < store.layers.length; i++) {
      if (store.layers[i].id === layerId) {
        store.layers[i].visible = Boolean(visible);
        return true;
      }
    }
    return false;
  }

  // Read-only layer summaries for the toolbar UI (id/name/visible/whether it is the active one) --
  // never the layers themselves, so a caller cannot mutate `strokes` by holding this. `hqSheetId`
  // (plan Stage 4, [[RC-4]]) is the sheet id when this layer arrived from an HQ sheet, else
  // `null` -- the page's own bin handler uses it to tell the server a sheet was binned (U4)
  // without needing to reach into the store itself.
  function listLayers(store) {
    return store.layers.map(function (layer) {
      return {
        id: layer.id,
        name: layer.name,
        visible: layer.visible,
        active: layer.id === store.activeLayerId,
        hqSheetId: layer.hq ? layer.hq.sheetId : null
      };
    });
  }

  // Starts a new stroke with its first point and appends it to the *active* layer (U24). Returns
  // the stroke (so the caller can keep appending to it while the pointer is down), or null if
  // there is no active layer, or the colour or point is not sane. `color` may be ERASER, with
  // `eraserWidthPx` (chart px) the width it keeps (E4); a pen stroke ignores it.
  function beginStroke(store, color, point, eraserWidthPx) {
    var layer = activeLayer(store);
    var isEraser = color === ERASER;
    if (!layer || !(isAllowedColor(color) || isEraser) || !isFinitePoint(point)) {
      return null;
    }
    if (isEraser && !isSaneEraserWidth(eraserWidthPx)) {
      return null;
    }
    // Stable id (plan Stage 1, [[RC-5]]): mission mode names a stroke by id in its own
    // add_stroke/delete_stroke ops, so every stroke needs one from the moment it exists, not
    // only once (if ever) it is sent over the wire.
    var stroke = { id: nextStrokeId(layer), color: color, points: [[point[0], point[1]]] };
    if (isEraser) {
      stroke.widthPx = eraserWidthPx;
    }
    layer.strokes.push(stroke);
    return stroke;
  }

  // Appends `point` (chart px) to `stroke` unless it fails point-thinning against
  // `lastScreenPoint` (the screen px of the last point actually recorded) relative to
  // `newScreenPoint` (the screen px of `point`, for the same comparison). Either screen point may
  // be omitted (e.g. the very first drag point), which skips thinning. Returns whether the point
  // was recorded.
  function appendPoint(stroke, point, lastScreenPoint, newScreenPoint, minScreenDist) {
    if (!stroke || !isFinitePoint(point)) {
      return false;
    }
    if (isFinitePoint(lastScreenPoint) && isFinitePoint(newScreenPoint)) {
      var dx = newScreenPoint[0] - lastScreenPoint[0];
      var dy = newScreenPoint[1] - lastScreenPoint[1];
      if (Math.sqrt(dx * dx + dy * dy) < minScreenDist) {
        return false;
      }
    }
    stroke.points.push([point[0], point[1]]);
    return true;
  }

  // RC-3 next stage (snap-spec.md): projects `point` ([x, y]) onto the segment from `segZero` to
  // `segEnd` (each {x, y}, the shape chart-tools.js's own `findNearestSnapEdge` hands back), clamped
  // to the segment's own ends. `clamped` is true when the point's *unclamped* nearest position on
  // the segment's line falls beyond one of the ends -- used to tell "between the ends" (S2) apart
  // from "off either end" (S4). Duplicated from chart-tools.js's own `projectPointOnSegment` rather
  // than required cross-module (each pure-core module in this project stays self-contained in the
  // browser -- see ruler.js's own `normalizeAngleDeg` comment for the same convention); the one
  // difference is this module's `[x, y]` point convention vs. chart-tools.js's `{x, y}`. Returns
  // null for non-finite input or a zero-length segment (sane values).
  function projectPointOnSegment(point, segZero, segEnd) {
    if (
      !isFinitePoint(point) ||
      !segZero || !isFiniteNumber(segZero.x) || !isFiniteNumber(segZero.y) ||
      !segEnd || !isFiniteNumber(segEnd.x) || !isFiniteNumber(segEnd.y)
    ) {
      return null;
    }
    var dx = segEnd.x - segZero.x;
    var dy = segEnd.y - segZero.y;
    var lenSq = dx * dx + dy * dy;
    if (!isFiniteNumber(lenSq) || lenSq < 1e-9) {
      return null;
    }
    var t = ((point[0] - segZero.x) * dx + (point[1] - segZero.y) * dy) / lenSq;
    var clampedT = Math.max(0, Math.min(1, t));
    return { point: [segZero.x + clampedT * dx, segZero.y + clampedT * dy], clamped: t < 0 || t > 1 };
  }

  // Euclidean distance between two `[x, y]` points. Returns null for non-finite input/result
  // (sane values) rather than NaN.
  function distanceBetweenPoints(a, b) {
    if (!isFinitePoint(a) || !isFinitePoint(b)) {
      return null;
    }
    var dx = a[0] - b[0];
    var dy = a[1] - b[1];
    var dist = Math.sqrt(dx * dx + dy * dy);
    return isFiniteNumber(dist) ? dist : null;
  }

  // RC-3 next stage: the initial snap state for a new stroke, from the {edge, leaveDistancePx}
  // candidate chart-tools.js's `findNearestSnapEdge` returned (or null, no nearby edge). Returns
  // {snapped: false} for a missing/malformed candidate (sane values) -- the stroke then starts
  // freehand, exactly as before this stage.
  function snapStateFromCandidate(candidate) {
    if (!candidate || !candidate.edge || !isFiniteNumber(candidate.leaveDistancePx)) {
      return { snapped: false };
    }
    return { snapped: true, edge: candidate.edge, leaveDistancePx: candidate.leaveDistancePx };
  }

  // The marker-snap state machine for one stroke (snap-spec.md S2-S4): "snapped" while the stroke
  // follows a ruler's ticked edge, "freehand" once it leaves -- and it never re-snaps within the
  // same stroke (S4: "It does not snap again... first cut, to confirm live" -- an already-freehand
  // state is a pass-through, never transitions back). `point` is the raw pointer position ([x, y],
  // chart px); returns {state, point} -- the point to actually record is the edge projection while
  // still snapped, or the raw point once freehand (S4: "the stroke continues freehand from that
  // point, joined to the snapped segment").
  function advanceSnap(state, point) {
    if (!state || !state.snapped || !isFinitePoint(point)) {
      return { state: { snapped: false }, point: point };
    }
    var proj = projectPointOnSegment(point, state.edge.zero, state.edge.end);
    if (!proj || proj.clamped) {
      return { state: { snapped: false }, point: point };
    }
    var dist = distanceBetweenPoints(point, proj.point);
    if (dist === null || dist > state.leaveDistancePx) {
      return { state: { snapped: false }, point: point };
    }
    return { state: state, point: proj.point };
  }

  // While a stroke is snapped to an edge (S3), the stroke is always exactly the straight segment
  // from the start point's projection to the current point's projection: the first move after the
  // press appends the second point, every later move while still snapped replaces it (the stroke
  // never grows past two points while snapped) -- so the rendered line always matches "from the
  // start point's projection to the current point's projection" instead of accumulating a
  // freehand-style polyline. Returns false for a malformed stroke/point (sane values).
  function setSnappedEndpoint(stroke, point) {
    if (!stroke || !isFinitePoint(point)) {
      return false;
    }
    if (stroke.points.length < 2) {
      stroke.points.push([point[0], point[1]]);
    } else {
      stroke.points[1] = [point[0], point[1]];
    }
    return true;
  }

  // Remove one specific stroke (by identity) from the *active* layer -- used to drop a stroke that
  // turned out to be the first finger of a two-finger pan/zoom gesture, not a drawing. A stroke
  // always starts on the layer that was active at the time (beginStroke above), so this always
  // looks in the right place even if the active layer changed mid-gesture. Returns true when the
  // stroke was found and removed.
  function cancelStroke(store, stroke) {
    var layer = activeLayer(store);
    if (!layer) {
      return false;
    }
    var i = layer.strokes.indexOf(stroke);
    if (i < 0) {
      return false;
    }
    layer.strokes.splice(i, 1);
    return true;
  }

  // Removes the last stroke on the *active* layer only (U24) -- committed or still in progress
  // (the caller is responsible for dropping its own reference to an in-progress stroke
  // afterwards). Returns the removed stroke, or null if there was none.
  function undoStroke(store) {
    var layer = activeLayer(store);
    if (!layer || layer.strokes.length === 0) {
      return null;
    }
    return layer.strokes.pop();
  }

  // Removes one stroke by id from `layerId` (plan Stage 1, [[RC-5]]) -- the id-based counterpart
  // to undoStroke's positional pop. Mission mode needs this: a delete_stroke op names a stroke by
  // id, not by position (there is no positional "undo" op in `mission_layers.py`'s own
  // vocabulary), so "Undo" becomes "find the active layer's last stroke, then delete it by id"
  // once a device is in mission mode -- and this is the primitive that removal goes through, in
  // both modes, so the same local mutation is also what gets sent as an op. Returns whether a
  // matching stroke was found and removed.
  function deleteStroke(store, layerId, strokeId) {
    for (var i = 0; i < store.layers.length; i++) {
      if (store.layers[i].id === layerId) {
        var strokes = store.layers[i].strokes;
        for (var j = 0; j < strokes.length; j++) {
          if (strokes[j].id === strokeId) {
            strokes.splice(j, 1);
            return true;
          }
        }
        return false;
      }
    }
    return false;
  }

  // Empties the *active* layer only (U24: "Undo and Clear act on the selected layer only, not on
  // every layer") -- other layers, and the layer list itself, are untouched.
  function clearStrokes(store) {
    var layer = activeLayer(store);
    if (layer) {
      layer.strokes = [];
    }
  }

  // Screen (CSS px) line width for a stroke, given `scale` (screen px per one chart/image px at
  // the current zoom). Falls back to the floor on a non-finite or non-positive scale, or a
  // non-finite result, so a bad viewport reading never reaches a canvas width (sane values).
  function screenLineWidth(scale, markerWidthChartPx, minScreenWidthPx) {
    if (!isFiniteNumber(scale) || scale <= 0) {
      return minScreenWidthPx;
    }
    var width = markerWidthChartPx * scale;
    if (!isFiniteNumber(width) || width <= 0) {
      return minScreenWidthPx;
    }
    return width < minScreenWidthPx ? minScreenWidthPx : width;
  }

  // HQ chart layers (plan Stage 3/4, [[RC-4]]): the three mark kinds a layer's `hq.marks` can
  // hold once a sheet is merged in (hq-sheets.js's own `mergeSheets`), and what `parseStore`
  // below re-validates on a sessionStorage round-trip. hq-sheets.js validates the server's own
  // `marks_px` JSON with its own copy of the same rules (a second trust boundary, network rather
  // than local storage) -- see that module's comment for why this is duplicated rather than
  // required cross-module, matching chart-tools.js's own geometry duplication.
  var HQ_MARK_KINDS = ["circle", "polyline", "text"];
  // Named fills under a closed polyline (MI-B12, 2026-12-16: "dark grey transparent bg to those
  // boxes so that they are easier to read"); mirrors `sheets.ALLOWED_FILLS`. An unknown name
  // drops the whole mark, like an unknown colour.
  var HQ_FILLS = ["backdrop"];
  // The "backdrop" fill: white, translucent, so the chart still shows through (user, 2026-12-16:
  // "replace grey with white", after a dark grey first cut). Opacity a first cut.
  var HQ_BACKDROP_FILL = "rgba(255, 255, 255, 0.55)";

  function isPositiveFinite(value) {
    return isFiniteNumber(value) && value > 0;
  }

  // One mark, defensively: an unknown kind/colour, a non-finite point/size, or (for a polyline) any
  // bad point drops the whole mark -- never a half-drawn shape. `width_px` is optional on a
  // circle/polyline (absent means "the pen's own width", drawn at `MARKER_WIDTH_CHART_PX`, same as
  // a player stroke). Field names stay the server's own snake_case (`radius_px`/`width_px`/
  // `size_px`) rather than being renamed to camelCase on the way in: the same object is later
  // serialized straight back out by `serializeStore` (plain `JSON.stringify`), so a renaming
  // layer here would only have to be undone there -- and silently wasn't, the first time this was
  // written (a session reload lost every HQ mark's radius/width/size, since `serializeStore` wrote
  // `radiusPx` but this function only ever looked for `radius_px`).
  function parseOneHqMark(raw) {
    if (!raw || typeof raw !== "object" || HQ_MARK_KINDS.indexOf(raw.kind) === -1 || !isAllowedColor(raw.color)) {
      return null;
    }
    var widthPx = raw.width_px === undefined ? null : raw.width_px;
    if (widthPx !== null && !isPositiveFinite(widthPx)) {
      return null;
    }
    if (raw.kind === "circle") {
      if (!isFinitePoint(raw.at) || !isPositiveFinite(raw.radius_px)) {
        return null;
      }
      return { kind: "circle", color: raw.color, at: [raw.at[0], raw.at[1]], radius_px: raw.radius_px, width_px: widthPx };
    }
    if (raw.kind === "polyline") {
      if (!Array.isArray(raw.points) || raw.points.length < 2) {
        return null;
      }
      var points = [];
      for (var i = 0; i < raw.points.length; i++) {
        if (!isFinitePoint(raw.points[i])) {
          return null;
        }
        points.push([raw.points[i][0], raw.points[i][1]]);
      }
      var fill = raw.fill === undefined || raw.fill === null ? null : raw.fill;
      if (fill !== null && HQ_FILLS.indexOf(fill) === -1) {
        return null;
      }
      var mark = { kind: "polyline", color: raw.color, points: points, width_px: widthPx };
      if (fill !== null) {
        mark.fill = fill;
      }
      return mark;
    }
    // text
    if (!isFinitePoint(raw.at) || typeof raw.text !== "string" || raw.text === "" || !isPositiveFinite(raw.size_px)) {
      return null;
    }
    return { kind: "text", color: raw.color, at: [raw.at[0], raw.at[1]], text: raw.text, size_px: raw.size_px };
  }

  function parseHqMarks(raw) {
    if (!Array.isArray(raw)) {
      return [];
    }
    var result = [];
    for (var i = 0; i < raw.length; i++) {
      var mark = parseOneHqMark(raw[i]);
      if (mark) {
        result.push(mark);
      }
    }
    return result;
  }

  // Paints HQ marks (chart px, converted server-side) into `targetCtx`. `scale` is screen px per
  // chart px and `toScreen` maps a chart point to the screen; both are arguments, so this can be
  // run in a test. drawLayer calls it *before* the layer's own strokes: the eraser and Undo must
  // treat HQ ink exactly like pen ink. Until 2026-12-14 it read a `scale` that was not in scope
  // and threw on the first mark, so no HQ sheet ever drew; no test ran it.
  function paintHqMarks(targetCtx, marks, scale, toScreen, fontFor) {
    (marks || []).forEach(function (mark) {
      targetCtx.strokeStyle = mark.color;
      targetCtx.fillStyle = mark.color;
      targetCtx.lineWidth = screenLineWidth(scale, mark.width_px || MARKER_WIDTH_CHART_PX, MIN_SCREEN_WIDTH_PX);
      targetCtx.lineCap = "round";
      targetCtx.lineJoin = "round";
      if (mark.kind === "circle") {
        var center = toScreen(mark.at);
        targetCtx.beginPath();
        targetCtx.arc(center[0], center[1], Math.max(1, mark.radius_px * scale), 0, Math.PI * 2);
        targetCtx.stroke();
      } else if (mark.kind === "polyline") {
        targetCtx.beginPath();
        mark.points.forEach(function (point, i) {
          var p = toScreen(point);
          if (i === 0) {
            targetCtx.moveTo(p[0], p[1]);
          } else {
            targetCtx.lineTo(p[0], p[1]);
          }
        });
        if (mark.fill === "backdrop") {
          targetCtx.closePath();
          targetCtx.fillStyle = HQ_BACKDROP_FILL;
          targetCtx.fill();
          targetCtx.fillStyle = mark.color;
        }
        targetCtx.stroke();
      } else if (mark.kind === "text") {
        var at = toScreen(mark.at);
        targetCtx.font = fontFor(Math.max(MIN_SCREEN_WIDTH_PX, mark.size_px * scale));
        targetCtx.textBaseline = "middle";
        targetCtx.fillText(mark.text, at[0], at[1]);
      }
    });
  }

  // The co-moving-fields table (plan Stage 3/4): "a layer whose hq fails to parse keeps its
  // strokes and loses only the bad marks" -- a malformed `hq` (not an object, or no `sheetId`)
  // becomes `null` (an ordinary layer, strokes untouched); a well-formed `hq` with some bad marks
  // keeps `sheetId` and only drops those marks (parseHqMarks already does that per-mark).
  function parseHqField(raw) {
    if (!raw || typeof raw !== "object" || typeof raw.sheetId !== "string" || raw.sheetId === "") {
      return null;
    }
    return { sheetId: raw.sheetId, marks: parseHqMarks(raw.marks) };
  }

  // The next unused "S<n>" id, minting into (and tracking against) `usedIds` -- the local
  // counterpart to nextStrokeId for parseStrokeList below, which must mint while scanning a list
  // it has not finished building into a real layer yet.
  function mintStrokeId(usedIds) {
    var maxN = 0;
    usedIds.forEach(function (id) {
      var m = /^S(\d+)$/.exec(id);
      if (m) {
        maxN = Math.max(maxN, parseInt(m[1], 10));
      }
    });
    var id = "S" + (maxN + 1);
    usedIds.push(id);
    return id;
  }

  // Defensively parses a raw `stroke.points`-shaped value (used both for a layer's own strokes and
  // for migrating a legacy bare-array value, below): an unknown colour or a non-finite point never
  // throws -- each bad stroke or point is dropped and parsing continues with whatever is left. A
  // stroke left with zero points is dropped entirely.
  //
  // Stroke id (plan Stage 1, [[RC-5]]): a missing, non-string, empty, or duplicate id is backfilled
  // with a freshly minted one rather than dropping the stroke -- a value written before this stage
  // (or any other malformed source) must not lose strokes just for lacking an id, and mission mode
  // needs every stroke to have exactly one id, never two sharing one.
  function parseStrokeList(data) {
    if (!Array.isArray(data)) {
      return [];
    }
    var result = [];
    var usedIds = [];
    for (var i = 0; i < data.length; i++) {
      var stroke = data[i];
      if (!stroke || typeof stroke !== "object") {
        continue;
      }
      var eraser = stroke.color === ERASER;
      if (!(isAllowedColor(stroke.color) || (eraser && isSaneEraserWidth(stroke.widthPx)))) {
        continue;
      }
      if (!Array.isArray(stroke.points)) {
        continue;
      }
      var points = [];
      for (var j = 0; j < stroke.points.length; j++) {
        if (isFinitePoint(stroke.points[j])) {
          points.push([stroke.points[j][0], stroke.points[j][1]]);
        }
      }
      if (points.length > 0) {
        var id;
        if (typeof stroke.id === "string" && stroke.id !== "" && usedIds.indexOf(stroke.id) === -1) {
          id = stroke.id;
          usedIds.push(id);
        } else {
          id = mintStrokeId(usedIds);
        }
        var parsed = { id: id, color: stroke.color, points: points };
        if (eraser) {
          parsed.widthPx = stroke.widthPx;
        }
        result.push(parsed);
      }
    }
    return result;
  }

  function serializeStore(store) {
    return JSON.stringify(store);
  }

  // Parses a persisted value back into a store, defensively (standalone mode's localStorage, or a
  // mission's server-held document, [[RC-5]]): absent, malformed JSON, the wrong shape, an unknown
  // layer id, or a non-finite point never throws -- each bad layer/stroke/point is dropped and
  // parsing continues with whatever is left; a value that ends up with no layers at all falls
  // back to a fresh store (createStore), never an empty layer list.
  //
  // Migration: a value that parses as a bare array is the *pre-layers* format (one flat stroke
  // list) -- it is wrapped into one default layer, "Layer 1", id L1, the same shape createStore
  // would build fresh, so a session recorded before U24 is never silently dropped.
  function parseStore(json) {
    var data;
    try {
      data = JSON.parse(json);
    } catch (e) {
      return createStore();
    }
    if (Array.isArray(data)) {
      var layer = makeLayer(FIRST_LAYER_ID, "Layer 1");
      layer.strokes = parseStrokeList(data);
      return { layers: [layer], activeLayerId: layer.id, hqSeen: [] };
    }
    if (!data || typeof data !== "object" || !Array.isArray(data.layers)) {
      return createStore();
    }
    var layers = [];
    for (var i = 0; i < data.layers.length; i++) {
      var raw = data.layers[i];
      if (!raw || typeof raw !== "object" || typeof raw.id !== "string" || raw.id === "") {
        continue;
      }
      layers.push({
        id: raw.id,
        name: typeof raw.name === "string" && raw.name !== "" ? raw.name : raw.id,
        visible: raw.visible !== false,
        strokes: parseStrokeList(raw.strokes),
        hq: parseHqField(raw.hq)
      });
    }
    if (layers.length === 0) {
      return createStore();
    }
    var activeLayerId = layers.some(function (l) {
      return l.id === data.activeLayerId;
    })
      ? data.activeLayerId
      : layers[0].id;
    var hqSeen = Array.isArray(data.hqSeen)
      ? data.hqSeen.filter(function (id) { return typeof id === "string" && id !== ""; })
      : [];
    return { layers: layers, activeLayerId: activeLayerId, hqSeen: hqSeen };
  }

  // --- Kneeboard sync (plan Stage 3, [[RC-5]]): mission-mode ops ---------------------------------
  // Mirrors `mission_layers.py`'s own op vocabulary (add_layer/delete_layer/rename_layer/
  // move_layer/set_layer_visible/add_stroke/delete_stroke) field-for-field, so the exact op object
  // this device sends over the wire is also how it is applied locally: once for the optimistic
  // apply at the moment of the user's own action, and again (the main-loop amendment, 2026-12-15)
  // to replay a not-yet-confirmed op on top of a newer snapshot, so this device's own pending edit
  // is never made to vanish by a poll that raced ahead of the POST response confirming it.
  // Returns true on success, false on a malformed or conflicting op (sane values: never throws).
  function findLayerById(store, layerId) {
    for (var i = 0; i < store.layers.length; i++) {
      if (store.layers[i].id === layerId) {
        return store.layers[i];
      }
    }
    return null;
  }

  function applyAddLayerOp(store, op) {
    if (typeof op.layerId !== "string" || op.layerId === "" || findLayerById(store, op.layerId)) {
      return false;
    }
    store.layers.push(makeLayer(op.layerId, typeof op.name === "string" ? op.name : op.layerId));
    return true;
  }

  function applyAddStrokeOp(store, op) {
    var layer = findLayerById(store, op.layerId);
    if (!layer || typeof op.strokeId !== "string" || op.strokeId === "") {
      return false;
    }
    var eraser = op.color === ERASER;
    if (!(isAllowedColor(op.color) || eraser)) {
      return false;
    }
    if (eraser && !isSaneEraserWidth(op.widthPx)) {
      return false;
    }
    if (!Array.isArray(op.points) || op.points.length === 0) {
      return false;
    }
    var points = [];
    for (var i = 0; i < op.points.length; i++) {
      if (!isFinitePoint(op.points[i])) {
        return false;
      }
      points.push([op.points[i][0], op.points[i][1]]);
    }
    if (layer.strokes.some(function (s) { return s.id === op.strokeId; })) {
      return false; // already applied (e.g. this op was already replayed once)
    }
    var stroke = { id: op.strokeId, color: op.color, points: points };
    if (eraser) {
      stroke.widthPx = op.widthPx;
    }
    layer.strokes.push(stroke);
    return true;
  }

  function applyOpLocally(store, op) {
    if (!store || !op || typeof op.op !== "string") {
      return false;
    }
    switch (op.op) {
      case "add_layer":
        return applyAddLayerOp(store, op);
      case "delete_layer":
        return deleteLayer(store, op.layerId);
      case "rename_layer":
        return renameLayer(store, op.layerId, op.name);
      case "move_layer":
        return moveLayer(store, op.layerId, op.toIndex);
      case "set_layer_visible":
        return typeof op.visible === "boolean" ? setLayerVisible(store, op.layerId, op.visible) : false;
      case "add_stroke":
        return applyAddStrokeOp(store, op);
      case "delete_stroke":
        return deleteStroke(store, op.layerId, op.strokeId);
      default:
        return false;
    }
  }

  // Replaces `store`'s player-drawn layers with the server's whole-document snapshot ("reads are
  // a whole-document snapshot", plan Stage 2 Decisions) -- keeping every HQ-sheet layer currently
  // merged into this tab (`layer.hq !== null`) untouched: an HQ layer is never part of this
  // document (`mission_layers.py`'s own `Layer` has no `hq` field -- a merge is client-local,
  // hq-sheets.js's own mechanism, untouched by this sync), so replacing only the non-HQ layers is
  // what "replace the live store wholesale" has to mean for a tab that has one merged in. HQ
  // layers are kept at the bottom of paint order, the same convention mergeSheets itself uses.
  // `activeLayerId`/`hqSeen` (per-device, never on the wire, plan Decisions) are left exactly as
  // they were, except activeLayerId falls back to the top layer if the one it named no longer
  // exists. Malformed input (no `layers` array) is a no-op, not a throw.
  //
  // Known narrow limitation, accepted rather than solved (no merge machinery is this sync's own
  // premise, plan Decisions: "last-writer-wins... sequential use in practice"): an HQ layer's id
  // and a same-numbered ops layer independently minted by a *different* device could collide,
  // since each device's own nextLayerId only sees its own store. Two devices editing the same
  // mission at once is already the edge this project licenses rather than arbitrates.
  // A tiny FIFO promise queue: `enqueue(task)` never *starts* `task` until every previously
  // enqueued task's own promise has settled (resolved or rejected) -- a later task's fetch is
  // never even issued while an earlier one is still in flight. Used by sendMissionOps
  // (createController, DOM-gated below) to keep a device's own ops batches arriving at the
  // server in the order they were sent (Reviewer required fix, RC-5 review round 1): the server
  // applies and persists each ops batch synchronously before responding
  // (server.py's `_handle_post_mission_ops`), so waiting for one response before sending the next
  // is enough to guarantee *arrival* order, not merely send order -- closing the race where an
  // undo immediately followed by a redraw that reuses the freed id could otherwise have the add
  // land at the server before the delete. A rejecting task never stalls or is skipped for the
  // next one: the queue's own chain always continues regardless of outcome, and each task is
  // responsible for handling its own failure (sendMissionOps's `.catch` below does). Exposed on
  // `core` so the ordering guarantee itself is testable without fetch/DOM.
  function makeSequentialQueue() {
    var tail = Promise.resolve();
    function enqueue(task) {
      var result = tail.then(task);
      tail = result.then(
        function () {},
        function () {}
      );
      return result;
    }
    return enqueue;
  }

  // Bounds one `fetchImpl(url, options)` call's lifetime to `timeoutMs`: if nothing has settled
  // it by then, the returned promise rejects (abort()-ing the request via AbortController, best
  // effort for a real fetch) instead of staying open forever. Required fix, RC-5 review round 2:
  // once makeSequentialQueue (above) made every later batch from a device wait on the current
  // one's own fetch, an unbounded fetch became an unbounded head-of-line block -- a hung request
  // (no response, no error) stalled every subsequent edit, not just the one in flight. `fetchImpl`
  // is injected (sendMissionOps below passes the real `fetch`) so this is testable with a
  // never-resolving fake and a short timeout, without DOM or a real network. `AbortController` is
  // used when available (every real runtime this ships to has it; its absence just means a timed-
  // out request is not actively cancelled, not that the timeout stops working).
  function fetchWithTimeout(fetchImpl, url, options, timeoutMs) {
    var controller = typeof AbortController !== "undefined" ? new AbortController() : null;
    var opts = {};
    var source = options || {};
    for (var key in source) {
      if (Object.prototype.hasOwnProperty.call(source, key)) {
        opts[key] = source[key];
      }
    }
    if (controller) {
      opts.signal = controller.signal;
    }
    return new Promise(function (resolve, reject) {
      var timedOut = false;
      var timer = setTimeout(function () {
        timedOut = true;
        if (controller) {
          controller.abort();
        }
        reject(new Error("fetchWithTimeout: no response within " + timeoutMs + "ms"));
      }, timeoutMs);
      fetchImpl(url, opts).then(
        function (resp) {
          clearTimeout(timer);
          if (!timedOut) {
            resolve(resp);
          }
        },
        function (err) {
          clearTimeout(timer);
          if (!timedOut) {
            reject(err);
          }
        }
      );
    });
  }

  // A few seconds is ample for a small JSON ops batch on a LAN -- matching RC-B9's own
  // recommended fix for the server's read timeout (raster-chart-viewer/ROADMAP/RC-B9.md,
  // "a few seconds is ample for every route here"), stated here as a first cut since RC-B9 itself
  // is not yet implemented server-side. Outside body-layer there is no tuning-constant loader
  // (root CLAUDE.md, "Behaviour-affecting constants"); this is a plain literal with its source
  // named, and would want that mechanism if raster-chart-viewer grows one.
  var MISSION_OPS_FETCH_TIMEOUT_MS = 5000;

  // Pure core of onMissionSnapshot (createController, DOM-gated below): decides what to do with
  // an incoming poll snapshot, given this device's last-known revision and whether a stroke/
  // eraser gesture is currently in progress -- the two main-loop amendment rules, 2026-12-15, as
  // a decision table rather than inline branching, so each is testable without fetch/DOM:
  //   "ignore"       -- malformed, or doc.revision < lastRevision (sane values: never regress)
  //   "revisionOnly" -- valid, but doc.layers is absent (unchanged since last poll) -- advance
  //                     the revision only, nothing to apply
  //   "defer"        -- valid, but a gesture is in progress -- "a poll must not replace the live
  //                     store mid-stroke", apply once the gesture ends
  //   "apply"        -- safe to apply now
  function decideMissionSnapshotAction(doc, lastRevision, strokeInProgress) {
    if (!doc || !isFiniteNumber(doc.revision) || doc.revision < lastRevision) {
      return "ignore";
    }
    if (!Array.isArray(doc.layers)) {
      return "revisionOnly";
    }
    if (strokeInProgress) {
      return "defer";
    }
    return "apply";
  }

  // Pure core of applyMissionSnapshotNow (createController, DOM-gated below): replaces `store`'s
  // player-drawn layers from `doc` (applyMissionSnapshot), then replays every batch in
  // `pendingBatches` (send order) on top, so a pending op this device sent but not yet reflected
  // in `doc` is never made to vanish -- the main-loop amendment, 2026-12-15: "a poll must not
  // undo this device's own just-sent edit". Exposed on `core` so the pending-replay order is
  // testable without fetch/DOM/redraw.
  function applyMissionSnapshotAndReplay(store, doc, pendingBatches) {
    applyMissionSnapshot(store, doc);
    (pendingBatches || []).forEach(function (batch) {
      (batch.ops || []).forEach(function (op) {
        applyOpLocally(store, op);
      });
    });
  }

  function applyMissionSnapshot(store, document) {
    if (!store || !document || !Array.isArray(document.layers)) {
      return false;
    }
    var hqLayers = store.layers.filter(function (layer) {
      return layer.hq !== null;
    });
    var freshLayers = [];
    for (var i = 0; i < document.layers.length; i++) {
      var raw = document.layers[i];
      if (!raw || typeof raw !== "object" || typeof raw.id !== "string" || raw.id === "") {
        continue;
      }
      freshLayers.push({
        id: raw.id,
        name: typeof raw.name === "string" && raw.name !== "" ? raw.name : raw.id,
        visible: raw.visible !== false,
        strokes: parseStrokeList(raw.strokes),
        hq: null
      });
    }
    store.layers = hqLayers.concat(freshLayers);
    if (store.layers.length === 0) {
      var layer = makeLayer(FIRST_LAYER_ID, "Layer 1");
      store.layers.push(layer);
      store.activeLayerId = layer.id;
      return true;
    }
    if (!store.layers.some(function (l) { return l.id === store.activeLayerId; })) {
      activateTopVisible(store);
    }
    return true;
  }

  // U33 (user, 2026-12-09: "keypress: '1' -> select red pen, '2' -> select blue pen, '3' ->
  // select black pen -- into config file"): tools-config.json's optional `keys` object maps a pen
  // colour to the one key that selects it. Left out, these defaults apply.
  // The eraser (E3, user: "key '0' for eraser") is configured the same way.
  var DEFAULT_COLOR_KEYS = { red: "1", blue: "2", black: "3", eraser: "0" };
  var KEYED_MODES = ALLOWED_COLORS.concat([ERASER]);

  // The key -> colour map to use from a parsed tools-config.json object. Returns {map, error}:
  // `map` is keyed by the lower-cased key. Valid means `keys` is an object whose entries name only
  // pen colours, each a single printable character other than Space (which pans), no two colours
  // on the same key. A colour left out has no key. Invalid -> the defaults, with `error` saying
  // why, for the page to log (the same fallback posture as the ruler and harppi specs).
  function colorKeysFromConfig(config) {
    function toMap(keys) {
      var map = {};
      Object.keys(keys).forEach(function (color) {
        map[keys[color].toLowerCase()] = color;
      });
      return map;
    }
    function fallback(error) {
      return { map: toMap(DEFAULT_COLOR_KEYS), error: error };
    }
    if (!config || typeof config !== "object" || config.keys === undefined) {
      return { map: toMap(DEFAULT_COLOR_KEYS), error: null };
    }
    var keys = config.keys;
    if (!keys || typeof keys !== "object" || Array.isArray(keys)) {
      return fallback("keys must be an object");
    }
    var seen = {};
    var names = Object.keys(keys);
    for (var i = 0; i < names.length; i++) {
      var color = names[i];
      var key = keys[color];
      if (KEYED_MODES.indexOf(color) === -1) {
        return fallback("keys: unknown pen '" + color + "' (use " + KEYED_MODES.join(", ") + ")");
      }
      if (typeof key !== "string" || key.length !== 1 || key === " ") {
        return fallback("keys." + color + " must be a single character other than space");
      }
      var lower = key.toLowerCase();
      if (seen[lower]) {
        return fallback("keys: '" + key + "' is given to both " + seen[lower] + " and " + color);
      }
      seen[lower] = color;
    }
    return { map: toMap(keys), error: null };
  }

  var core = {
    ALLOWED_COLORS: ALLOWED_COLORS,
    ERASER: ERASER,
    CHART_PX_PER_KM: CHART_PX_PER_KM,
    eraserWidthFromConfig: eraserWidthFromConfig,
    DEFAULT_ROLL_SECONDS: DEFAULT_ROLL_SECONDS,
    rollSecondsFromConfig: rollSecondsFromConfig,
    rollCoverage: rollCoverage,
    DEFAULT_FILM_OPACITY: DEFAULT_FILM_OPACITY,
    filmOpacityFromConfig: filmOpacityFromConfig,
    DEFAULT_COLOR_KEYS: DEFAULT_COLOR_KEYS,
    colorKeysFromConfig: colorKeysFromConfig,
    MARKER_WIDTH_CHART_PX: MARKER_WIDTH_CHART_PX,
    MIN_SCREEN_WIDTH_PX: MIN_SCREEN_WIDTH_PX,
    POINT_THIN_SCREEN_PX: POINT_THIN_SCREEN_PX,
    isFinitePoint: isFinitePoint,
    createStore: createStore,
    makeLayer: makeLayer,
    nextLayerId: nextLayerId,
    parseHqMarks: parseHqMarks,
    parseHqField: parseHqField,
    paintHqMarks: paintHqMarks,
    activeLayer: activeLayer,
    addLayer: addLayer,
    deleteLayer: deleteLayer,
    activateTopVisible: activateTopVisible,
    moveLayer: moveLayer,
    renameLayer: renameLayer,
    LAYER_NAME_MAX: LAYER_NAME_MAX,
    selectLayer: selectLayer,
    setLayerVisible: setLayerVisible,
    listLayers: listLayers,
    beginStroke: beginStroke,
    appendPoint: appendPoint,
    undoStroke: undoStroke,
    cancelStroke: cancelStroke,
    clearStrokes: clearStrokes,
    screenLineWidth: screenLineWidth,
    serializeStore: serializeStore,
    parseStore: parseStore,
    deleteStroke: deleteStroke,
    applyOpLocally: applyOpLocally,
    applyMissionSnapshot: applyMissionSnapshot,
    applyMissionSnapshotAndReplay: applyMissionSnapshotAndReplay,
    decideMissionSnapshotAction: decideMissionSnapshotAction,
    makeSequentialQueue: makeSequentialQueue,
    fetchWithTimeout: fetchWithTimeout,
    projectPointOnSegment: projectPointOnSegment,
    distanceBetweenPoints: distanceBetweenPoints,
    snapStateFromCandidate: snapStateFromCandidate,
    advanceSnap: advanceSnap,
    setSnappedEndpoint: setSnappedEndpoint
  };

  // DOM/OpenSeadragon wiring. Guarded so this file loads cleanly under `node --test` (no
  // `document`/`window`) as well as in the browser -- only the pure functions above are reachable
  // from Node.
  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // Wires draw mode, the toolbar, the overlay canvas and sessionStorage persistence onto an
    // already-constructed OpenSeadragon viewer. `options`:
    //   viewer           -- the OpenSeadragon.Viewer instance.
    //   viewerElement     -- the element OpenSeadragon was given as `id`/`element`.
    //   toolbarContainer -- an empty element this populates with the colour/hand/undo/clear
    //                       buttons.
    //   canvas           -- the <canvas> overlay, already positioned over viewerElement by CSS.
    //   onModeChange     -- optional `(mode) => void`, called whenever a colour or hand mode is
    //                       selected (harppi H22: its pen shows the selected colour at once).
    //   findNearestSnapEdge -- optional: chart-tools.js's own `(chartPoint) => candidate | null`
    //                       (RC-3 next stage, snap-spec.md S2). Omitted entirely, every stroke is
    //                       freehand, exactly as before this stage.
    // Returns a controller with `onTierOpened(terrainKey, tier)`, for the caller to invoke on
    // every terrain/tier switch, plus `isMarkerActive()`/`selectedMarkerColor()` (read-only
    // queries used by chart-tools.js's own priority check and by harppi.js's own marker tip) and
    // `beginExternalStroke`/`extendExternalStroke`/`endExternalStroke` (the harppi's narrow
    // interface onto a stroke driven by its own marker-end drag rather than a raw pointer, see
    // each one's own comment below).
    core.createController = function (options) {
      var viewer = options.viewer;
      var viewerElement = options.viewerElement;
      var toolbarContainer = options.toolbarContainer;
      var penContainer = options.penContainer || null; // T13
      // T14 (user, 2026-12-09: "eraser and hand between pens and ruler"): where the Hand and
      // Eraser buttons go, if not the toolbar.
      var modeContainer = options.modeContainer || null;
      var canvas = options.canvas;
      var ctx = canvas.getContext("2d");
      // T29 (user, 2026-12-10: "draw cursor hand on top of harppi"): the pen, eraser or hand at
      // the pointer is drawn on its own canvas above the tools' canvas when the page gives one,
      // so no ruler, harppi or rose covers it.
      var pointerCanvas = options.pointerCanvas || null;
      var pointerCtx = pointerCanvas ? pointerCanvas.getContext("2d") : null;

      function clearPointerCanvas() {
        if (pointerCanvas) {
          pointerCtx.setTransform(1, 0, 0, 1, 0, 0);
          pointerCtx.clearRect(0, 0, pointerCanvas.width, pointerCanvas.height);
        }
      }

      // L9: layers rolling on or off: {layerId: {direction, start (ms), layer}}. `layer` is the
      // layer itself, so one that was just deleted can still roll off.
      var rolls = {};
      var rollSeconds = DEFAULT_ROLL_SECONDS;
      var rollFrame = null;
      var filmOpacity = DEFAULT_FILM_OPACITY; // L10
      var SHEET_SHADOW_PX = 10; // L17: the soft shadow beyond a sliding sheet's edge

      function startRoll(layer, direction) {
        if (!(rollSeconds > 0) || !layer) {
          return;
        }
        var now = performance.now();
        var prev = rolls[layer.id];
        var start = now;
        if (prev) {
          // Reversing mid-roll: start from the coverage it has now, not from the end.
          var c = rollCoverage(prev.direction, (now - prev.start) / 1000, rollSeconds);
          var target = direction === "on" ? c : 1 - c;
          start = now - findRollTime(target) * 1000;
        }
        rolls[layer.id] = { direction: direction, start: start, layer: layer };
        scheduleRollFrame();
      }

      // The time into a roll at which an "on" roll covers `coverage` (inverse of the easing).
      function findRollTime(coverage) {
        var lo = 0;
        var hi = rollSeconds;
        for (var i = 0; i < 20; i++) {
          var mid = (lo + hi) / 2;
          if (rollCoverage("on", mid, rollSeconds) < coverage) {
            lo = mid;
          } else {
            hi = mid;
          }
        }
        return lo;
      }

      function scheduleRollFrame() {
        if (rollFrame === null) {
          rollFrame = window.requestAnimationFrame(function () {
            rollFrame = null;
            redraw();
          });
        }
      }

      // Current coverage of a rolling layer, or null when it is not rolling. Drops finished rolls.
      function rollCoverageNow(layerId, now) {
        var r = rolls[layerId];
        if (!r) {
          return null;
        }
        var t = (now - r.start) / 1000;
        if (t >= rollSeconds) {
          delete rolls[layerId];
          return null;
        }
        return rollCoverage(r.direction, t, rollSeconds);
      }

      // The rolled tube at `x` (CSS px) down the whole overlay, with the film's faint tint
      // trailing to its left.
      // L15 (user, 2026-12-10: "the layer film. Add faint weathering effect. 70's soviet plastic
      // feel."): the film is old acetate, faintly yellowed.
      // L16 (user, 2026-12-10: "change the layer weathering effect. current causes moire, remove
      // current. light random scrathes instead."): no repeating texture -- each layer's sheet
      // has its own scattered light scratches, seeded from the layer id and placed in chart
      // px, so they lie on the map and pan/zoom with it, drawn as thin hairlines (a fixed screen
      // width) so nothing aliases into moire at any zoom.
      var FILM_RGB = "232, 226, 196";
      // Scratches come in size levels (lengths 2^L km). Each level is a grid of cells, each cell
      // holding one scratch made from a hash of (layer, level, cell), so any part of the sheet
      // can be drawn without storing anything. Only the levels whose scratches are near
      // FILM_SCRATCH_SCREEN_PX long at the current zoom are drawn, faded in and out, so a view
      // shows about the same number of similar-looking scratches at any zoom while each one
      // stays fixed to the map.
      var FILM_SCRATCH_LEVELS = [-4, -3, -2, -1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9];
      var FILM_SCRATCH_SCREEN_PX = 90;
      var FILM_SCRATCH_CELL_PER_LENGTH = 3;
      var FILM_SCRATCH_ALPHA_PER_OPACITY = 6;
      var FILM_SCRATCH_MAX_CELLS = 400; // per level per frame (sane values)

      function hash32(a, b, c, d) {
        var h = 2166136261;
        [a, b, c, d].forEach(function (v) {
          h = Math.imul(h ^ (v | 0), 16777619) >>> 0;
          h = Math.imul(h ^ (h >>> 13), 2246822519) >>> 0;
        });
        return h;
      }

      function layerSeed(layerId) {
        var h = 0;
        for (var i = 0; i < layerId.length; i++) {
          h = (Math.imul(h, 31) + layerId.charCodeAt(i)) >>> 0;
        }
        return h;
      }

      function drawFilmWear(layer) {
        if (!(filmOpacity > 0) || !viewer.viewport) {
          return;
        }
        var o = toScreen([0, 0]);
        var k = computeScale(); // screen px per chart px; the viewport never rotates (U12)
        if (!isFiniteNumber(o[0]) || !isFiniteNumber(o[1]) || !isFiniteNumber(k) || k <= 0) {
          return;
        }
        var dpr = window.devicePixelRatio || 1;
        var viewW = canvas.width / dpr;
        var viewH = canvas.height / dpr;
        var seed = layerSeed(layer.id);
        var family = ((seed % 1000) / 1000) * Math.PI; // the way most scratches run on this sheet
        var baseAlpha = Math.min(0.7, filmOpacity * FILM_SCRATCH_ALPHA_PER_OPACITY);
        ctx.save();
        ctx.lineWidth = 0.8;
        ctx.lineCap = "round";
        FILM_SCRATCH_LEVELS.forEach(function (level) {
          var lenChart = Math.pow(2, level) * CHART_PX_PER_KM;
          var lenScreen = lenChart * k;
          var weight = 1 - Math.abs(Math.log(lenScreen / FILM_SCRATCH_SCREEN_PX) / Math.LN2) / 1.5;
          if (!(weight > 0)) {
            return;
          }
          var cell = lenChart * FILM_SCRATCH_CELL_PER_LENGTH;
          // Visible cells, one cell of margin for scratches reaching in from outside.
          var i0 = Math.floor(-o[0] / k / cell) - 1;
          var i1 = Math.floor((viewW - o[0]) / k / cell) + 1;
          var j0 = Math.floor(-o[1] / k / cell) - 1;
          var j1 = Math.floor((viewH - o[1]) / k / cell) + 1;
          if ((i1 - i0 + 1) * (j1 - j0 + 1) > FILM_SCRATCH_MAX_CELLS) {
            return;
          }
          for (var i = i0; i <= i1; i++) {
            for (var j = j0; j <= j1; j++) {
              var h = hash32(seed, level + 100, i, j);
              function rnd() {
                h = (Math.imul(h, 1664525) + 1013904223) >>> 0;
                return h / 4294967296;
              }
              var x = (i + rnd()) * cell;
              var y = (j + rnd()) * cell;
              var len = lenChart * (0.5 + rnd());
              var ang = family + (rnd() < 0.7 ? (rnd() - 0.5) * 0.7 : (rnd() - 0.5) * Math.PI);
              var bend = (rnd() - 0.5) * len * 0.15;
              var ex = x + Math.cos(ang) * len;
              var ey = y + Math.sin(ang) * len;
              var mx = (x + ex) / 2 - Math.sin(ang) * bend;
              var my = (y + ey) / 2 + Math.cos(ang) * bend;
              var a = baseAlpha * weight * (0.4 + rnd() * 0.6);
              ctx.strokeStyle = "rgba(255, 253, 242, " + a.toFixed(3) + ")";
              ctx.beginPath();
              ctx.moveTo(o[0] + x * k, o[1] + y * k);
              ctx.quadraticCurveTo(o[0] + mx * k, o[1] + my * k, o[0] + ex * k, o[1] + ey * k);
              ctx.stroke();
            }
          }
        });
        ctx.restore();
      }

      // L17: the leading edge of a sliding sheet at `x` -- a thin bright film edge and a soft
      // shadow it casts on the map just beyond it.
      var SHEET_TILT_MAX_DEG = 7; // L18: the turn when the sheet is all but off
      var SHEET_TILT_EXPONENT = 2; // the turn grows late, "nearing off edge"
      var SHEET_DROP_FRACTION = 0.06; // and the sheet drops this share of the view height
      function drawSheetEdge(x, heightPx) {
        var shadow = ctx.createLinearGradient(x, 0, x + SHEET_SHADOW_PX, 0);
        shadow.addColorStop(0, "rgba(20, 15, 5, 0.22)");
        shadow.addColorStop(1, "rgba(20, 15, 5, 0)");
        ctx.fillStyle = shadow;
        ctx.fillRect(x, 0, SHEET_SHADOW_PX, heightPx);
        ctx.fillStyle = "rgba(255, 252, 235, 0.55)";
        ctx.fillRect(x - 1, 0, 1.5, heightPx);
      }

      var state = {
        enabled: false,
        mode: "hand", // "hand" | one of ALLOWED_COLORS | ERASER
        eraserWidthPx: DEFAULT_ERASER_WIDTH_KM * CHART_PX_PER_KM, // E4; replaced by setConfig
        // E5: the pointer's position over the chart (CSS px, relative to viewerElement) for the
        // dashed eraser outline, or null when it is off the chart.
        hoverPoint: null,
        // E6: Shift is held. With a pen selected, the eraser is what acts (effectiveMode).
        shiftHeld: false,
        rightErase: null, // U47: the pointerId of a right-button eraser drag in progress
        // Tool cursor P4: a press at the pointer would grab a ruler/harppi/rose, so neither the
        // pen nor the eraser is shown there.
        hoverOverTool: false,
        // The open stroke is the harppi's (beginExternalStroke): the harppi shows its own pen, so
        // no pointer tool is drawn, and Shift never turns it into the eraser (H25).
        externalStroke: false,
        spaceHeld: false,
        terrainKey: null,
        store: createStore(),
        activeStroke: null,
        lastScreenPoint: null,
        // RC-3 next stage (snap-spec.md): the current stroke's own snap state ({snapped: false}
        // when not snapping, or {snapped: true, edge, leaveDistancePx} -- see advanceSnap above).
        // Reset on every press and whenever the active stroke is dropped.
        snap: { snapped: false },
        // Touch pointers currently down on the viewer, by pointerId, and whether the current
        // gesture has ever had two or more of them. A gesture that has is a pan/zoom, never a
        // drawing (user, 2026-12-08: "two finger tap, for zoom and pan, also leaves a drawing
        // dot -> should not").
        touchIds: {},
        multiTouch: false,
        // Kneeboard sync (plan Stage 3, [[RC-5]]): `options.missionKey`, or null in standalone
        // mode (unchanged localStorage behaviour below) -- read once at construction, never
        // re-read (plan Decisions: "?mission= read once"). `missionRevision` is this device's
        // own last-known server revision; `missionPending` holds every ops batch POSTed but not
        // yet confirmed (replayed on top of a snapshot that predates it, the main-loop amendment);
        // `missionDeferredSnapshot` holds a poll snapshot that arrived mid-stroke, applied once
        // the gesture ends (the same amendment's other half).
        missionKey: typeof options.missionKey === "string" && options.missionKey !== "" ? options.missionKey : null,
        missionRevision: 0,
        missionPending: [],
        missionDeferredSnapshot: null
      };

      // Click-to-zoom must be off while a marker is selected (U2), else a tap both places a mark
      // and zooms in. Restored to whatever it was (OpenSeadragon's own default is true) on
      // leaving draw mode, rather than hard-coding true back.
      //
      // Flick must be off too, for every pointer type: OpenSeadragon runs its flick (momentum pan)
      // on canvas-drag-end, separately from the drag itself, so cancelling the drag does not stop
      // it. Touch has it on by default, so a fast or long stroke on a tablet flung the map (user,
      // 2026-12-08: "drawing a long line *also pans the map* -> drawing must not pan map").
      // Pen gets the same treatment as mouse and touch, since a stylus draws too.
      //
      // Double-tap zoom as well: touch has it on by default, and it runs on its own
      // canvas-double-click event, so two quick marks on a tablet would also zoom the view.
      // Pinch still zooms in draw mode.
      var DRAW_MODE_OFF = ["clickToZoom", "dblClickToZoom", "flickEnabled"];
      var gestureSettingsSets = [
        viewer.gestureSettingsMouse,
        viewer.gestureSettingsTouch,
        viewer.gestureSettingsPen
      ];
      var originalGestureSettings = gestureSettingsSets.map(function (settings) {
        var saved = {};
        DRAW_MODE_OFF.forEach(function (name) {
          saved[name] = settings[name];
        });
        return saved;
      });

      function applyDrawModeGestures(drawing) {
        gestureSettingsSets.forEach(function (settings, i) {
          DRAW_MODE_OFF.forEach(function (name) {
            settings[name] = drawing ? false : originalGestureSettings[i][name];
          });
        });
      }

      function storageKey(terrainKey) {
        return "petrobrain-rc2-drawing:" + terrainKey;
      }

      // Standalone mode's persistence (plan Stage 1, [[RC-5]]): `localStorage`, not
      // `sessionStorage` -- a drawing survives closing the tab/browser, not only a reload within
      // the same session, same key scheme as before. Unused in mission mode (bootstrapMission/
      // the ops POSTs below are that store's persistence instead; loadStrokes/saveStrokes are
      // never called at all once state.missionKey is set, see onTierOpened).
      function loadStrokes(terrainKey) {
        var raw = null;
        try {
          raw = window.localStorage.getItem(storageKey(terrainKey));
        } catch (e) {
          raw = null;
        }
        state.store = raw ? parseStore(raw) : createStore();
        activateTopVisible(state.store); // L4
      }

      function saveStrokes() {
        if (!state.terrainKey || state.missionKey) {
          return;
        }
        try {
          window.localStorage.setItem(storageKey(state.terrainKey), serializeStore(state.store));
        } catch (e) {
          // localStorage unavailable (disabled) or full: strokes stay in memory for this tab
          // only, which is a quiet degradation of U4, not a thrown error.
        }
      }

      // --- Kneeboard sync (plan Stage 3, [[RC-5]]): mission mode -------------------------------
      // First cut, by eye, same reasoning as hq-sheets.js's own POLL_INTERVAL_MS: a chart mark is
      // not time-critical the way a pointer gesture is. Plain literal (this subproject has no
      // tuning mechanism, root CLAUDE.md "Behaviour-affecting constants"); plan Stage 3: "every
      // ~1.5s".
      var MISSION_POLL_INTERVAL_MS = 1500;

      function missionLayersUrl(since) {
        return (
          (options.apiBaseUrl || "") +
          "/api/v1/missions/" +
          encodeURIComponent(state.missionKey) +
          "/layers?since=" +
          encodeURIComponent(String(since))
        );
      }

      function missionOpsUrl() {
        return (options.apiBaseUrl || "") + "/api/v1/missions/" + encodeURIComponent(state.missionKey) + "/ops";
      }

      // Required fix, RC-5 review round 1: every one of this device's own batches goes through
      // the same sequential queue (makeSequentialQueue, pure core above), so a batch's own fetch
      // is never even sent until the previous one has a response -- closing the race where an
      // undo (`delete_stroke` on the highest-numbered, about-to-be-reused id) and an immediate
      // redraw (`add_stroke` reusing that exact id) could otherwise arrive at the server out of
      // send order and have the add rejected with 422 for colliding with the not-yet-deleted
      // original.
      var enqueueMissionOp = makeSequentialQueue();

      // Sends one ops batch, optimistically already applied to state.store by the caller. Kept in
      // state.missionPending for the whole round trip, so a poll snapshot that lands before the
      // response confirms it can still replay it on top (applyMissionSnapshotNow below) -- the
      // main-loop amendment, 2026-12-15: "a poll must not undo this device's own just-sent edit".
      // A failed POST (network error, a request that timed out per fetchWithTimeout below without
      // ever getting a response, or the server rejecting the batch -- e.g. a stale layer id after
      // another device deleted it) is simply dropped from pending, not retried or rolled back: the
      // next poll's snapshot reconciles this device's view with the server's either way (no merge
      // machinery, "sequential use in practice" licenses this, plan Decisions). A
      // console warning marks this -- the user's own stroke is not silently lost without a trace,
      // even though nothing in the UI itself surfaces it (required fix, RC-5 review round 1).
      function sendMissionOps(ops) {
        if (!state.missionKey || !ops || !ops.length) {
          return;
        }
        var batch = { ops: ops };
        state.missionPending.push(batch);
        function settle(revision) {
          var i = state.missionPending.indexOf(batch);
          if (i !== -1) {
            state.missionPending.splice(i, 1);
          }
          if (isFiniteNumber(revision) && revision > state.missionRevision) {
            state.missionRevision = revision;
          }
        }
        enqueueMissionOp(function () {
          return fetchWithTimeout(
            fetch,
            missionOpsUrl(),
            {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify(batch)
            },
            MISSION_OPS_FETCH_TIMEOUT_MS
          )
            .then(function (resp) {
              if (!resp.ok) {
                console.warn(
                  "sendMissionOps: batch rejected by the server (status " +
                    resp.status +
                    "); dropped, not retried -- the next poll reconciles this device's view"
                );
                return null;
              }
              return resp.json();
            })
            .then(function (result) {
              settle(result && result.revision);
            })
            .catch(function () {
              console.warn(
                "sendMissionOps: batch failed to reach the server (network error); dropped, " +
                  "not retried -- the next poll reconciles this device's view"
              );
              settle(null);
            });
        });
      }

      function strokeAddOp(layerId, stroke) {
        var op = { op: "add_stroke", layerId: layerId, strokeId: stroke.id, color: stroke.color, points: stroke.points };
        if (stroke.widthPx !== undefined) {
          op.widthPx = stroke.widthPx;
        }
        return op;
      }

      // Applies a snapshot that is known-safe to apply now (no stroke in progress): thin DOM/
      // state wrapper over applyMissionSnapshotAndReplay (pure core above), which does the actual
      // replace-then-replay so this device's own edit never visibly disappears because the
      // snapshot predates the server having processed it (the same amendment).
      function applyMissionSnapshotNow(doc) {
        applyMissionSnapshotAndReplay(state.store, doc, state.missionPending);
        state.missionRevision = doc.revision;
        redraw();
      }

      // Applies `state.missionDeferredSnapshot` (set by onMissionSnapshot below, while a stroke
      // was in progress) once it is safe to: called from onRelease/endExternalStroke right after
      // a gesture ends (the amendment's other half: "apply it after pointerup").
      function maybeApplyDeferredMissionSnapshot() {
        if (state.missionDeferredSnapshot && !state.activeStroke) {
          var doc = state.missionDeferredSnapshot;
          state.missionDeferredSnapshot = null;
          applyMissionSnapshotNow(doc);
        }
      }

      // Thin DOM/state wrapper over decideMissionSnapshotAction (pure core above), which holds
      // the actual branch logic so it is testable without fetch/DOM.
      function onMissionSnapshot(doc) {
        var action = decideMissionSnapshotAction(doc, state.missionRevision, Boolean(state.activeStroke));
        if (action === "ignore") {
          return;
        }
        if (action === "revisionOnly") {
          state.missionRevision = doc.revision;
          return;
        }
        if (action === "defer") {
          state.missionDeferredSnapshot = doc;
          return;
        }
        applyMissionSnapshotNow(doc);
      }

      function pollMission() {
        if (!state.missionKey) {
          return;
        }
        fetch(missionLayersUrl(state.missionRevision))
          .then(function (resp) {
            return resp.ok ? resp.json() : null;
          })
          .then(function (doc) {
            if (doc) {
              onMissionSnapshot(doc);
            }
          })
          .catch(function () {
            // A LAN hiccup or a malformed response: try again next tick, same posture as
            // hq-sheets.js's own poll.
          });
      }

      // One-time bootstrap (plan Stage 3: "bootstrap mission mode via GET .../layers?since=0"):
      // `since=0` always returns the whole document on a device's first fetch -- either no store
      // exists yet server-side (a lazily-created store always answers with the fresh document
      // regardless of `since`) or one does, and its revision is always >= 1 by the time it exists
      // (`apply_ops` increments before ever registering the store), so `since=0` can never match
      // it. Starts the poll loop either way, so a bootstrap that raced a LAN hiccup still recovers
      // on the next tick.
      function bootstrapMission() {
        if (!state.missionKey) {
          return;
        }
        fetch(missionLayersUrl(0))
          .then(function (resp) {
            return resp.ok ? resp.json() : null;
          })
          .then(function (doc) {
            if (doc && Array.isArray(doc.layers)) {
              applyMissionSnapshot(state.store, doc);
              state.missionRevision = isFiniteNumber(doc.revision) ? doc.revision : 0;
              redraw();
            }
          })
          .catch(function () {
            // Try again implicitly: the poll loop below keeps re-fetching at since=0 until a
            // snapshot with layers actually lands (onMissionSnapshot only advances missionRevision
            // once a real document is seen).
          })
          .then(function () {
            window.setInterval(pollMission, MISSION_POLL_INTERVAL_MS);
          });
      }

      function resizeCanvas() {
        var rect = viewerElement.getBoundingClientRect();
        var dpr = window.devicePixelRatio || 1;
        var widthPx = Math.max(1, Math.round(rect.width * dpr));
        var heightPx = Math.max(1, Math.round(rect.height * dpr));
        if (canvas.width !== widthPx) {
          canvas.width = widthPx;
        }
        if (canvas.height !== heightPx) {
          canvas.height = heightPx;
        }
        canvas.style.width = rect.width + "px";
        canvas.style.height = rect.height + "px";
        return dpr;
      }

      function toScreen(point) {
        var p = viewer.viewport.imageToViewerElementCoordinates(
          new OpenSeadragon.Point(point[0], point[1])
        );
        return [p.x, p.y];
      }

      // Screen px per one chart px at the current zoom: the distance between two chart points one
      // pixel apart, once converted to the viewer element. Robust to rotation/flip, unlike reading
      // a zoom level directly.
      function computeScale() {
        var p0 = viewer.viewport.imageToViewerElementCoordinates(new OpenSeadragon.Point(0, 0));
        var p1 = viewer.viewport.imageToViewerElementCoordinates(new OpenSeadragon.Point(1, 0));
        var dx = p1.x - p0.x;
        var dy = p1.y - p0.y;
        return Math.sqrt(dx * dx + dy * dy);
      }

      // A second canvas, the overlay's size, for composing a layer that holds eraser strokes on
      // its own (E2): "destination-out" there clears only that layer's lines.
      var layerCanvas = document.createElement("canvas");
      var layerCtx = layerCanvas.getContext("2d");

      function drawStroke(ctx, widthPx, stroke) {
        if (stroke.points.length === 0) {
          return;
        }
        ctx.strokeStyle = stroke.color === ERASER ? "#000" : stroke.color;
        ctx.fillStyle = stroke.color === ERASER ? "#000" : stroke.color;
        ctx.lineWidth = widthPx;
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        if (stroke.points.length === 1) {
          // A tap with no drag: a dot, not an invisible zero-length stroke.
          var dot = toScreen(stroke.points[0]);
          ctx.beginPath();
          ctx.arc(dot[0], dot[1], widthPx / 2, 0, Math.PI * 2);
          ctx.fill();
          return;
        }
        ctx.beginPath();
        var first = toScreen(stroke.points[0]);
        ctx.moveTo(first[0], first[1]);
        for (var i = 1; i < stroke.points.length; i++) {
          var pt = toScreen(stroke.points[i]);
          ctx.lineTo(pt[0], pt[1]);
        }
        ctx.stroke();
      }

      // E5 (user, 2026-12-09: "draw black narrow circle outline for the affected area, make it
      // dashed line"): in eraser mode, a dashed circle at the pointer, the eraser's width across.
      var ERASER_OUTLINE_LINE_PX = 1;
      var ERASER_OUTLINE_DASH_PX = [4, 3];

      // E6 (user, 2026-12-09: "in pen tool mode, while shift is pressed -> eraser tool is
      // active"): the mode a press on the chart acts in -- the eraser while Shift is held with a pen.
      function effectiveMode() {
        return isAllowedColor(state.mode) && (state.shiftHeld || state.rightErase) ? ERASER : state.mode;
      }

      function setShiftHeld(held) {
        if (state.shiftHeld === held) {
          return;
        }
        state.shiftHeld = held;
        if (isAllowedColor(state.mode)) {
          setButtonStates();
          redraw();
        }
      }

      // Tool cursor (tool-cursor-spec.md P1-P4, user 2026-12-09: "take the pen that the harppi
      // -tool draws ... Tip of pen follows mouse cursor. Pen color = draw color. When eraser is
      // active, visualize an eraser respectively."). Fixed screen size, leaning up-right like a
      // pen in a right hand; the tip (or the eraser's working end) sits on the pointer.
      var POINTER_TOOL_DIR = { x: Math.SQRT1_2, y: -Math.SQRT1_2 };
      var PEN_LENGTH_PX = 64;
      var PEN_WIDTH_PX = 10;
      var ERASER_LENGTH_PX = 44;
      var ERASER_WIDTH_PX = 20;
      var OUTLINE = "rgba(30, 30, 30, 0.8)";

      // Shapes along a direction `dir` (a unit vector) from `tip`: the pointer tool leans
      // POINTER_TOOL_DIR, the toolbox pens (T13) lie flat.
      function along(tip, f, length, dir) {
        dir = dir || POINTER_TOOL_DIR;
        return { x: tip.x + dir.x * f * length, y: tip.y + dir.y * f * length };
      }

      // A quad from a to b, `wa` wide at a and `wb` at b (harppi.js's taperedQuad, for a known
      // direction).
      function quad(a, b, wa, wb, dir) {
        dir = dir || POINTER_TOOL_DIR;
        var nx = -dir.y;
        var ny = dir.x;
        return [
          { x: a.x + (nx * wa) / 2, y: a.y + (ny * wa) / 2 },
          { x: b.x + (nx * wb) / 2, y: b.y + (ny * wb) / 2 },
          { x: b.x - (nx * wb) / 2, y: b.y - (ny * wb) / 2 },
          { x: a.x - (nx * wa) / 2, y: a.y - (ny * wa) / 2 }
        ];
      }

      function fillQuad(pts, fill, stroke, c) {
        c = c || ctx;
        c.beginPath();
        c.moveTo(pts[0].x, pts[0].y);
        for (var i = 1; i < pts.length; i++) {
          c.lineTo(pts[i].x, pts[i].y);
        }
        c.closePath();
        c.fillStyle = fill;
        c.fill();
        if (stroke) {
          c.lineWidth = 1;
          c.strokeStyle = stroke;
          c.stroke();
        }
      }

      // P1: the harppi's pen -- a body in the drawing colour, a wooden cone, a coloured tip --
      // with a dark cap at the back. `c`, `L`, `W` and `dir` default to the pointer pen's.
      // T25 (user, 2026-12-10: "pens, eraser, trashcan - them too, same stylishing"): a used
      // Soviet hexagonal pencil -- lacquered body in the drawing colour with a facet highlight,
      // chipped and scratched; a hand-sharpened wooden cone; the cut end a darker band.
      function drawPenAt(tip, color, c, L, W, dir) {
        L = L || PEN_LENGTH_PX;
        W = W || PEN_WIDTH_PX;
        dir = dir || POINTER_TOOL_DIR;
        // U45 (user, 2026-12-10: the pen at the pointer -> "use the textures"): the harppi's pen
        // picture of that colour, tip on `tip`, running `L` along `dir`; the drawn pencil until it
        // has loaded.
        var picture = penPictures[color];
        if (picture && picture.width > 0) {
          var g = c || ctx;
          var thick = (L * picture.width) / picture.height;
          g.save();
          g.translate(tip.x, tip.y);
          g.rotate(Math.atan2(dir.y, dir.x) + Math.PI / 2); // the picture's top along `dir`
          g.drawImage(picture, -thick / 2, -L, thick, L);
          g.restore();
          return;
        }
        var coneStart = along(tip, 0.22, L, dir);
        var bodyEnd = along(tip, 0.93, L, dir);
        var end = along(tip, 1, L, dir);
        fillQuad(quad(coneStart, end, W, W, dir), color, OUTLINE, c);
        fillQuad(quad(coneStart, end, W, W, dir), PENCIL_AGEING, null, c); // yellowed lacquer
        wearOn(c, "plastic", coneStart, dir, L, 1);
        // Facets: a light band along the middle, a shaded one along one edge.
        var n = { x: -dir.y, y: dir.x };
        function shifted(p, k) {
          return { x: p.x + n.x * W * k, y: p.y + n.y * W * k };
        }
        fillQuad(quad(shifted(coneStart, -0.08), shifted(end, -0.08), W * 0.22, W * 0.22, dir), "rgba(255, 255, 255, 0.22)", null, c);
        fillQuad(quad(shifted(coneStart, 0.36), shifted(end, 0.36), W * 0.26, W * 0.26, dir), "rgba(0, 0, 0, 0.18)", null, c);
        fillQuad(quad(bodyEnd, end, W, W, dir), "rgba(20, 15, 10, 0.45)", null, c);
        fillQuad(quad(tip, coneStart, 0, W, dir), "rgba(214, 186, 140, 0.97)", OUTLINE, c);
        wearOn(c, "plastic", tip, dir, L, 0.7);
        fillQuad(quad(tip, along(tip, 0.09, L, dir), 0, W * 0.4, dir), color, null, c);
      }

      // T25: old lacquer, yellowed and dulled; laid over the pencil body only, never the line.
      var PENCIL_AGEING = "rgba(120, 95, 55, 0.3)";

      // T25: the shared wear (wear.js) on the current path, fixed to a frame at `origin` running
      // along `dir`, one texture tile about `lengthPx` long.
      function wearOn(c, kind, origin, dir, lengthPx, strength) {
        var wear = typeof window !== "undefined" ? window.PetrobrainWear : null;
        if (wear) {
          wear.fillPath(c || ctx, kind, origin.x, origin.y, Math.atan2(dir.y, dir.x), lengthPx, strength);
        }
      }

      // P2: a rubber block, pink at the working end, in a blue sleeve.
      function drawEraserAt(end, c, L, W, dir) {
        L = L || ERASER_LENGTH_PX;
        W = W || ERASER_WIDTH_PX;
        dir = dir || POINTER_TOOL_DIR;
        // T25: a well-used rubber -- greyed pink, grimy and darkest at the rubbing end -- in a
        // faded, scuffed blue paper sleeve.
        var sleeve = along(end, 0.38, L, dir);
        fillQuad(quad(end, sleeve, W, W, dir), "rgba(214, 150, 150, 0.97)", OUTLINE, c);
        wearOn(c, "plastic", end, dir, L, 1);
        fillQuad(quad(end, along(end, 0.12, L, dir), W, W, dir), "rgba(70, 50, 45, 0.28)", null, c);
        fillQuad(quad(sleeve, along(end, 1, L, dir), W, W, dir), "rgba(62, 96, 140, 0.97)", OUTLINE, c);
        wearOn(c, "plastic", sleeve, dir, L, 1);
      }

      // T15: the pan tool's picture, `size` px across, centred on (cx, cy). U46 (user, 2026-12-10:
      // "four directional arrow icon is often used to indicate pan tool. Change the hand to that,
      // tool box and map."): a four-way arrow, cream with a dark outline so it reads on any chart
      // colour and on the box's wood.
      function drawHandAt(c, cx, cy, size) {
        var h = size / 2; // centre to arrow tip
        var head = size * 0.2; // arrowhead length
        var headHalf = size * 0.15; // arrowhead half-width
        var shaft = size * 0.06; // shaft half-width
        var pts = [];
        // One arm (pointing up, -y), then the same turned by 90 deg three times.
        var arm = [
          [-shaft, -shaft],
          [-shaft, -(h - head)],
          [-headHalf, -(h - head)],
          [0, -h],
          [headHalf, -(h - head)],
          [shaft, -(h - head)],
          [shaft, -shaft]
        ];
        for (var q = 0; q < 4; q++) {
          var a = (q * Math.PI) / 2;
          var cos = Math.cos(a);
          var sin = Math.sin(a);
          arm.forEach(function (p) {
            pts.push([cx + p[0] * cos - p[1] * sin, cy + p[0] * sin + p[1] * cos]);
          });
        }
        c.save();
        c.beginPath();
        pts.forEach(function (p, k) {
          if (k === 0) {
            c.moveTo(p[0], p[1]);
          } else {
            c.lineTo(p[0], p[1]);
          }
        });
        c.closePath();
        c.lineJoin = "miter";
        c.lineWidth = Math.max(1, size / 18);
        c.strokeStyle = "rgba(25, 18, 10, 0.95)";
        c.stroke();
        c.fillStyle = "rgba(240, 226, 196, 0.98)";
        c.fill();
        c.restore();
      }

      // E5: the dashed circle the eraser clears.
      function drawEraserOutline(p, scale) {
        var radius = screenLineWidth(scale, state.eraserWidthPx, MIN_SCREEN_WIDTH_PX) / 2;
        ctx.save();
        ctx.setLineDash(ERASER_OUTLINE_DASH_PX);
        ctx.lineWidth = ERASER_OUTLINE_LINE_PX;
        ctx.strokeStyle = "#000";
        ctx.beginPath();
        ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
      }

      // What the pointer shows now: "hand" (T16), "pen", "eraser" or null (P4 over a tool, off the
      // chart). A stroke in progress keeps its tool shown even over a tool.
      function pointerTool() {
        var p = state.hoverPoint;
        if (!state.enabled || !p || !isFiniteNumber(p.x) || !isFiniteNumber(p.y)) {
          return null;
        }
        // T16 (user, 2026-12-09: "in hand mode, draw hand at cursor when on map"): over tools
        // too, since in hand mode a press there grabs the tool.
        if (state.mode === "hand") {
          return "hand";
        }
        if ((state.externalStroke && state.activeStroke) || (state.hoverOverTool && !state.activeStroke)) {
          return null;
        }
        var mode = effectiveMode();
        return mode === ERASER ? "eraser" : isAllowedColor(mode) ? "pen" : null;
      }

      function drawPointerTool(scale) {
        var which = pointerTool();
        viewerElement.style.cursor = which ? "none" : "";
        var mainCtx = ctx;
        if (pointerCanvas) {
          if (pointerCanvas.width !== canvas.width) {
            pointerCanvas.width = canvas.width;
          }
          if (pointerCanvas.height !== canvas.height) {
            pointerCanvas.height = canvas.height;
          }
          pointerCanvas.style.width = canvas.style.width;
          pointerCanvas.style.height = canvas.style.height;
          clearPointerCanvas();
          var dprNow = window.devicePixelRatio || 1;
          pointerCtx.setTransform(dprNow, 0, 0, dprNow, 0, 0);
        }
        if (!which) {
          return;
        }
        if (pointerCanvas) {
          ctx = pointerCtx; // T29: the drawing helpers below paint on `ctx`
        }
        try {
          drawPointerAt(which, scale);
        } finally {
          ctx = mainCtx;
        }
      }

      function drawPointerAt(which, scale) {
        var p = state.hoverPoint;
        ctx.save();
        ctx.globalCompositeOperation = "source-over";
        if (which === "hand") {
          drawHandAt(ctx, p.x, p.y, HAND_POINTER_PX);
        } else if (which === "eraser") {
          drawEraserOutline(p, scale);
          drawEraserAt(p);
        } else {
          drawPenAt(p, state.mode);
        }
        ctx.restore();
      }

      // T16: the hand pointer's height on screen (user: "50% smaller" than 28). U46: 20 for the
      // four-way arrow, whose thin shafts do not read at 14.
      var HAND_POINTER_PX = 20;

      function onHoverMove(e) {
        if (typeof e.shiftKey === "boolean") {
          setShiftHeld(e.shiftKey); // catches a Shift pressed while the page had no focus
        }
        var rect = viewerElement.getBoundingClientRect();
        state.hoverPoint = { x: e.clientX - rect.left, y: e.clientY - rect.top };
        state.hoverOverTool = false;
        if (typeof options.pressWouldGrab === "function" && viewer.viewport) {
          var img = viewer.viewport.viewerElementToImageCoordinates(
            new OpenSeadragon.Point(state.hoverPoint.x, state.hoverPoint.y)
          );
          if (isFiniteNumber(img.x) && isFiniteNumber(img.y)) {
            state.hoverOverTool = options.pressWouldGrab({ x: img.x, y: img.y }, state.shiftHeld);
          }
        }
        redraw();
      }

      function onHoverLeave() {
        if (state.hoverPoint !== null) {
          state.hoverPoint = null;
          redraw();
        }
      }

      function redraw() {
        var dpr = resizeCanvas();
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        // Tier not 32m (not enabled), or the viewport has not finished opening yet (viewer.open()
        // returns before the "open" event -- see onTierOpened): nothing to draw this frame. A
        // later update-viewport/animation/resize call catches it up.
        if (!state.enabled || !viewer.viewport) {
          clearPointerCanvas();
          viewerElement.style.cursor = ""; // tool cursor P3: no pen or eraser off the 32m tier
          return;
        }
        ctx.save();
        ctx.scale(dpr, dpr);
        var scale = computeScale();
        var widthPx = screenLineWidth(scale, MARKER_WIDTH_CHART_PX, MIN_SCREEN_WIDTH_PX);
        // U24: every visible layer draws, in layer order; a hidden layer's strokes are skipped
        // entirely, not just dimmed. A layer with no eraser stroke draws straight onto the
        // overlay as before; one with eraser strokes is composed on layerCanvas first, erasing
        // with "destination-out", then copied over (E1/E2).
        var now = performance.now();
        var viewW = canvas.width / dpr;
        var viewH = canvas.height / dpr;
        // L9: a layer in the store, plus any just-deleted layer still rolling off (on top).
        var drawList = state.store.layers.slice();
        Object.keys(rolls).forEach(function (id) {
          if (drawList.indexOf(rolls[id].layer) < 0) {
            drawList.push(rolls[id].layer);
          }
        });
        drawList.forEach(function (layer) {
          var coverage = rollCoverageNow(layer.id, now);
          if (coverage === null && (!layer.visible || state.store.layers.indexOf(layer) < 0)) {
            return;
          }
          // L17 (user, 2026-12-10: "instead of rolling open/closed, can we have the (visible only)
          // layer translated sideways as if pulled off/slid on as a whole sheet, not rolled"): a
          // moving layer -- film, scratches and lines together -- is shifted left by the part of
          // the view it has not yet covered, so the whole sheet slides in from / out to the left.
          if (coverage !== null) {
            if (coverage <= 0) {
              return;
            }
            ctx.save();
            ctx.translate((coverage - 1) * viewW, 0);
            // L18 (user, 2026-12-10: "nearing off edge, rotate layer a bit counterclockwise for
            // effect of pulling it left and down"): as the sheet nears the left edge it turns
            // counterclockwise about its centre and drops a little, like a sheet pulled off
            // towards the lower left.
            var pull = Math.pow(1 - coverage, SHEET_TILT_EXPONENT);
            ctx.translate(viewW / 2, viewH / 2 + pull * SHEET_DROP_FRACTION * viewH);
            ctx.rotate((-SHEET_TILT_MAX_DEG * pull * Math.PI) / 180);
            ctx.translate(-viewW / 2, -viewH / 2);
            ctx.save();
            // "(visible only)": the sheet is the part of the layer the view shows, so nothing
            // from beyond the view's right edge slides in behind it.
            ctx.beginPath();
            ctx.rect(0, 0, viewW, viewH);
            ctx.clip();
          }
          if (filmOpacity > 0) {
            // L10: the film itself, under the layer's lines (moving with the sheet, if sliding).
            ctx.fillStyle = "rgba(" + FILM_RGB + ", " + filmOpacity + ")";
            ctx.fillRect(0, 0, viewW, viewH);
            drawFilmWear(layer);
          }
          drawLayer(layer);
          if (coverage !== null) {
            ctx.restore(); // the clip
            drawSheetEdge(viewW, viewH); // the sheet's own right edge, turning with it
            ctx.restore();
          }
        });
        if (Object.keys(rolls).length) {
          scheduleRollFrame();
        }
        function drawHqMarks(targetCtx, layer) {
          if (layer.hq) {
            paintHqMarks(targetCtx, layer.hq.marks, scale, toScreen, hqFont);
          }
        }
        function drawLayer(layer) {
          var hasEraser = layer.strokes.some(function (stroke) {
            return stroke.color === ERASER;
          });
          if (!hasEraser) {
            drawHqMarks(ctx, layer);
            layer.strokes.forEach(function (stroke) {
              drawStroke(ctx, widthPx, stroke);
            });
            return;
          }
          if (layerCanvas.width !== canvas.width || layerCanvas.height !== canvas.height) {
            layerCanvas.width = canvas.width;
            layerCanvas.height = canvas.height;
          }
          layerCtx.setTransform(1, 0, 0, 1, 0, 0);
          layerCtx.clearRect(0, 0, layerCanvas.width, layerCanvas.height);
          layerCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
          drawHqMarks(layerCtx, layer);
          layer.strokes.forEach(function (stroke) {
            var eraser = stroke.color === ERASER;
            layerCtx.globalCompositeOperation = eraser ? "destination-out" : "source-over";
            drawStroke(layerCtx, eraser ? screenLineWidth(scale, stroke.widthPx, MIN_SCREEN_WIDTH_PX) : widthPx, stroke);
          });
          layerCtx.globalCompositeOperation = "source-over";
          // In the context's own transform (CSS px), so a sliding, turning sheet (L17/L18) takes
          // this layer with it.
          ctx.drawImage(layerCanvas, 0, 0, layerCanvas.width / dpr, layerCanvas.height / dpr);
        }
        drawPointerTool(scale);
        ctx.restore();
      }

      function hqFont(fontPx) {
        var wear = typeof window !== "undefined" ? window.PetrobrainWear : null;
        return wear ? wear.font(fontPx) : fontPx.toFixed(1) + "px sans-serif";
      }

      // T13: the toolbox pens, lying flat, tip to the left, at their container's width.
      var PEN_PICK_HEIGHT_PX = 20;
      var PEN_PICK_WIDTH_PX = 12;
      // U44 (user, 2026-12-10: "use the harppi pen images for the pens in the toolbox. Resize for
      // toolbox as necessary"): the toolbox pens are the harppi's pen pictures, lying tip-left;
      // the drawn pencil until they load (or if one fails).
      var PEN_PICTURES = { red: "textures/harppi/pen_red.png", blue: "textures/harppi/pen_blue.png", black: "textures/harppi/pen_black.png" };
      var penPictures = {};
      if (typeof Image !== "undefined") {
        Object.keys(PEN_PICTURES).forEach(function (color) {
          var img = new Image();
          img.onload = function () {
            penPictures[color] = img;
            drawPenPickers();
            redraw(); // U45: the pen at the pointer too
          };
          img.src = PEN_PICTURES[color];
        });
      }

      // The pen picture lying across `w` x `h`, tip at the left; its body as thick as fits.
      function drawPenPicture(c, img, w, h, pad) {
        var len = w - 2 * pad;
        var thick = Math.min(h - 2, (len * img.width) / img.height);
        var drawLen = (thick * img.height) / img.width;
        c.save();
        c.translate(pad + (len - drawLen) / 2, h / 2);
        c.rotate(Math.PI / 2); // the picture's tip (bottom) to the left
        c.drawImage(img, -thick / 2, -drawLen, thick, drawLen);
        c.restore();
      }

      function drawPenPickers() {
        if (!penContainer) {
          return;
        }
        Array.prototype.forEach.call(penContainer.children, function (pen) {
          var w = pen.clientWidth;
          if (!(w > 0)) {
            return;
          }
          var dpr = window.devicePixelRatio || 1;
          var h = PEN_PICK_HEIGHT_PX;
          pen.style.height = h + "px";
          pen.width = Math.max(1, Math.round(w * dpr));
          pen.height = Math.max(1, Math.round(h * dpr));
          var c = pen.getContext("2d");
          c.setTransform(dpr, 0, 0, dpr, 0, 0);
          c.clearRect(0, 0, w, h);
          var pad = 3;
          if (penPictures[pen.dataset.color]) {
            drawPenPicture(c, penPictures[pen.dataset.color], w, h, pad); // U44
            return;
          }
          drawPenAt({ x: pad, y: h / 2 }, pen.dataset.color, c, w - 2 * pad, PEN_PICK_WIDTH_PX, { x: 1, y: 0 });
        });
        // T15: the Hand and Eraser pictures, side by side.
        if (modeContainer) {
          Array.prototype.forEach.call(modeContainer.children, function (pick) {
            var w = pick.clientWidth;
            if (!(w > 0) || pick.tagName !== "CANVAS") {
              return;
            }
            var dpr = window.devicePixelRatio || 1;
            var h = MODE_PICK_HEIGHT_PX;
            pick.style.height = h + "px";
            pick.width = Math.max(1, Math.round(w * dpr));
            pick.height = Math.max(1, Math.round(h * dpr));
            var c = pick.getContext("2d");
            c.setTransform(dpr, 0, 0, dpr, 0, 0);
            c.clearRect(0, 0, w, h);
            if (pick.dataset.tool === "hand") {
              drawHandAt(c, w / 2, h / 2, h - 6);
            } else {
              var len = Math.min(w - 12, 3 * (h - 6));
              drawEraserAt({ x: (w - len) / 2, y: h / 2 }, c, len, h * 0.5, { x: 1, y: 0 });
            }
          });
        }
      }
      var MODE_PICK_HEIGHT_PX = 34;

      function setButtonStates() {
        if (penContainer) {
          Array.prototype.forEach.call(penContainer.children, function (pen) {
            pen.classList.toggle("active", pen.dataset.color === effectiveMode());
            pen.classList.toggle("disabled", !state.enabled);
          });
        }
        var buttons = Array.prototype.slice.call(toolbarContainer.children);
        if (modeContainer) {
          buttons = buttons.concat(Array.prototype.slice.call(modeContainer.children));
        }
        buttons.forEach(function (btn) {
          var isActive =
            (btn.dataset.color && btn.dataset.color === effectiveMode()) ||
            (btn.dataset.tool === "hand" && state.mode === "hand") ||
            (btn.dataset.tool === ERASER && effectiveMode() === ERASER);
          btn.classList.toggle("active", Boolean(isActive));
          btn.disabled = !state.enabled;
          btn.classList.toggle("disabled", !state.enabled); // T15 pictures
        });
        toolbarContainer.classList.toggle("disabled", !state.enabled);
      }

      function setMode(mode) {
        state.mode = mode;
        if (mode === "hand") {
          state.hoverPoint = null;
        }
        redraw(); // E5: the outline shows or goes with the eraser
        applyDrawModeGestures(mode !== "hand");
        setButtonStates();
        // Harppi H22 (user, 2026-12-09: "when drawing color is selected from tool bar,
        // immediately change harppi pen color to match"): tell the page, so tools that show the
        // selected colour repaint now rather than on their next move.
        if (typeof options.onModeChange === "function") {
          options.onModeChange(mode);
        }
      }

      function isTypingTarget(element) {
        if (!element) {
          return false;
        }
        // Text entry only. A <select> is not one: the page's terrain picker keeps focus after a
        // choice (clicks on the chart do not take it), and counting it here silently disabled
        // the pen keys and Space-to-pan for the rest of the session (U33, user 2026-12-09:
        // "nothing happens on 1,2,3 keypress").
        var tag = element.tagName;
        return tag === "INPUT" || tag === "TEXTAREA" || element.isContentEditable;
      }

      // The Undo button and Cmd-Z / Ctrl-Z (user, 2026-12-09: "Cmd-Z / Ctrl-Z act as undo"):
      // removes the active layer's last stroke. Goes through deleteStroke (by id) rather than
      // undoStroke's positional pop (plan Stage 1, [[RC-5]]: "Undo becomes delete my own
      // most-recent stroke by id") -- in mission mode the removal is a delete_stroke op, which
      // names a stroke by id; there is no positional "undo" op to send instead.
      function undoLastStroke() {
        if (!state.enabled) {
          return;
        }
        var layer = activeLayer(state.store);
        var removedId = layer && layer.strokes.length > 0 ? layer.strokes[layer.strokes.length - 1].id : null;
        if (layer && removedId) {
          deleteStroke(state.store, layer.id, removedId);
        }
        state.activeStroke = null;
        saveStrokes();
        if (state.missionKey && layer && removedId) {
          sendMissionOps([{ op: "delete_stroke", layerId: layer.id, strokeId: removedId }]);
        }
        redraw();
      }

      var colorKeyMap = colorKeysFromConfig(null).map; // U33; replaced by setConfig

      function onKeyDown(e) {
        if (e.key === "Shift") {
          setShiftHeld(true); // E6
          return;
        }
        // U33: a configured key selects its pen colour, like the toolbar swatch. Not with a
        // modifier held (Cmd/Ctrl/Alt shortcuts stay the browser's), not while typing, and not
        // mid-stroke (the stroke keeps the colour it started with).
        if (!e.metaKey && !e.ctrlKey && !e.altKey && typeof e.key === "string" && e.key.length === 1) {
          var keyColor = colorKeyMap[e.key.toLowerCase()];
          if (keyColor && state.enabled && !state.activeStroke && !isTypingTarget(document.activeElement)) {
            setMode(keyColor);
            e.preventDefault();
            return;
          }
        }
        if (
          (e.key === "z" || e.key === "Z") &&
          (e.metaKey || e.ctrlKey) &&
          !e.shiftKey &&
          !e.altKey &&
          !isTypingTarget(document.activeElement)
        ) {
          // Not while a stroke is still being drawn: the press would otherwise drop the stroke
          // under the pen and leave its pointer gesture dangling.
          if (!state.activeStroke) {
            undoLastStroke();
          }
          e.preventDefault();
          return;
        }
        if (e.code !== "Space" && e.key !== " ") {
          return;
        }
        if (isTypingTarget(document.activeElement)) {
          return;
        }
        state.spaceHeld = true;
        // Hold Space to pan (U2): stop the page itself from scrolling, without eating Space from
        // an actual form control (guarded above).
        e.preventDefault();
      }

      function onKeyUp(e) {
        if (e.key === "Shift") {
          setShiftHeld(false);
          return;
        }
        if (e.code !== "Space" && e.key !== " ") {
          return;
        }
        state.spaceHeld = false;
      }

      // Native touch tracking, in the capture phase on the viewer's outer element, so it runs
      // before OpenSeadragon's own handlers on its inner canvas. OpenSeadragon reports the first
      // finger of a two-finger gesture as an ordinary one-contact press, so a stroke has already
      // begun by the time the second finger lands; this is where it is taken back.
      function touchCount() {
        return Object.keys(state.touchIds).length;
      }

      function onTouchPointerDown(e) {
        if (e.pointerType !== "touch") {
          return;
        }
        if (e.isPrimary) {
          // First finger of a new gesture: start the count afresh, so an up event that was
          // never delivered cannot leave the count stuck high.
          state.touchIds = {};
          state.multiTouch = false;
        }
        state.touchIds[e.pointerId] = true;
        if (touchCount() >= 2) {
          state.multiTouch = true;
          if (state.activeStroke) {
            cancelStroke(state.store, state.activeStroke);
            state.activeStroke = null;
            state.lastScreenPoint = null;
            state.snap = { snapped: false };
            redraw();
          }
        }
      }

      function onTouchPointerUp(e) {
        if (e.pointerType !== "touch") {
          return;
        }
        delete state.touchIds[e.pointerId];
        if (touchCount() === 0) {
          state.multiTouch = false;
        }
      }

      // U25: a non-primary mouse button never places a mark through OpenSeadragon's press events.
      // U47/U48: the right button erases through its own pointer events (onRightDown below); the
      // middle-button click switches to the hand (index.html). Touch and pen are unaffected.
      function isNonPrimaryMouseButton(e) {
        return (
          e.originalEvent &&
          typeof e.originalEvent.button === "number" &&
          e.originalEvent.button !== 0
        );
      }

      function onPress(e) {
        if (!state.enabled || state.mode === "hand" || state.spaceHeld || state.multiTouch) {
          return;
        }
        if (isNonPrimaryMouseButton(e)) {
          return;
        }
        if (e.originalEvent && typeof e.originalEvent.shiftKey === "boolean") {
          setShiftHeld(e.originalEvent.shiftKey); // E6: Shift at the press decides the stroke
        }
        var mode = effectiveMode();
        var imagePoint = viewer.viewport.viewerElementToImageCoordinates(e.position);
        var point = [imagePoint.x, imagePoint.y];
        if (!isFinitePoint(point)) {
          return;
        }
        // RC-3 next stage (snap-spec.md S2): a marker press within half a ticked edge's width,
        // between its ends, starts the stroke snapped to that edge instead of at the raw point --
        // chart-tools.js's findNearestSnapEdge already resolved "nearest edge wins" across every
        // tool instance. advanceSnap, reused here for the very first point too, both confirms the
        // candidate still qualifies and supplies the start point's own projection (S3).
        state.snap = { snapped: false };
        // The eraser never snaps (E3).
        if (typeof options.findNearestSnapEdge === "function" && mode !== ERASER) {
          var candidate = options.findNearestSnapEdge(imagePoint);
          var initial = advanceSnap(snapStateFromCandidate(candidate), point);
          state.snap = initial.state;
          point = initial.point;
        }
        state.activeStroke = beginStroke(state.store, mode, point, state.eraserWidthPx);
        state.lastScreenPoint = [e.position.x, e.position.y];
        redraw();
      }

      function onDrag(e) {
        if (!state.activeStroke || state.spaceHeld || state.multiTouch) {
          // No stroke in progress, Space was pressed mid-drag, or this is (what is left of) a
          // two-finger gesture: let OpenSeadragon pan as usual.
          return;
        }
        // Stop OpenSeadragon's own drag-to-pan while a stroke is being drawn (canvas-drag is the
        // only one of the three press/drag/release events that supports this -- confirmed against
        // the vendored source).
        e.preventDefaultAction = true;
        var imagePoint = viewer.viewport.viewerElementToImageCoordinates(e.position);
        var point = [imagePoint.x, imagePoint.y];
        var newScreen = [e.position.x, e.position.y];
        // RC-3 next stage (snap-spec.md S3/S4): while still snapped, the stroke is always exactly
        // the straight segment from the start projection to the current one (setSnappedEndpoint
        // replaces, never grows past two points) -- no point-thinning, since there is no polyline
        // to thin. advanceSnap's own "snapped -> freehand, never back" transition, including the
        // one move that leaves, is also handled through this same call (the point it hands back on
        // that move is the raw pointer position, joining the freehand continuation to the snapped
        // segment, S4); once freehand, state.snap.snapped is false and every later move falls
        // through to the plain appendPoint path below, unchanged from before this stage.
        if (state.snap.snapped) {
          var advanced = advanceSnap(state.snap, point);
          state.snap = advanced.state;
          setSnappedEndpoint(state.activeStroke, advanced.point);
          state.lastScreenPoint = newScreen;
          redraw();
          return;
        }
        if (appendPoint(state.activeStroke, point, state.lastScreenPoint, newScreen, POINT_THIN_SCREEN_PX)) {
          state.lastScreenPoint = newScreen;
          redraw();
        }
      }

      // U47 (user, 2026-12-10: right-button drag "same behaviour as shift+left button drag";
      // on the map with a pen: "eraser, yes"): OpenSeadragon starts no drag for a non-primary
      // button, so the right button's own pointer events drive the same stroke code as onPress /
      // onDrag / onRelease, as an eraser stroke. A press on a tool never gets here
      // (chart-tools.js takes it first, as a Shift drag of the tool).
      function viewerPosition(e) {
        var rect = viewerElement.getBoundingClientRect();
        return new OpenSeadragon.Point(e.clientX - rect.left, e.clientY - rect.top);
      }

      function onRightDown(e) {
        if (e.pointerType !== "mouse" || e.button !== 2) {
          return;
        }
        if (!state.enabled || !isAllowedColor(state.mode) || state.activeStroke || state.spaceHeld || state.multiTouch) {
          return;
        }
        state.rightErase = e.pointerId;
        onPress({ position: viewerPosition(e), originalEvent: { button: 0, shiftKey: e.shiftKey } });
        if (!state.activeStroke) {
          state.rightErase = null;
          return;
        }
        try {
          viewerElement.setPointerCapture(e.pointerId);
        } catch (err) {
          // Not capturable (a synthetic event): moves still arrive while over the chart.
        }
        e.preventDefault();
      }

      function onRightMove(e) {
        if (state.rightErase === null || e.pointerId !== state.rightErase) {
          return;
        }
        onDrag({ position: viewerPosition(e), originalEvent: e });
      }

      function onRightUp(e) {
        if (state.rightErase === null || e.pointerId !== state.rightErase) {
          return;
        }
        state.rightErase = null;
        onRelease();
      }

      function onRelease() {
        if (state.activeStroke) {
          var finishedStroke = state.activeStroke;
          var finishedLayer = activeLayer(state.store);
          state.activeStroke = null;
          state.lastScreenPoint = null;
          state.snap = { snapped: false };
          saveStrokes();
          if (state.missionKey && finishedLayer) {
            // A whole, completed stroke is one add_stroke op (plan Decisions: "writes are
            // operations... reads are a whole-document snapshot") -- there is no incremental
            // "append point" op, so nothing is sent while the stroke is still being drawn.
            sendMissionOps([strokeAddOp(finishedLayer.id, finishedStroke)]);
          }
          redraw();
          maybeApplyDeferredMissionSnapshot(); // amendment: the gesture has now ended
        }
      }

      function buildToolbar() {
        toolbarContainer.innerHTML = "";
        // T13 (user, 2026-12-09: "above ruler, 3 pens for the 3 colors. Remove the buttons."):
        // with a `penContainer`, each colour is a pen picture there (pressed to select it);
        // without one, the earlier swatch buttons in the toolbar.
        if (penContainer) {
          penContainer.innerHTML = "";
          ALLOWED_COLORS.forEach(function (color) {
            var pen = document.createElement("canvas");
            pen.className = "pen-pick";
            pen.dataset.color = color;
            pen.title = color + " pen";
            pen.addEventListener("click", function () {
              if (state.enabled) {
                setMode(color);
              }
            });
            // T26 (user, 2026-12-10: "pen can be clicked to active as is now. add: dragging pen
            // from tool box activates it"): the press itself selects the pen, so a drag that
            // starts on it and leaves the box arrives on the map with that pen in hand.
            pen.addEventListener("pointerdown", function (e) {
              if (state.enabled && (e.pointerType !== "mouse" || e.button === 0)) {
                setMode(color);
                e.preventDefault(); // no text/image drag-select starting on the picture
              }
            });
            penContainer.appendChild(pen);
          });
        }
        ALLOWED_COLORS.forEach(function (color) {
          if (penContainer) {
            return;
          }
          var btn = document.createElement("button");
          btn.type = "button";
          btn.className = "draw-swatch draw-swatch-" + color;
          btn.dataset.color = color;
          btn.title = color + " marker";
          btn.addEventListener("click", function () {
            if (state.enabled) {
              setMode(color);
            }
          });
          toolbarContainer.appendChild(btn);
        });

        // T15 (user, 2026-12-09: "replace hand and eraser buttons with images, as with the other
        // tools"): with a `modeContainer`, Hand and Eraser are pictures (canvas.mode-pick) there.
        var handBtn = document.createElement(modeContainer ? "canvas" : "button");
        if (!modeContainer) {
          handBtn.type = "button";
        }
        handBtn.className = modeContainer ? "mode-pick" : "draw-tool-btn";
        handBtn.dataset.tool = "hand";
        if (!modeContainer) {
          handBtn.textContent = "Hand";
        }
        handBtn.title = "Pan (leave draw mode)";
        handBtn.addEventListener("click", function () {
          if (state.enabled) {
            setMode("hand");
          }
        });
        (modeContainer || toolbarContainer).appendChild(handBtn); // T14

        var eraserBtn = document.createElement(modeContainer ? "canvas" : "button");
        if (!modeContainer) {
          eraserBtn.type = "button";
        }
        eraserBtn.className = modeContainer ? "mode-pick" : "draw-tool-btn";
        eraserBtn.dataset.tool = ERASER;
        if (!modeContainer) {
          eraserBtn.textContent = "Eraser";
        }
        eraserBtn.title = "Rub out lines on the active layer";
        eraserBtn.addEventListener("click", function () {
          if (state.enabled) {
            setMode(ERASER);
          }
        });
        // T27 (user, 2026-12-10: "eraser too"): as T26 for the pens, the press selects the
        // eraser, so dragging it out of the box brings it onto the map.
        eraserBtn.addEventListener("pointerdown", function (e) {
          if (state.enabled && (e.pointerType !== "mouse" || e.button === 0)) {
            setMode(ERASER);
            e.preventDefault();
          }
        });
        (modeContainer || toolbarContainer).appendChild(eraserBtn); // T14

        // T17 (user, 2026-12-09: "remove undo button, nothing replaces it"): Ctrl/Cmd+Z still
        // undoes the last stroke.

        // L5 (user, 2026-12-09: "remove clear button - deleting layer does it's function"): no
        // Clear button; a layer's bin (L3) removes it with its lines.
      }

      buildToolbar();
      setButtonStates();
      bootstrapMission(); // plan Stage 3: a no-op in standalone mode (state.missionKey is null)

      viewer.addHandler("canvas-press", onPress);
      viewer.addHandler("canvas-drag", onDrag);
      viewer.addHandler("canvas-release", onRelease);
      // update-viewport fires on every draw tick, and OpenSeadragon raises "animation"
      // immediately after it on the same tick whenever that tick is animating (confirmed against
      // the vendored source, RC-B4) -- so update-viewport alone already covers every frame
      // "animation" would have, and registering both doubled the redraw cost of every pan/zoom
      // frame for no visible benefit.
      viewer.addHandler("update-viewport", redraw);
      viewer.addHandler("resize", redraw);
      viewerElement.addEventListener("pointerdown", onTouchPointerDown, true);
      viewerElement.addEventListener("pointermove", onHoverMove, true);
      // U47: capture phase, so OpenSeadragon's own handlers inside cannot hide them.
      viewerElement.addEventListener("pointerdown", onRightDown, true);
      viewerElement.addEventListener("pointermove", onRightMove, true);
      viewerElement.addEventListener("pointerup", onRightUp, true);
      viewerElement.addEventListener("pointercancel", onRightUp, true);
      viewerElement.addEventListener("pointerleave", onHoverLeave, true);
      viewerElement.addEventListener("pointerup", onTouchPointerUp, true);
      viewerElement.addEventListener("pointercancel", onTouchPointerUp, true);
      window.addEventListener("keydown", onKeyDown);
      window.addEventListener("keyup", onKeyUp);
      window.addEventListener("blur", function () {
        setShiftHeld(false); // a Shift released while the window had no focus is never seen
      });

      return {
        // U33: apply a parsed tools-config.json object (its optional `keys`). An invalid `keys`
        // keeps the defaults, with the reason in the console.
        // T13: redraw the toolbox pens at their current width (the page calls this when the
        // toolbox is laid out).
        drawPenPickers: drawPenPickers,
        setConfig: function (config) {
          var result = colorKeysFromConfig(config);
          if (result.error) {
            console.warn("tools-config.json: " + result.error + "; using the default keys 1/2/3, eraser 0");
          }
          colorKeyMap = result.map;
          var eraser = eraserWidthFromConfig(config); // E4
          if (eraser.error) {
            console.warn("tools-config.json: " + eraser.error + "; using the built-in 5 km eraser");
          }
          state.eraserWidthPx = eraser.widthPx;
          var roll = rollSecondsFromConfig(config); // L9
          if (roll.error) {
            console.warn("tools-config.json: " + roll.error + "; using " + DEFAULT_ROLL_SECONDS + " s");
          }
          rollSeconds = roll.seconds;
          var film = filmOpacityFromConfig(config); // L10
          if (film.error) {
            console.warn("tools-config.json: " + film.error + "; using " + DEFAULT_FILM_OPACITY);
          }
          filmOpacity = film.opacity;
          redraw();
        },
        // Call on every terrain/tier open (U1): switches the localStorage bucket when the
        // terrain changed, and enables/disables the whole tool group depending on whether `tier`
        // is the 32m tier. In mission mode (state.missionKey) the store is never terrain-scoped
        // localStorage -- bootstrapMission already loaded it once, from the mission's own server
        // document, so loadStrokes is never called at all (plan Stage 3, [[RC-5]]).
        onTierOpened: function (terrainKey, tier) {
          if (!state.missionKey && state.terrainKey !== terrainKey) {
            state.terrainKey = terrainKey;
            loadStrokes(terrainKey);
          }
          state.enabled = tier === "32m";
          if (!state.enabled) {
            state.activeStroke = null;
            state.snap = { snapped: false };
            setMode("hand");
          }
          setButtonStates();
          redraw();
        },
        // U25: switches to the hand tool regardless of what was active or what is under the
        // pointer -- called by the page's own "contextmenu" listener on a right-click anywhere on
        // the chart. A no-op while the tool group itself is disabled (tier != 32m), where "hand" is
        // already the mode (onTierOpened above).
        selectHand: function () {
          if (state.enabled) {
            setMode("hand");
          }
        },
        // RC-3 next stage (snap-spec.md): true while a marker colour is selected (not "hand"
        // mode) and the tool group is enabled -- chart-tools.js's own `onPointerDownCapture` reads
        // this to resolve the one case where a marker press and a ruler-body-move press compete
        // for the same point (see that module's comment).
        // A pen colour only: in eraser mode tool bodies grab as in hand mode and the harppi pen
        // does not draw (E3).
        isMarkerActive: function () {
          return state.enabled && isAllowedColor(state.mode);
        },
        // The currently selected marker colour, or null in hand mode / while disabled -- the
        // harppi's own narrow query (harppi.js's module comment) for drawing its marker tip in
        // the selected toolbar colour (harppi-spec.md H4).
        selectedMarkerColor: function () {
          return state.enabled && isAllowedColor(state.mode) ? state.mode : null;
        },
        // RC-4 Stage 2.3: true only in "hand" mode (not a pen, not the eraser) while the tool
        // group is enabled -- calibration.js's own narrow query, so its tap capture never
        // competes with a pen stroke or the eraser for the same press (onPress above already
        // bails out of its own handling in hand mode; this is the other module's mirror of that
        // same condition, read rather than duplicated as a raw `state.mode === "hand"` check).
        isHandMode: function () {
          return state.enabled && state.mode === "hand";
        },
        // Whether the whole draw/layers tool group is currently interactive (tier === 32m) -- for
        // the page's own layers-toolbar UI to disable its controls in step with the rest of the
        // draw toolbar.
        isEnabled: function () {
          return state.enabled;
        },
        // HQ chart layers (plan Stage 4, [[RC-4]]): the one narrow door onto the live store for
        // hq-sheets.js's own pure `mergeSheets(store, serverList)` -- every other caller only
        // gets read-only summaries (listLayers) or a guarded action (addLayer, ...); this is the
        // deliberate exception, because the plan's own pure-core signature takes the store
        // directly and mutates it in place. `null` while the tool group is disabled (tier != 32m,
        // or no terrain opened yet), so a merge never lands in a store nobody is looking at.
        hqMergeTarget: function () {
          return state.enabled ? state.store : null;
        },
        // Finishes a merge made through hqMergeTarget(): starts the slide-on roll (L9, U2) for
        // each newly arrived layer id, then persists and redraws once. A no-op when nothing was
        // added, so a poll that found no new sheets never forces a redraw.
        finishHqMerge: function (addedLayerIds) {
          if (!addedLayerIds || !addedLayerIds.length) {
            return;
          }
          addedLayerIds.forEach(function (layerId) {
            var layer = null;
            state.store.layers.forEach(function (l) {
              if (l.id === layerId) {
                layer = l;
              }
            });
            if (layer) {
              startRoll(layer, "on");
            }
          });
          saveStrokes();
          redraw();
        },
        // Whether a stroke is currently in progress on this tab -- hq-sheets.js defers a merge
        // while true (plan Stage 4), so a new layer is never inserted mid-draw.
        hasActiveStroke: function () {
          return Boolean(state.activeStroke);
        },
        // The narrow interface onto a stroke driven from outside drawing.js's own pointer
        // handling -- the harppi's marker-end drag (harppi.js's own handleDragStart/handleDrag/
        // handleDragEnd), which swings about the needle rather than following the pointer
        // directly, so it cannot reuse onPress/onDrag/onRelease as-is. Each is a thin,
        // guarded pass-through to the same pure core (beginStroke/appendPoint) a pointer-driven
        // stroke uses, onto the *active* layer in the *currently selected* colour, so Undo/Clear
        // and persistence treat the result exactly like any other stroke. A no-op (or false/null)
        // while the tool group is disabled or in hand mode -- the caller (harppi.js) is expected
        // to check `isMarkerActive()`/`selectedMarkerColor()` first, but these guard anyway (sane
        // values: never start or extend a stroke with no colour to draw it in).
        beginExternalStroke: function (point) {
          if (!state.enabled || !isAllowedColor(state.mode) || !isFinitePoint(point)) {
            return null;
          }
          state.activeStroke = beginStroke(state.store, state.mode, point);
          state.externalStroke = Boolean(state.activeStroke);
          redraw();
          return state.activeStroke;
        },
        // No point-thinning (appendPoint's `lastScreenPoint`/`newScreenPoint` omitted, which skips
        // it, per that function's own comment) -- the caller already paces the points it sends to
        // one per real pointer-move event, same as a pointer-driven stroke.
        extendExternalStroke: function (point) {
          if (!state.activeStroke || !isFinitePoint(point)) {
            return false;
          }
          var appended = appendPoint(state.activeStroke, point, null, null, 0);
          if (appended) {
            redraw();
          }
          return appended;
        },
        endExternalStroke: function () {
          state.externalStroke = false;
          if (state.activeStroke) {
            var finishedStroke = state.activeStroke;
            var finishedLayer = activeLayer(state.store);
            state.activeStroke = null;
            saveStrokes();
            if (state.missionKey && finishedLayer) {
              sendMissionOps([strokeAddOp(finishedLayer.id, finishedStroke)]);
            }
            redraw();
            maybeApplyDeferredMissionSnapshot();
          }
        },
        // U24 layer actions, each a thin, guarded pass-through to the pure core above -- a no-op
        // while the tool group is disabled, matching every other action this controller exposes.
        addLayer: function (name) {
          if (!state.enabled) {
            return null;
          }
          var layer = addLayer(state.store, name);
          activateTopVisible(state.store); // L4: a new layer is on top, so it is the one drawn on
          // L19 (user, 2026-12-10: "creatign new layer: sheet on effect for new layer"): a new
          // sheet slides on like any layer switched on.
          startRoll(layer, "on");
          saveStrokes();
          if (state.missionKey) {
            // The id/name sent are the store's own, already-minted/trimmed values, not the raw
            // `name` argument -- every other device must end up with exactly what this one has.
            sendMissionOps([{ op: "add_layer", layerId: layer.id, name: layer.name }]);
          }
          return layer;
        },
        // Active-layer selection is per-device and never synced (plan Decisions: "where does
        // *this* device's next stroke go" is a local UI cursor) -- no op is ever sent for it.
        selectLayer: function (layerId) {
          if (!state.enabled) {
            return false;
          }
          var changed = selectLayer(state.store, layerId);
          if (changed) {
            saveStrokes();
          }
          return changed;
        },
        // L11: rename a layer.
        renameLayer: function (layerId, name) {
          if (!state.enabled) {
            return false;
          }
          var changed = renameLayer(state.store, layerId, name);
          if (changed) {
            saveStrokes();
            if (state.missionKey) {
              var layer = findLayerById(state.store, layerId);
              if (layer) {
                sendMissionOps([{ op: "rename_layer", layerId: layerId, name: layer.name }]);
              }
            }
          }
          return changed;
        },
        // L6: move a layer in the paint order (array index, first = bottom).
        moveLayer: function (layerId, toIndex) {
          if (!state.enabled || state.activeStroke) {
            return false;
          }
          var changed = moveLayer(state.store, layerId, toIndex);
          if (changed) {
            activateTopVisible(state.store); // L4: the top-most on may have changed
            saveStrokes();
            if (state.missionKey) {
              sendMissionOps([{ op: "move_layer", layerId: layerId, toIndex: toIndex }]);
            }
            redraw();
          }
          return changed;
        },
        // L3: delete a layer and its lines.
        deleteLayer: function (layerId) {
          if (!state.enabled || state.activeStroke) {
            return false;
          }
          var doomed = null;
          state.store.layers.forEach(function (l) {
            if (l.id === layerId && (l.visible || rolls[l.id])) {
              doomed = l;
            }
          });
          var changed = deleteLayer(state.store, layerId);
          if (changed) {
            startRoll(doomed, "off"); // L9: a deleted layer rolls off too
            activateTopVisible(state.store); // L4
            saveStrokes();
            if (state.missionKey) {
              sendMissionOps([{ op: "delete_layer", layerId: layerId }]);
            }
            redraw();
          }
          return changed;
        },
        setLayerVisible: function (layerId, visible) {
          if (!state.enabled) {
            return false;
          }
          if (state.activeStroke) {
            return false;
          }
          var before = null;
          state.store.layers.forEach(function (l) {
            if (l.id === layerId) {
              before = l.visible;
            }
          });
          var changed = setLayerVisible(state.store, layerId, visible);
          if (changed && before !== Boolean(visible)) {
            state.store.layers.forEach(function (l) {
              if (l.id === layerId) {
                startRoll(l, visible ? "on" : "off"); // L9
              }
            });
          }
          if (changed && state.missionKey) {
            sendMissionOps([{ op: "set_layer_visible", layerId: layerId, visible: Boolean(visible) }]);
          }
          if (changed) {
            activateTopVisible(state.store); // L4
            saveStrokes();
            redraw();
          }
          return changed;
        },
        // Read-only layer summaries ({id, name, visible, active}, in layer order) for the page's
        // own layers-toolbar to render.
        getLayers: function () {
          return listLayers(state.store);
        }
      };
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = core;
  }
  if (typeof window !== "undefined") {
    window.PetrobrainDrawing = core;
  }
})();
