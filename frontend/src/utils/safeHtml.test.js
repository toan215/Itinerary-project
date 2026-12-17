import assert from "node:assert/strict";
import test from "node:test";
import { escapeHtml, safeImageUrl, splitBold } from "./safeHtml.js";

test("splitBold keeps markup as plain text", () => {
  assert.deepEqual(splitBold("a **b** <img src=x onerror=1>"), [
    { text: "a ", bold: false },
    { text: "b", bold: true },
    { text: " <img src=x onerror=1>", bold: false },
  ]);
});

test("splitBold leaves a lone ** as written", () => {
  assert.deepEqual(splitBold("2 ** 3"), [{ text: "2 ** 3", bold: false }]);
});

test("escapeHtml neutralises tags and quotes", () => {
  assert.equal(
    escapeHtml(`<img src="x" onerror='a'>&`),
    "&lt;img src=&quot;x&quot; onerror=&#39;a&#39;&gt;&amp;",
  );
});

test("escapeHtml turns missing values into an empty string", () => {
  assert.equal(escapeHtml(undefined), "");
  assert.equal(escapeHtml(null), "");
});

test("safeImageUrl only allows web addresses and cannot close url('')", () => {
  assert.equal(safeImageUrl("javascript:alert(1)"), "");
  assert.equal(safeImageUrl(undefined), "");
  assert.doesNotMatch(safeImageUrl(`https://a.test/x.png');"><b>`), /['"<>]/);
  assert.equal(safeImageUrl("https://a.test/a%20b.png"), "https://a.test/a%20b.png");
});
