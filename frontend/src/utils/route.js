// Pure route helpers: no network and no React, so they run under `node --test`.

// GraphHopper's free plan accepts at most this many points per request.
export const MAX_POINTS_PER_REQUEST = 5;

const toPosition = (source) => {
  const { lat, lng } = source ?? {};
  if (lat === "" || lng === "" || lat == null || lng == null) return null;
  const position = { lat: Number(lat), lng: Number(lng) };
  return Number.isFinite(position.lat) && Number.isFinite(position.lng) ? position : null;
};

/** The coordinates of an itinerary stop or plan item, whatever shape it has. */
export const stopPosition = (stop) =>
  toPosition(stop?.snapshot) ??
  toPosition(stop?.destination) ??
  toPosition(stop?.location) ??
  toPosition(stop?.destination?.location);

export const toWaypoints = (stops) => stops.map(stopPosition).filter(Boolean);

/** Straight-line distance in metres. */
export const haversineMeters = (a, b) => {
  const rad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * rad;
  const dLng = (b.lng - a.lng) * rad;
  const h =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLng / 2) ** 2;
  return 2 * 6371000 * Math.asin(Math.sqrt(h));
};

/** Consecutive chunks that share their end points, so the legs join up. */
export const splitRoute = (points, size = MAX_POINTS_PER_REQUEST) => {
  const chunks = [];
  for (let start = 0; start < points.length - 1; start += size - 1) {
    chunks.push(points.slice(start, start + size));
  }
  return chunks;
};

/** Joins GraphHopper paths of consecutive chunks into one. */
export const mergePaths = (paths) => {
  const boxes = paths.map((path) => path.bbox).filter(Boolean);
  const sum = (key) => paths.reduce((total, path) => total + (path[key] ?? 0), 0);

  return {
    coordinates: paths.flatMap((path, i) => path.points.coordinates.slice(i ? 1 : 0)),
    distance: sum("distance"),
    time: sum("time"),
    ascend: sum("ascend"),
    descend: sum("descend"),
    bbox: boxes.length
      ? [
          Math.min(...boxes.map((box) => box[0])),
          Math.min(...boxes.map((box) => box[1])),
          Math.max(...boxes.map((box) => box[2])),
          Math.max(...boxes.map((box) => box[3])),
        ]
      : undefined,
  };
};

const pathLength = (points, order) =>
  order.slice(1).reduce((total, index, i) => total + haversineMeters(points[order[i]], points[index]), 0);

/**
 * Visiting order that starts at the first point: nearest neighbour, then 2-opt.
 * Points without coordinates keep their relative order at the end.
 */
export const optimizeOrder = (points) => {
  const positions = points.map(toPosition);
  const located = positions.map((_, i) => i).filter((i) => positions[i]);
  const missing = positions.map((_, i) => i).filter((i) => !positions[i]);

  const order = located.slice(0, 1);
  const rest = located.slice(1);
  while (rest.length) {
    const from = positions[order.at(-1)];
    let nearest = 0;
    for (let i = 1; i < rest.length; i++) {
      if (haversineMeters(from, positions[rest[i]]) < haversineMeters(from, positions[rest[nearest]])) {
        nearest = i;
      }
    }
    order.push(...rest.splice(nearest, 1));
  }

  // 2-opt: reverse a segment whenever that makes the path shorter.
  let best = pathLength(positions, order);
  let improved = true;
  while (improved) {
    improved = false;
    for (let i = 1; i < order.length - 1; i++) {
      for (let j = i + 1; j < order.length; j++) {
        const candidate = [...order.slice(0, i), ...order.slice(i, j + 1).reverse(), ...order.slice(j + 1)];
        const length = pathLength(positions, candidate);
        if (length < best - 0.01) {
          order.splice(0, order.length, ...candidate);
          best = length;
          improved = true;
        }
      }
    }
  }

  return { order: [...order, ...missing], distance: best };
};
