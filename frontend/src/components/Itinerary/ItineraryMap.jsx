import React, { useEffect, useState } from "react";
import PropTypes from "prop-types";
import { Layer, Marker, Source } from "@vis.gl/react-mapbox";
import { ActionIcon } from "@mantine/core";
import { IconCurrentLocation, IconPlayerPlay, IconPlayerStop } from "@tabler/icons-react";
import BaseMap from "../Map/BaseMap";
import StopMarker from "./StopMarker";
import useItineraryStore from "../../stores/useItineraryStore";
import useRouteCalculation from "../../hooks/useRouteCalculation";
import useGeolocation from "../../hooks/useGeolocation";
import { boundsOf } from "../../utils/mapView";
import { stopPosition } from "../../utils/route";
import { MAP_DEFAULTS } from "./constants";

const TOUR_STEP_MS = 4000;

const buttonStyle = {
  position: "absolute",
  right: "1.5rem",
  zIndex: 2,
  boxShadow: "var(--mantine-shadow-md)",
  color: "var(--mantine-color-dark-4)",
};

const lineLayout = { "line-join": "round", "line-cap": "round" };

const ItineraryMap = ({ dayIndex = 0 }) => {
  const [map, setMap] = useState(null);
  const [touring, setTouring] = useState(false);

  const { location: userLocation } = useGeolocation();
  const { itineraryItems, includeUserLocation } = useItineraryStore();
  const stops = itineraryItems[dayIndex]?.stops || [];

  const { lat, lng } = userLocation.coordinates;
  const hasUser = userLocation.loaded && Boolean(lat);
  const stopsForRouting =
    includeUserLocation && hasUser
      ? [{ id: "user-location-start", type: "start", locationName: "Your Location", snapshot: { lat, lng } }, ...stops]
      : stops;

  const { routeData } = useRouteCalculation(dayIndex, stopsForRouting);

  const located = stopsForRouting
    .map((stop, index) => ({ stop, key: stop.id ?? index, position: stopPosition(stop) }))
    .filter((item) => item.position);
  // A string, so the camera moves only when the places themselves change.
  const placesKey = JSON.stringify(located.map((item) => item.position));

  useEffect(() => {
    if (!map) return;
    const bbox = routeData?.bbox;
    const bounds = bbox
      ? [
          [bbox[0], bbox[1]],
          [bbox[2], bbox[3]],
        ]
      : boundsOf(JSON.parse(placesKey));
    if (bounds) {
      map.fitBounds(bounds, { padding: MAP_DEFAULTS.FIT_BOUNDS_PADDING, maxZoom: 16, pitch: map.getPitch() });
    }
  }, [map, placesKey, routeData]);

  // Fly through the stops in order; any touch of the map ends the tour.
  useEffect(() => {
    if (!map || !touring) return undefined;
    const places = JSON.parse(placesKey);
    let index = 0;
    let timer;
    const next = () => {
      if (index >= places.length) {
        setTouring(false);
        return;
      }
      const place = places[index];
      // Not "essential": with reduced motion Mapbox jumps instead of flying.
      map.flyTo({ center: [place.lng, place.lat], zoom: 16.5, bearing: index * 40, duration: 2500 });
      index += 1;
      timer = setTimeout(next, TOUR_STEP_MS);
    };
    const stop = () => setTouring(false);
    const events = ["mousedown", "touchstart", "wheel"];
    events.forEach((event) => map.on(event, stop));
    next();
    return () => {
      clearTimeout(timer);
      events.forEach((event) => map.off(event, stop));
      map.stop();
    };
  }, [map, touring, placesKey]);

  const handleLocateMe = () => {
    if (map && hasUser) map.flyTo({ center: [lng, lat], zoom: 14, duration: 1500 });
  };

  return (
    <div className="w-full h-full relative">
      <BaseMap
        initialViewState={{
          latitude: MAP_DEFAULTS.CENTER[0],
          longitude: MAP_DEFAULTS.CENTER[1],
          zoom: MAP_DEFAULTS.ZOOM,
        }}
        onReady={setMap}
      >
        {routeData && (
          <Source id="day-route" type="geojson" data={routeData}>
            <Layer
              id="day-route-glow"
              type="line"
              slot="middle"
              layout={lineLayout}
              paint={{ "line-color": MAP_DEFAULTS.ROUTE_COLOR, "line-emissive-strength": 1, "line-width": MAP_DEFAULTS.ROUTE_WEIGHT + 4, "line-opacity": 0.2 }}
            />
            <Layer
              id="day-route-line"
              type="line"
              slot="middle"
              layout={lineLayout}
              paint={{ "line-color": MAP_DEFAULTS.ROUTE_COLOR, "line-emissive-strength": 1, "line-width": MAP_DEFAULTS.ROUTE_WEIGHT, "line-opacity": MAP_DEFAULTS.ROUTE_OPACITY }}
            />
          </Source>
        )}

        {located.map((item) => (
          <StopMarker key={item.key} stop={item.stop} position={item.position} />
        ))}

        {hasUser && (
          <Marker longitude={lng} latitude={lat} anchor="top" offset={[0, -8]}>
            <div className="flex flex-col items-center gap-1">
              <div className="size-4 rounded-full bg-blue-500 border-2 border-white shadow-sm" />
              <div className="bg-white px-2 py-1 rounded-md text-xs font-bold shadow-sm whitespace-nowrap">You</div>
            </div>
          </Marker>
        )}
      </BaseMap>

      {located.length > 1 && (
        <ActionIcon
          variant="default"
          size="xl"
          radius="xl"
          aria-label={touring ? "Stop the tour" : "Fly through the stops"}
          style={{ ...buttonStyle, bottom: "7rem" }}
          onClick={() => setTouring((value) => !value)}
        >
          {touring ? <IconPlayerStop size={22} /> : <IconPlayerPlay size={22} />}
        </ActionIcon>
      )}

      <ActionIcon
        variant="default"
        size="xl"
        radius="xl"
        aria-label="Show my location"
        style={{ ...buttonStyle, bottom: "3rem" }}
        onClick={handleLocateMe}
        loading={!userLocation.loaded}
      >
        <IconCurrentLocation size={24} />
      </ActionIcon>
    </div>
  );
};

ItineraryMap.propTypes = {
  dayIndex: PropTypes.number,
};

export default ItineraryMap;
