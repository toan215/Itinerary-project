import test from "node:test";
import assert from "node:assert/strict";
import { boundsOf, clampPixelRatio, createLowFpsDetector } from "./mapView.js";

const feed = (detector, frameMs, count, start = 0) => {
  let low = false;
  for (let i = 0; i < count; i++) low = detector(start + i * frameMs) || low;
  return low;
};

test("clampPixelRatio never draws above 1.5x", () => {
  assert.equal(clampPixelRatio(1), 1);
  assert.equal(clampPixelRatio(3), 1.5);
  assert.equal(clampPixelRatio(undefined), 1);
});

test("low FPS is reported only after 3 seconds below 25", () => {
  assert.equal(feed(createLowFpsDetector(), 50, 40), false); // 20 FPS for 2 s
  assert.equal(feed(createLowFpsDetector(), 50, 70), true); // 20 FPS for 3.5 s
  assert.equal(feed(createLowFpsDetector(), 16, 600), false); // 60 FPS
});

test("pauses between movements are not counted as slow frames", () => {
  const detector = createLowFpsDetector();
  assert.equal(feed(detector, 16, 100), false);
  assert.equal(feed(detector, 2000, 10, 10000), false);
});

test("boundsOf returns west-south, east-north, or null", () => {
  assert.deepEqual(boundsOf([{ lat: 16.1, lng: 108.2 }, { lat: 16.0, lng: 108.3 }]), [[108.2, 16.0], [108.3, 16.1]]);
  assert.equal(boundsOf([]), null);
});
