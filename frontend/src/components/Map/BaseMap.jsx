import React, { useEffect, useRef, useState } from "react";
import PropTypes from "prop-types";
import * as maplibregl from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { Map, NavigationControl } from "@vis.gl/react-maplibre";
import { Button, Center, Paper, Text } from "@mantine/core";
import "maplibre-gl/dist/maplibre-gl.css";
import {
  MAP_STYLE,
  MAX_PITCH,
  PITCH_3D,
  TERRAIN_SOURCE,
  clampPixelRatio,
  createLowFpsDetector,
} from "../../utils/mapView";

maplibregl.setWorkerUrl(workerUrl);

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

/** Terrain, hill shading and extruded buildings exist only in 3D. */
const applyMode = (map, is3d) => {
  if (!map.getSource("dem")) map.addSource("dem", TERRAIN_SOURCE);
  // Terrain and shading need separate sources to render cleanly.
  if (!map.getSource("dem-shade")) map.addSource("dem-shade", TERRAIN_SOURCE);
  if (!map.getLayer("hillshade")) {
    const firstLine = map.getStyle().layers.find((layer) => layer.type === "line");
    map.addLayer(
      { id: "hillshade", type: "hillshade", source: "dem-shade", paint: { "hillshade-exaggeration": 0.25 } },
      firstLine?.id
    );
  }

  const visibility = is3d ? "visible" : "none";
  map
    .getStyle()
    .layers.filter((layer) => layer.type === "fill-extrusion" || layer.id === "hillshade")
    .forEach((layer) => map.setLayoutProperty(layer.id, "visibility", visibility));
  map.setTerrain(is3d ? { source: "dem", exaggeration: 1.2 } : null);
  map.easeTo(is3d ? { pitch: PITCH_3D } : { pitch: 0, bearing: 0 });
};

/**
 * The map both screens share. Markers and layers go in as children; `onReady`
 * receives the MapLibre map once its style has loaded.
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
      <Map
        mapLib={maplibregl}
        mapStyle={MAP_STYLE}
        initialViewState={{ ...initialViewState, pitch: is3d ? PITCH_3D : 0 }}
        maxPitch={is3d ? MAX_PITCH : 0}
        pixelRatio={clampPixelRatio(window.devicePixelRatio)}
        attributionControl={{ compact: true }}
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
        style={{ position: "absolute", left: 10, bottom: 120, zIndex: 2 }}
      >
        {is3d ? "2D" : "3D"}
      </Button>

      {autoSwitched && (
        <Paper shadow="sm" radius="xl" px="sm" py={4} style={{ position: "absolute", left: 64, bottom: 122, zIndex: 2 }}>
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
