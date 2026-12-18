// Settings and performance rules of the 3D map, kept free of React and MapLibre.

export const MAP_STYLE = "https://tiles.openfreemap.org/styles/liberty";

// Mapterhorn has no tiles above zoom 12 around Da Nang; without maxzoom the map
// asks for deeper ones and gets hundreds of 404s.
export const TERRAIN_SOURCE = {
  type: "raster-dem",
  tiles: ["https://tiles.mapterhorn.com/{z}/{x}/{y}.webp"],
  encoding: "terrarium",
  tileSize: 512,
  maxzoom: 12,
  attribution: '<a href="https://mapterhorn.com/attribution">© Mapterhorn</a>',
};

export const MAX_PITCH = 65;
export const PITCH_3D = 60;

export const clampPixelRatio = (ratio) => Math.min(ratio || 1, 1.5);

/**
 * Feed it the time of every frame drawn while the map moves. Returns true once the
 * frame rate stayed below `minFps` for `windowMs`. A gap over `maxGapMs` is a
 * pause or a throttled tab, not a slow frame, and starts the count again.
 */
export const createLowFpsDetector = ({ minFps = 25, windowMs = 3000, maxGapMs = 500 } = {}) => {
  let previous = null;
  let elapsed = 0;
  let frames = 0;

  return (time) => {
    const gap = previous === null ? null : time - previous;
    previous = time;
    if (gap === null) return false;
    if (gap > maxGapMs) {
      elapsed = 0;
      frames = 0;
      return false;
    }

    elapsed += gap;
    frames += 1;
    if (elapsed < windowMs) return false;

    const low = (frames * 1000) / elapsed < minFps;
    elapsed = 0;
    frames = 0;
    return low;
  };
};

/** [[west, south], [east, north]] around the points, or null when there are none. */
export const boundsOf = (points) => {
  if (!points.length) return null;
  const lngs = points.map((point) => point.lng);
  const lats = points.map((point) => point.lat);
  return [
    [Math.min(...lngs), Math.min(...lats)],
    [Math.max(...lngs), Math.max(...lats)],
  ];
};
