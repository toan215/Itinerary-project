import test from "node:test";
import assert from "node:assert/strict";
import { mergePaths, optimizeOrder, splitRoute, stopPosition, toWaypoints } from "./route.js";

const point = (i) => ({ lat: 16.06, lng: 108.2 + i * 0.01 });

test("stopPosition reads every stop shape and rejects missing coordinates", () => {
  assert.deepEqual(stopPosition({ snapshot: { lat: 16, lng: 108 } }), { lat: 16, lng: 108 });
  assert.deepEqual(stopPosition({ destination: { lat: "16", lng: "108" } }), { lat: 16, lng: 108 });
  assert.deepEqual(stopPosition({ location: { lat: 16, lng: 108 } }), { lat: 16, lng: 108 });
  assert.deepEqual(stopPosition({ destination: { location: { lat: 16, lng: 108 } } }), { lat: 16, lng: 108 });
  assert.equal(stopPosition({ destination: { name: "No coordinates" } }), null);
  assert.equal(stopPosition({ snapshot: { lat: "", lng: "" } }), null);
});

test("toWaypoints skips stops without coordinates", () => {
  assert.equal(toWaypoints([{ location: point(0) }, {}, { location: point(1) }]).length, 2);
});

test("splitRoute keeps every request within 5 points and joins the chunks", () => {
  const points = Array.from({ length: 12 }, (_, i) => point(i));
  const chunks = splitRoute(points);
  assert.ok(chunks.every((chunk) => chunk.length >= 2 && chunk.length <= 5));
  chunks.slice(1).forEach((chunk, i) => assert.equal(chunk[0], chunks[i].at(-1)));
  assert.equal(chunks.flatMap((c, i) => (i ? c.slice(1) : c)).length, 12);
  assert.equal(splitRoute(points.slice(0, 5)).length, 1);
  assert.equal(splitRoute(points.slice(0, 6)).length, 2);
  assert.deepEqual(splitRoute([point(0)]), []);
});

test("mergePaths joins geometry once and adds up distance and time", () => {
  const path = (coordinates, bbox) => ({ points: { type: "LineString", coordinates }, distance: 100, time: 1000, bbox });
  const merged = mergePaths([
    path([[108, 16], [108.1, 16]], [108, 16, 108.1, 16]),
    path([[108.1, 16], [108.2, 16.1]], [108.1, 16, 108.2, 16.1]),
  ]);
  assert.deepEqual(merged.coordinates, [[108, 16], [108.1, 16], [108.2, 16.1]]);
  assert.equal(merged.distance, 200);
  assert.equal(merged.time, 2000);
  assert.deepEqual(merged.bbox, [108, 16, 108.2, 16.1]);
});

test("optimizeOrder sorts 7 shuffled points on a line and keeps the first", () => {
  const shuffled = [0, 4, 2, 6, 1, 5, 3].map(point);
  const { order, distance } = optimizeOrder(shuffled);
  assert.equal(order[0], 0);
  assert.deepEqual(order.map((i) => shuffled[i].lng), [0, 1, 2, 3, 4, 5, 6].map((i) => point(i).lng));
  assert.ok(distance > 6000 && distance < 7000, `distance ${distance}`);
});

test("optimizeOrder reports a real distance for two points", () => {
  assert.ok(optimizeOrder([point(0), point(1)]).distance > 1000);
});

test("optimizeOrder keeps places without coordinates at the end", () => {
  const { order, distance } = optimizeOrder([point(0), { name: "?" }, point(1)]);
  assert.deepEqual(order, [0, 2, 1]);
  assert.ok(Number.isFinite(distance));
});
