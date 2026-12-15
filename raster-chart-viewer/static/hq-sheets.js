"use strict";

// HQ chart layers (plan Stage 4, [[RC-4]]). Video game add-on context -- this lays a transparent
// sheet from the (future) Mission Interpreter over DCS World's own RasterCharts in the browser;
// nothing here touches real hardware.
//
// Two layers, same split as drawing.js/wheel-pan.js:
//   - a pure core (`parseServerSheets`, `mergeSheets`) with no DOM, exported for `node --test`.
//     It validates the server's own `GET .../sheets` JSON with its own copy of drawing.js's mark
//     rules (colour allow-list, the three mark kinds, finite points/sizes) rather than requiring
//     drawing.js cross-module -- the same choice chart-tools.js made for its own geometry
//     duplication (drawing.js's own module comment on `HQ_MARK_KINDS`), so this file's tests stay
//     independent of drawing.js's.
//   - a DOM wiring layer on top (`createController`): polls the server for the open terrain while
//     its tier is 32m, and does the actual store mutation through drawingController's own narrow
//     door (`hqMergeTarget`/`finishHqMerge`/`hasActiveStroke`) rather than touching the store
//     directly -- `mergeSheets` only ever receives a store this module was handed, never one it
//     reaches for on its own.
(function () {
  "use strict";

  function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  function isPositiveFinite(value) {
    return isFiniteNumber(value) && value > 0;
  }

  function isFinitePoint(point) {
    return Array.isArray(point) && point.length === 2 && isFiniteNumber(point[0]) && isFiniteNumber(point[1]);
  }

  // Mirrors drawing.js's own ALLOWED_COLORS/HQ_MARK_KINDS -- see this file's module comment for
  // why duplicated rather than required.
  var ALLOWED_COLORS = ["red", "blue", "black"];
  var HQ_MARK_KINDS = ["circle", "polyline", "text"];
  // Named fills under a closed polyline (MI-B12, 2026-12-16: "dark grey transparent bg to those
  // boxes so that they are easier to read"); mirrors `sheets.ALLOWED_FILLS`. An unknown name
  // drops the whole mark, like an unknown colour.
  var HQ_FILLS = ["backdrop"];

  function isAllowedColor(color) {
    return ALLOWED_COLORS.indexOf(color) !== -1;
  }

  // One mark from the wire, defensively (mirrors drawing.js's own `parseOneHqMark`): an unknown
  // kind/colour, a non-finite point/size, or (for a polyline) any bad point drops the whole mark.
  // Field names stay the server's own snake_case (`radius_px`/`width_px`/`size_px`), matching
  // drawing.js's own `parseOneHqMark` exactly: the layer this builds is later serialized straight
  // back out by drawing.js's `serializeStore` (plain `JSON.stringify`) and re-parsed by its
  // `parseStore` on a page reload, so the two modules' mark shape has to agree -- a camelCase
  // rename here that drawing.js's own parser does not also expect silently drops every HQ mark's
  // radius/width/size on the next reload (found when this module's own round-trip test failed).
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

  // One sheet from `GET .../sheets`'s `sheets` array: an unknown/absent `id` drops the whole
  // sheet (it can never be recorded in `hqSeen` or merged); `marks_px` is defensively parsed mark
  // by mark like everything else here, so a sheet with some bad marks still arrives with the rest.
  function parseServerSheet(raw) {
    if (!raw || typeof raw !== "object" || typeof raw.id !== "string" || raw.id === "") {
      return null;
    }
    return {
      id: raw.id,
      name: typeof raw.name === "string" && raw.name !== "" ? raw.name : raw.id,
      marks: parseHqMarks(raw.marks_px)
    };
  }

  function parseServerSheets(raw) {
    if (!Array.isArray(raw)) {
      return [];
    }
    var result = [];
    for (var i = 0; i < raw.length; i++) {
      var sheet = parseServerSheet(raw[i]);
      if (sheet) {
        result.push(sheet);
      }
    }
    return result;
  }

  // The next unused "L<n>" id in `store` -- duplicated from drawing.js's own `nextLayerId` (same
  // module-boundary reasoning as the mark parsing above): minting reads only the store it is
  // handed, so it stays correct regardless of which module added the existing layers.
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

  // Merges newly-published sheets from the server into `store`, mutating it in place. U2 (user
  // decision, 2026-12-10): each arriving sheet goes to the *bottom* of the layer stack (index 0 --
  // L6's own paint order is bottom-first), starts visible, and never becomes the active/pen
  // layer, so it never steals where the next stroke lands. U4: a sheet already in `store.hqSeen`
  // (because this tab merged it before, however it was later binned) never reappears here --
  // binning stops *delivery*, never what a tab already drew.
  //
  // `serverSheets` is the raw `sheets` array from the wire; parsed defensively here rather than by
  // the caller, so a malformed entry can never produce a half-built layer.
  function mergeSheets(store, serverSheets) {
    if (!store || !Array.isArray(store.layers) || !Array.isArray(serverSheets)) {
      return { added: [] };
    }
    if (!Array.isArray(store.hqSeen)) {
      store.hqSeen = [];
    }
    var added = [];
    var sheets = parseServerSheets(serverSheets);
    sheets.forEach(function (sheet) {
      if (store.hqSeen.indexOf(sheet.id) !== -1) {
        return;
      }
      var layer = {
        id: nextLayerId(store),
        name: sheet.name,
        visible: true,
        strokes: [],
        hq: { sheetId: sheet.id, marks: sheet.marks }
      };
      store.layers.unshift(layer);
      store.hqSeen.push(sheet.id);
      added.push(layer.id);
    });
    return { added: added };
  }

  var core = {
    parseServerSheets: parseServerSheets,
    mergeSheets: mergeSheets
  };

  // DOM wiring. Guarded so this file loads cleanly under `node --test` (no `document`/`window`),
  // same convention as every other module here.
  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // First cut, by eye -- a sheet reaching a cockpit via the Mission Interpreter is not
    // time-critical the way a pointer gesture is; retune if a live check finds it too slow or too
    // chatty. Plain literal: this subproject has no tuning mechanism (root CLAUDE.md, "Behaviour-
    // affecting constants"), and a poll period is this module's own internal cadence, not
    // something a pilot would want to dial in-flight.
    var POLL_INTERVAL_MS = 5000;

    // Wires the HQ-sheet poll loop onto an already-built drawingController. `options`:
    //   drawingController -- for hqMergeTarget()/finishHqMerge()/hasActiveStroke() (drawing.js's
    //                        own narrow door onto the store, see that module's comment).
    //   missionKey        -- RC-5 Stage 4: the validated 12-hex mission key (index.html's own
    //                        MISSION_KEY), or null/absent in standalone mode. HQ sheets are kept
    //                        per mission now, not per terrain -- with no key, the poll never runs
    //                        at all (there is nowhere to poll), same as before any terrain opened.
    //   onLayersAdded     -- optional; called after a merge that added at least one layer.
    //   baseUrl           -- optional; defaults to the page's own origin (a bare path).
    // Returns a controller with `onTierOpened(terrainKey, tier)`, the same convention every other
    // controller on this page uses.
    core.createController = function (options) {
      var drawingController = options.drawingController;
      var baseUrl = options.baseUrl || "";
      var missionKey =
        typeof options.missionKey === "string" && options.missionKey !== ""
          ? options.missionKey
          : null;
      var enabled = false;
      var sinceRevision = 0;

      function applyResult(data) {
        if (!data || !isFiniteNumber(data.revision)) {
          return; // sane values: a malformed/non-finite revision is never acted on
        }
        if (!Array.isArray(data.sheets)) {
          sinceRevision = data.revision; // unchanged since last poll -- nothing to merge
          return;
        }
        // Plan Stage 4: defer while a stroke is in progress, so a new layer is never inserted
        // mid-draw. `since` is left unchanged, so the next tick re-fetches the same full list.
        if (!drawingController || drawingController.hasActiveStroke()) {
          return;
        }
        var store = drawingController.hqMergeTarget();
        if (!store) {
          return;
        }
        var result = mergeSheets(store, data.sheets);
        drawingController.finishHqMerge(result.added);
        if (result.added.length && options.onLayersAdded) {
          options.onLayersAdded(); // the page's layer tabs: nothing else redraws them on arrival
        }
        sinceRevision = data.revision;
      }

      function poll() {
        if (!enabled || !missionKey) {
          return;
        }
        var url =
          baseUrl +
          "/api/v1/missions/" +
          encodeURIComponent(missionKey) +
          "/sheets?since=" +
          encodeURIComponent(String(sinceRevision));
        fetch(url)
          .then(function (resp) {
            return resp.ok ? resp.json() : null;
          })
          .then(function (data) {
            if (data) {
              applyResult(data);
            }
          })
          .catch(function () {
            // A LAN hiccup or a malformed response: try again next tick, never surface to the
            // player -- the chart itself is still fully usable without HQ sheets.
          });
      }

      setInterval(poll, POLL_INTERVAL_MS);

      return {
        // Call on every terrain/tier open, the same convention drawingController/ruler/harppi/
        // rose already use. `terrainKey` is no longer part of the poll URL (RC-5: sheets are kept
        // per mission, and the mission key is fixed for the page's whole lifetime, read once by
        // index.html) -- only `tier` still matters here.
        onTierOpened: function (terrainKey, tier) {
          enabled = tier === "32m" && missionKey !== null;
        }
      };
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = core;
  }
  if (typeof window !== "undefined") {
    window.PetrobrainHqSheets = core;
  }
})();
