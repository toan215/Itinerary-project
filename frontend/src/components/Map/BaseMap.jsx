import React, { useEffect, useRef, useState } from "react";
import PropTypes from "prop-types";
import mapboxgl from "mapbox-gl";
import { Map, NavigationControl } from "@vis.gl/react-mapbox";
import { Button, Center, Paper, Text } from "@mantine/core";
import "mapbox-gl/dist/mapbox-gl.css";
import {
  MAP_STYLE,
  MAX_PITCH,
  PITCH_3D,
  TERRAIN_SOURCE,
  clampPixelRatio,
  createLowFpsDetector,
} from "../../utils/mapView";

const MAPBOX_TOKEN = import.meta.env.VITE_MAPBOX_TOKEN;

// The places we show come from these sources, whose licences ask to be named
const PLACES_CREDIT = "Địa điểm: © OpenStreetMap contributors, Overture Maps Foundation";

const MODE_KEY = "localmate.map3d";

const readMode = () => {
  try {
    return localStorage.getItem(MODE_KEY) !== "0";
  } catch {
    return true;
  }
};

const saveMode = (is3d) => {
  try {
    localStorage.setItem(MODE_KEY, is3d ? "1" : "0");
  } catch {
    // Private browsing: the choice just lasts for this visit.
  }
};

const hasWebGL2 = () => Boolean(document.createElement("canvas").getContext("webgl2"));

/** Terrain and the Standard style's 3D buildings, trees and landmarks exist only in 3D. */
const applyMode = (map, is3d) => {
  if (!map.getSource("dem")) map.addSource("dem", TERRAIN_SOURCE);
  map.setConfigProperty("basemap", "show3dObjects", is3d);
  map.setTerrain(is3d ? { source: "dem", exaggeration: 1.2 } : null);
  map.easeTo(is3d ? { pitch: PITCH_3D } : { pitch: 0, bearing: 0 });
};

/**
 * The map both screens share. Markers and layers go in as children; `onReady`
 * receives the Mapbox map once its style has loaded.
 */
const BaseMap = ({ children, initialViewState, onReady, onClick }) => {
  const [supported] = useState(hasWebGL2);
  const [is3d, setIs3d] = useState(readMode);
  const [autoSwitched, setAutoSwitched] = useState(false);
  const [map, setMap] = useState(null);
  const userChose = useRef(false);

  useEffect(() => {
    if (map) applyMode(map, is3d);
  }, [map, is3d]);

  // A machine that cannot keep up in 3D is moved to 2D, unless the user insists.
  useEffect(() => {
    if (!map || !is3d) return undefined;
    const isLow = createLowFpsDetector();
    const onRender = () => {
      if (userChose.current || document.hidden || !map.isMoving()) return;
      if (isLow(performance.now())) {
        setIs3d(false);
        setAutoSwitched(true);
        saveMode(false);
      }
    };
    map.on("render", onRender);
    return () => map.off("render", onRender);
  }, [map, is3d]);

  const toggle = () => {
    userChose.current = true;
    setAutoSwitched(false);
    saveMode(!is3d);
    setIs3d(!is3d);
  };

  if (!MAPBOX_TOKEN) {
    return (
      <Center h="100%" p="md">
        <Text c="dimmed" ta="center">
          Chưa có VITE_MAPBOX_TOKEN trong frontend/.env nên chưa hiển thị được bản đồ.
        </Text>
      </Center>
    );
  }

  if (!supported) {
    return (
      <Center h="100%" p="md">
        <Text c="dimmed" ta="center">
          Trình duyệt này không hiển thị được bản đồ (thiếu WebGL2).
        </Text>
      </Center>
    );
  }

  return (
    <div style={{ position: "relative", width: "100%", height: "100%" }}>
      {/* Mapbox bills each new Map object; reusing one makes page switches free. */}
      <Map
        reuseMaps
        mapLib={mapboxgl}
        mapboxAccessToken={MAPBOX_TOKEN}
        language="vi"
        mapStyle={MAP_STYLE}
        initialViewState={{ ...initialViewState, pitch: is3d ? PITCH_3D : 0 }}
        maxPitch={is3d ? MAX_PITCH : 0}
        pixelRatio={clampPixelRatio(window.devicePixelRatio)}
        attributionControl={{ compact: true, customAttribution: PLACES_CREDIT }}
        style={{ width: "100%", height: "100%" }}
        onClick={onClick}
        onLoad={(event) => {
          setMap(event.target);
          onReady?.(event.target);
        }}
      >
        <NavigationControl position="bottom-left" visualizePitch />
        {children}
      </Map>

      <Button
        size="compact-md"
        radius="xl"
        color="dark"
        aria-label={is3d ? "Switch to 2D map" : "Switch to 3D map"}
        onClick={toggle}
        style={{ position: "absolute", left: 10, bottom: 150, zIndex: 2 }}
      >
        {is3d ? "2D" : "3D"}
      </Button>

      {autoSwitched && (
        <Paper shadow="sm" radius="xl" px="sm" py={4} style={{ position: "absolute", left: 64, bottom: 152, zIndex: 2 }}>
          <Text size="xs">Đã chuyển sang 2D để bản đồ chạy mượt hơn</Text>
        </Paper>
      )}
    </div>
  );
};

BaseMap.propTypes = {
  children: PropTypes.node,
  initialViewState: PropTypes.shape({
    longitude: PropTypes.number,
    latitude: PropTypes.number,
    zoom: PropTypes.number,
  }),
  onReady: PropTypes.func,
  onClick: PropTypes.func,
};

export default BaseMap;
