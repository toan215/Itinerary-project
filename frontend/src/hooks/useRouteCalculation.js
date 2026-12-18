import { useEffect } from "react";
import { getRoute } from "../apis/graphhopper";
import useItineraryStore from "../stores/useItineraryStore";
import { toWaypoints } from "../utils/route";

/**
 * Recalculates a day's route when the coordinates of its stops change.
 * @param {number} dayIndex - Index of the day
 * @param {Array} stops - Stops to route through, in order
 * @returns {{routeData: Object|null}} The route, or null with fewer than 2 located stops
 */
const useRouteCalculation = (dayIndex, stops) => {
  const updateRouteData = useItineraryStore((state) => state.updateRouteData);
  const routeData = useItineraryStore((state) => state.routeCache[dayIndex]?.data ?? null);
  // A string, so a new array with the same places does not fetch again.
  const key = JSON.stringify(toWaypoints(stops));

  useEffect(() => {
    const waypoints = JSON.parse(key);
    if (waypoints.length < 2) return undefined;

    let cancelled = false;
    const timeout = setTimeout(async () => {
      const route = await getRoute(waypoints);
      // Also store null, so a failed request never leaves the previous route up.
      if (!cancelled) updateRouteData(dayIndex, route);
    }, 500);

    return () => {
      cancelled = true;
      clearTimeout(timeout);
    };
  }, [key, dayIndex, updateRouteData]);

  return { routeData: JSON.parse(key).length < 2 ? null : routeData };
};

export default useRouteCalculation;
