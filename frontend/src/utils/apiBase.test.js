import assert from "node:assert/strict";
import { test } from "node:test";

import { resolveBaseUrl } from "./apiBase.js";

test("VITE_API_URL wins and loses its trailing slash", () => {
  const env = { VITE_API_URL: "https://api.example.com/", DEV: true };

  assert.equal(resolveBaseUrl(env), "https://api.example.com");
});

test("the dev server calls the local backend", () => {
  assert.equal(resolveBaseUrl({ DEV: true }), "http://127.0.0.1:8000");
});

test("a production build calls its own origin", () => {
  assert.equal(resolveBaseUrl({ DEV: false }), "");
});
