import assert from "node:assert/strict";
import test from "node:test";
import { toApiError } from "./apiError.js";

const axiosError = (status, detail) => {
  const error = new Error(`Request failed with status code ${status}`);
  error.response = { status, data: { detail } };
  return error;
};

test("no response means the server was not reached", () => {
  const error = toApiError(new Error("Network Error"));
  assert.match(error.message, /Không kết nối được/);
  assert.equal(error.status, undefined);
});

test("server failures never show internal details", () => {
  const error = toApiError(axiosError(500, "Database error: relation does not exist"));
  assert.equal(error.status, 500);
  assert.doesNotMatch(error.message, /Database/);
  assert.match(error.message, /Máy chủ/);
});

test("401 asks the user to sign in", () => {
  assert.match(toApiError(axiosError(401, "Sign in required")).message, /đăng nhập/);
});

test("other client errors show the server's reason", () => {
  assert.equal(toApiError(axiosError(404, "Itinerary not found")).message, "Itinerary not found");
});

test("validation lists are joined", () => {
  const error = toApiError(axiosError(422, [{ msg: "too small" }, { msg: "required" }]));
  assert.equal(error.message, "too small, required");
});

test("keeps the response for callers that need it", () => {
  assert.equal(toApiError(axiosError(403, "No")).response.status, 403);
});
