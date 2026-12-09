// RC-3 tool wear (T24, user 2026-12-10: "make the tools themselvel look 70's soviet and
// used/weathered. both in toolbox and on map"). DCS World video game add-on.
//
// One procedurally made, repeating texture of scratches, scuffs, specks and stains, laid over a
// tool's body under its markings. The texture is fixed to the tool (it moves and turns with it),
// so the wear reads as part of the object rather than a screen overlay. Browser only; no image
// files. Shared by ruler.js, harppi.js and rose.js.
(function () {
  "use strict";

  var TILE_PX = 256;
  var tiles = {}; // kind -> canvas

  // A small deterministic PRNG, so the wear is the same on every load.
  function prng(seed) {
    var s = seed >>> 0;
    return function () {
      s = (s * 1664525 + 1013904223) >>> 0;
      return s / 4294967296;
    };
  }

  // kind "plastic": pale scratches and dark grime for celluloid; "metal": fine bright scratches
  // and dark tarnish spots for nickel.
  function tile(kind) {
    if (tiles[kind]) {
      return tiles[kind];
    }
    var c = document.createElement("canvas");
    c.width = TILE_PX;
    c.height = TILE_PX;
    var g = c.getContext("2d");
    var rnd = prng(kind === "metal" ? 4242 : 1977);
    var metal = kind === "metal";
    var i;
    // Every mark is drawn at the nine tile offsets, so anything crossing an edge wraps round and
    // the repeat has no seams.
    function wrapped(draw) {
      for (var ox = -TILE_PX; ox <= TILE_PX; ox += TILE_PX) {
        for (var oy = -TILE_PX; oy <= TILE_PX; oy += TILE_PX) {
          g.save();
          g.translate(ox, oy);
          draw();
          g.restore();
        }
      }
    }
    // Stains / tarnish blotches.
    for (i = 0; i < 9; i++) {
      var x = rnd() * TILE_PX;
      var y = rnd() * TILE_PX;
      var r = 14 + rnd() * 40;
      var grad = g.createRadialGradient(x, y, 0, x, y, r);
      grad.addColorStop(0, metal ? "rgba(70, 60, 40, 0.16)" : "rgba(120, 85, 30, 0.10)");
      grad.addColorStop(1, "rgba(0, 0, 0, 0)");
      wrapped(function () {
        g.fillStyle = grad;
        g.fillRect(x - r, y - r, 2 * r, 2 * r);
      });
    }
    // Scratches: mostly pale, some dark, in loose families of directions like real use.
    g.lineCap = "round";
    for (i = 0; i < 70; i++) {
      var sx = rnd() * TILE_PX;
      var sy = rnd() * TILE_PX;
      var ang = (rnd() < 0.6 ? 0.15 : 1.3) + (rnd() - 0.5) * 0.8;
      var len = 6 + rnd() * (rnd() < 0.15 ? 90 : 35);
      var light = rnd() < 0.7;
      g.strokeStyle = light
        ? "rgba(255, 252, 240, " + (0.18 + rnd() * 0.3).toFixed(2) + ")"
        : "rgba(50, 35, 15, " + (0.12 + rnd() * 0.18).toFixed(2) + ")";
      g.lineWidth = 0.4 + rnd() * 0.8;
      var cx1 = sx + Math.cos(ang) * len * 0.5 + (rnd() - 0.5) * 4;
      var cy1 = sy + Math.sin(ang) * len * 0.5 + (rnd() - 0.5) * 4;
      var ex = sx + Math.cos(ang) * len;
      var ey = sy + Math.sin(ang) * len;
      wrapped(function () {
        g.beginPath();
        g.moveTo(sx, sy);
        g.quadraticCurveTo(cx1, cy1, ex, ey);
        g.stroke();
      });
    }
    // Specks of grime.
    for (i = 0; i < 260; i++) {
      g.fillStyle = rnd() < 0.75 ? "rgba(40, 28, 10, 0.22)" : "rgba(255, 250, 235, 0.25)";
      var d = 0.5 + rnd() * 1.3;
      g.fillRect(rnd() * TILE_PX, rnd() * TILE_PX, d, d);
    }
    tiles[kind] = c;
    return c;
  }

  // Fills the current path (the caller builds it) with the wear of `kind`, fixed to a frame at
  // screen point (x, y) turned by `angleRad`, one tile spanning `tileScreenPx` screen px (kept
  // at least a minimum so a zoomed-out tool does not turn into noise). `strength` 0..1.
  var MIN_TILE_SCREEN_PX = 90;
  function fillPath(ctx, kind, x, y, angleRad, tileScreenPx, strength) {
    if (typeof document === "undefined" || !(strength > 0)) {
      return;
    }
    var pattern = ctx.createPattern(tile(kind), "repeat");
    if (!pattern) {
      return;
    }
    var s = Math.max(tileScreenPx, MIN_TILE_SCREEN_PX) / TILE_PX;
    if (typeof DOMMatrix === "function" && pattern.setTransform) {
      // The pattern lives in the context's current user space; the canvas transform at draw time
      // is applied on top, so this frame is relative to whatever the caller has set.
      pattern.setTransform(new DOMMatrix().translateSelf(x, y).rotateSelf((angleRad * 180) / Math.PI).scaleSelf(s, s));
    }
    ctx.save();
    ctx.globalAlpha *= Math.min(1, strength);
    ctx.fillStyle = pattern;
    ctx.fill();
    ctx.restore();
  }

  // The 70s drafting lettering for numbers on the tools: a narrow, slanted sans like the
  // stencil-and-pen lettering on Soviet drafting kit, from the machine's own fonts.
  var FONT_FAMILY = '"Arial Narrow", "Liberation Sans Narrow", "Roboto Condensed", "Helvetica Neue", sans-serif';
  function font(sizePx, bold) {
    return "italic " + (bold ? "bold " : "") + sizePx.toFixed(1) + "px " + FONT_FAMILY;
  }

  var api = { fillPath: fillPath, font: font, TILE_PX: TILE_PX };
  if (typeof window !== "undefined") {
    window.PetrobrainWear = api;
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
})();
