"use strict";

// RC-2: freehand marker drawing over the 32m chart tier. Video game add-on context -- this is a
// browser drawing layer over DCS World's own RasterCharts, nothing here touches real hardware.
//
// Two layers in one file (plans/rc2-chart-drawing/plan.md):
//   - a pure core (stroke list, undo/clear, point thinning, screen-width maths, JSON
//     serialize/parse) with no DOM, exported for `node --test`;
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

  // Default/first layer id. Layer ids are never reused or renumbered within a store (matching
  // this project's own ID convention elsewhere); see nextLayerId below.
  var FIRST_LAYER_ID = "L1";

  function makeLayer(id, name) {
    return { id: id, name: name, visible: true, strokes: [] };
  }

  // U24: a store is a list of layers plus which one is active (new strokes, Undo and Clear all
  // act on the active layer only -- "drawing to top most active layer only", user 2026-12-08). A
  // fresh store always has exactly one layer, so beginStroke/undoStroke/clearStrokes never need to
  // special-case "no layer yet".
  function createStore() {
    var layer = makeLayer(FIRST_LAYER_ID, "Layer 1");
    return { layers: [layer], activeLayerId: layer.id };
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
  // never the layers themselves, so a caller cannot mutate `strokes` by holding this.
  function listLayers(store) {
    return store.layers.map(function (layer) {
      return {
        id: layer.id,
        name: layer.name,
        visible: layer.visible,
        active: layer.id === store.activeLayerId
      };
    });
  }

  // Starts a new stroke with its first point and appends it to the *active* layer (U24). Returns
  // the stroke (so the caller can keep appending to it while the pointer is down), or null if
  // there is no active layer, or the colour or point is not sane.
  function beginStroke(store, color, point) {
    var layer = activeLayer(store);
    if (!layer || !isAllowedColor(color) || !isFinitePoint(point)) {
      return null;
    }
    var stroke = { color: color, points: [[point[0], point[1]]] };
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

  // Defensively parses a raw `stroke.points`-shaped value (used both for a layer's own strokes and
  // for migrating a legacy bare-array value, below): an unknown colour or a non-finite point never
  // throws -- each bad stroke or point is dropped and parsing continues with whatever is left. A
  // stroke left with zero points is dropped entirely.
  function parseStrokeList(data) {
    if (!Array.isArray(data)) {
      return [];
    }
    var result = [];
    for (var i = 0; i < data.length; i++) {
      var stroke = data[i];
      if (!stroke || typeof stroke !== "object" || !isAllowedColor(stroke.color)) {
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
        result.push({ color: stroke.color, points: points });
      }
    }
    return result;
  }

  function serializeStore(store) {
    return JSON.stringify(store);
  }

  // Parses a sessionStorage value back into a store, defensively: absent, malformed JSON, the
  // wrong shape, an unknown layer id, or a non-finite point never throws -- each bad layer/stroke/
  // point is dropped and parsing continues with whatever is left; a value that ends up with no
  // layers at all falls back to a fresh store (createStore), never an empty layer list.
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
      return { layers: [layer], activeLayerId: layer.id };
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
        strokes: parseStrokeList(raw.strokes)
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
    return { layers: layers, activeLayerId: activeLayerId };
  }

  var core = {
    ALLOWED_COLORS: ALLOWED_COLORS,
    MARKER_WIDTH_CHART_PX: MARKER_WIDTH_CHART_PX,
    MIN_SCREEN_WIDTH_PX: MIN_SCREEN_WIDTH_PX,
    POINT_THIN_SCREEN_PX: POINT_THIN_SCREEN_PX,
    isFinitePoint: isFinitePoint,
    createStore: createStore,
    activeLayer: activeLayer,
    addLayer: addLayer,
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
    parseStore: parseStore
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
    // Returns a controller with one method, `onTierOpened(terrainKey, tier)`, for the caller to
    // invoke on every terrain/tier switch.
    core.createController = function (options) {
      var viewer = options.viewer;
      var viewerElement = options.viewerElement;
      var toolbarContainer = options.toolbarContainer;
      var canvas = options.canvas;
      var ctx = canvas.getContext("2d");

      var state = {
        enabled: false,
        mode: "hand", // "hand" | one of ALLOWED_COLORS
        spaceHeld: false,
        terrainKey: null,
        store: createStore(),
        activeStroke: null,
        lastScreenPoint: null,
        // Touch pointers currently down on the viewer, by pointerId, and whether the current
        // gesture has ever had two or more of them. A gesture that has is a pan/zoom, never a
        // drawing (user, 2026-12-08: "two finger tap, for zoom and pan, also leaves a drawing
        // dot -> should not").
        touchIds: {},
        multiTouch: false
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

      function loadStrokes(terrainKey) {
        var raw = null;
        try {
          raw = window.sessionStorage.getItem(storageKey(terrainKey));
        } catch (e) {
          raw = null;
        }
        state.store = raw ? parseStore(raw) : createStore();
      }

      function saveStrokes() {
        if (!state.terrainKey) {
          return;
        }
        try {
          window.sessionStorage.setItem(storageKey(state.terrainKey), serializeStore(state.store));
        } catch (e) {
          // sessionStorage unavailable (disabled) or full: strokes stay in memory for this tab
          // only, which is a quiet degradation of U4, not a thrown error.
        }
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

      function drawStroke(widthPx, stroke) {
        if (stroke.points.length === 0) {
          return;
        }
        ctx.strokeStyle = stroke.color;
        ctx.fillStyle = stroke.color;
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

      function redraw() {
        var dpr = resizeCanvas();
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        // Tier not 32m (not enabled), or the viewport has not finished opening yet (viewer.open()
        // returns before the "open" event -- see onTierOpened): nothing to draw this frame. A
        // later update-viewport/animation/resize call catches it up.
        if (!state.enabled || !viewer.viewport) {
          return;
        }
        ctx.save();
        ctx.scale(dpr, dpr);
        var widthPx = screenLineWidth(computeScale(), MARKER_WIDTH_CHART_PX, MIN_SCREEN_WIDTH_PX);
        // U24: every visible layer draws, in layer order; a hidden layer's strokes are skipped
        // entirely, not just dimmed.
        state.store.layers.forEach(function (layer) {
          if (!layer.visible) {
            return;
          }
          layer.strokes.forEach(function (stroke) {
            drawStroke(widthPx, stroke);
          });
        });
        ctx.restore();
      }

      function setButtonStates() {
        Array.prototype.forEach.call(toolbarContainer.children, function (btn) {
          var isActive =
            (btn.dataset.color && btn.dataset.color === state.mode) ||
            (btn.dataset.tool === "hand" && state.mode === "hand");
          btn.classList.toggle("active", Boolean(isActive));
          btn.disabled = !state.enabled;
        });
        toolbarContainer.classList.toggle("disabled", !state.enabled);
      }

      function setMode(mode) {
        state.mode = mode;
        applyDrawModeGestures(mode !== "hand");
        setButtonStates();
      }

      function isTypingTarget(element) {
        if (!element) {
          return false;
        }
        var tag = element.tagName;
        return tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA" || element.isContentEditable;
      }

      function onKeyDown(e) {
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

      // U25: a right-click (or any non-primary mouse button) never places a mark -- it only ever
      // switches to the hand tool (the page's own "contextmenu" listener, selectHand below). Touch
      // and pen have no secondary-button concept and are unaffected.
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
        var imagePoint = viewer.viewport.viewerElementToImageCoordinates(e.position);
        var point = [imagePoint.x, imagePoint.y];
        if (!isFinitePoint(point)) {
          return;
        }
        state.activeStroke = beginStroke(state.store, state.mode, point);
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
        if (appendPoint(state.activeStroke, point, state.lastScreenPoint, newScreen, POINT_THIN_SCREEN_PX)) {
          state.lastScreenPoint = newScreen;
          redraw();
        }
      }

      function onRelease() {
        if (state.activeStroke) {
          state.activeStroke = null;
          state.lastScreenPoint = null;
          saveStrokes();
          redraw();
        }
      }

      function buildToolbar() {
        toolbarContainer.innerHTML = "";
        ALLOWED_COLORS.forEach(function (color) {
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

        var handBtn = document.createElement("button");
        handBtn.type = "button";
        handBtn.className = "draw-tool-btn";
        handBtn.dataset.tool = "hand";
        handBtn.textContent = "Hand";
        handBtn.title = "Pan (leave draw mode)";
        handBtn.addEventListener("click", function () {
          if (state.enabled) {
            setMode("hand");
          }
        });
        toolbarContainer.appendChild(handBtn);

        var undoBtn = document.createElement("button");
        undoBtn.type = "button";
        undoBtn.className = "draw-tool-btn";
        undoBtn.textContent = "Undo";
        undoBtn.title = "Undo last stroke";
        undoBtn.addEventListener("click", function () {
          if (!state.enabled) {
            return;
          }
          undoStroke(state.store);
          state.activeStroke = null;
          saveStrokes();
          redraw();
        });
        toolbarContainer.appendChild(undoBtn);

        var clearBtn = document.createElement("button");
        clearBtn.type = "button";
        clearBtn.className = "draw-tool-btn";
        clearBtn.textContent = "Clear";
        clearBtn.title = "Clear all strokes";
        clearBtn.addEventListener("click", function () {
          if (!state.enabled) {
            return;
          }
          clearStrokes(state.store);
          state.activeStroke = null;
          saveStrokes();
          redraw();
        });
        toolbarContainer.appendChild(clearBtn);
      }

      buildToolbar();
      setButtonStates();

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
      viewerElement.addEventListener("pointerup", onTouchPointerUp, true);
      viewerElement.addEventListener("pointercancel", onTouchPointerUp, true);
      window.addEventListener("keydown", onKeyDown);
      window.addEventListener("keyup", onKeyUp);

      return {
        // Call on every terrain/tier open (U1): switches the sessionStorage bucket when the
        // terrain changed, and enables/disables the whole tool group depending on whether `tier`
        // is the 32m tier.
        onTierOpened: function (terrainKey, tier) {
          if (state.terrainKey !== terrainKey) {
            state.terrainKey = terrainKey;
            loadStrokes(terrainKey);
          }
          state.enabled = tier === "32m";
          if (!state.enabled) {
            state.activeStroke = null;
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
        // Whether the whole draw/layers tool group is currently interactive (tier === 32m) -- for
        // the page's own layers-toolbar UI to disable its controls in step with the rest of the
        // draw toolbar.
        isEnabled: function () {
          return state.enabled;
        },
        // U24 layer actions, each a thin, guarded pass-through to the pure core above -- a no-op
        // while the tool group is disabled, matching every other action this controller exposes.
        addLayer: function (name) {
          if (!state.enabled) {
            return null;
          }
          var layer = addLayer(state.store, name);
          saveStrokes();
          return layer;
        },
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
        setLayerVisible: function (layerId, visible) {
          if (!state.enabled) {
            return false;
          }
          var changed = setLayerVisible(state.store, layerId, visible);
          if (changed) {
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
