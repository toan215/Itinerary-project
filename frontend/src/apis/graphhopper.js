import { mergePaths, splitRoute } from "../utils/route";

const GRAPHHOPPER_API_KEY = import.meta.env.VITE_GRAPHHOPPER_API_KEY;
const BASE_URL = "https://graphhopper.com/api/1";

const fetchPath = async (points, vehicle, locale) => {
  const params = new URLSearchParams({
    key: GRAPHHOPPER_API_KEY,
    profile: vehicle,
    locale,
    instructions: false,
    points_encoded: false, // Get raw coordinates
  });
  points.forEach(({ lat, lng }) => params.append("point", `${lat},${lng}`));

  const response = await fetch(`${BASE_URL}/route?${params}`);
  const data = await response.json();
  if (!response.ok || !data.paths?.length) {
    throw new Error(`GraphHopper API error: ${data.message || response.statusText}`);
  }
  return data.paths[0];
};

/**
 * Route through the waypoints as a GeoJSON FeatureCollection, or null.
 * Long routes are requested in chunks; if one chunk fails there is no route.
 * @param {Array<{lat: number, lng: number}>} waypoints
 * @param {string} vehicle - GraphHopper profile (car, bike, foot).
 */
export const getRoute = async (waypoints, vehicle = "car", options = {}) => {
  if (!GRAPHHOPPER_API_KEY) {
    console.error("GraphHopper API key is missing. Set VITE_GRAPHHOPPER_API_KEY in .env");
    return null;
  }
  if (waypoints.length < 2) return null;

  try {
    const paths = [];
    // One after another: the free plan also limits requests per minute.
    for (const chunk of splitRoute(waypoints)) {
      paths.push(await fetchPath(chunk, vehicle, options.locale || "en"));
    }
    const route = mergePaths(paths);

    return {
      type: "FeatureCollection",
      features: [
        {
          type: "Feature",
          geometry: { type: "LineString", coordinates: route.coordinates },
          properties: {
            distance: route.distance, // metres
            time: route.time / 1000, // seconds
            ascend: route.ascend,
            descend: route.descend,
          },
        },
      ],
      bbox: route.bbox, // [minLon, minLat, maxLon, maxLat]
    };
  } catch (error) {
    console.error("Error fetching route from GraphHopper:", error);
    return null;
  }
};
