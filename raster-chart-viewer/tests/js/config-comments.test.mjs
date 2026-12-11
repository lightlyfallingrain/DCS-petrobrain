// RC-3 (U29): unit tests for config-comments.js -- comment stripping for tools-config.json.
// Video game add-on context -- a browser viewer for DCS World's own RasterCharts.
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";

const require = createRequire(import.meta.url);
const { stripJsonComments, parseCommentedJson } = require("../../static/config-comments.js");
const ruler = require("../../static/ruler.js");
const harppi = require("../../static/harppi.js");

test("block and line comments are removed", () => {
  const text = '/* doc\n  more */\n{ "a": 1, // note\n "b": /* inline */ 2 }';
  assert.deepEqual(parseCommentedJson(text), { a: 1, b: 2 });
});

test("comment markers inside strings are kept", () => {
  const text = '{ "name": "a // b /* c */ d", "q": "say \\"//\\" " }';
  assert.deepEqual(parseCommentedJson(text), { name: "a // b /* c */ d", q: 'say "//" ' });
});

test("line count is preserved so parse errors point at the right line", () => {
  const text = "/* one\ntwo\nthree */\n{}";
  assert.equal(stripJsonComments(text).split("\n").length, 4);
});

test("an unterminated block comment is an error, not silently ignored", () => {
  assert.throws(() => parseCommentedJson('{ "a": 1 } /* oops'), /unterminated/);
});

test("plain JSON parses unchanged", () => {
  assert.deepEqual(parseCommentedJson('{"rulers":[{"length_km":10}]}'), { rulers: [{ length_km: 10 }] });
});

test("the shipped tools-config.json parses and both tools validate", () => {
  const text = readFileSync(new URL("../../static/tools-config.json", import.meta.url), "utf8");
  const config = parseCommentedJson(text);
  assert.equal(ruler.rulerSpecFromConfig(config).error, null);
  assert.equal(harppi.harppiSpecFromConfig(config).error, null);
});
