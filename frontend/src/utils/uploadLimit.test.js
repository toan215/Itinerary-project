import test from "node:test";
import assert from "node:assert/strict";
import { assertUploadable, MAX_UPLOAD_BYTES } from "./uploadLimit.js";

test("accepts a photo at the limit", () => {
  assert.doesNotThrow(() => assertUploadable({ size: MAX_UPLOAD_BYTES }));
});

test("refuses a photo the server cannot receive, and says why", () => {
  assert.throws(() => assertUploadable({ size: MAX_UPLOAD_BYTES + 1 }), /4MB/);
});
