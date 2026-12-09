// RC-3 (U29): tools-config.json carries its own documentation as comments (user, 2026-12-09:
// "I'd need to see the rules and available config options in the config file itself as a block
// comment documentation"). Plain JSON has no comments, so the page strips /* block */ and
// // line comments before JSON.parse. Comment markers inside quoted strings are kept. An
// unterminated block comment is an error, so a half-edited file is reported rather than read
// silently as something else. Video game add-on context -- this is a browser viewer for DCS
// World's own RasterCharts, nothing here touches real hardware.
(function () {
  "use strict";

  function stripJsonComments(text) {
    var out = "";
    var i = 0;
    var n = text.length;
    var inString = false;
    while (i < n) {
      var c = text[i];
      if (inString) {
        out += c;
        if (c === "\\" && i + 1 < n) {
          out += text[i + 1];
          i += 2;
          continue;
        }
        if (c === '"') {
          inString = false;
        }
        i += 1;
        continue;
      }
      if (c === '"') {
        inString = true;
        out += c;
        i += 1;
        continue;
      }
      if (c === "/" && text[i + 1] === "*") {
        var end = text.indexOf("*/", i + 2);
        if (end < 0) {
          throw new Error("unterminated /* comment");
        }
        // Keep the line breaks so JSON.parse's error positions still point at the right line.
        out += text.slice(i, end + 2).replace(/[^\n]/g, " ");
        i = end + 2;
        continue;
      }
      if (c === "/" && text[i + 1] === "/") {
        while (i < n && text[i] !== "\n") {
          out += " ";
          i += 1;
        }
        continue;
      }
      out += c;
      i += 1;
    }
    return out;
  }

  function parseCommentedJson(text) {
    return JSON.parse(stripJsonComments(text));
  }

  var api = { stripJsonComments: stripJsonComments, parseCommentedJson: parseCommentedJson };
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    window.PetrobrainConfigComments = api;
  }
})();
