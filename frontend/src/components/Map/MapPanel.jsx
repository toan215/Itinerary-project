import React, { useState, useEffect } from "react";
import { Box, Stack, ActionIcon, Loader, Center } from "@mantine/core";
import { Marker, Popup } from "@vis.gl/react-maplibre";
import BaseMap from "./BaseMap";
import { IconCurrentLocation } from "@tabler/icons-react";
import ContextualToolbar from "../ContextualToolbar/ContextualToolbar";
import TripBadge from "../TripBadge/TripBadge";
import DestinationCard from "../DestinationCard/DestinationCard";
import GrabBookingWidget from "../BookingWidget/GrabBookingWidget";
import HotelBookingWidget from "../BookingWidget/HotelBookingWidget";
import { findNearbyPlaces } from "../../apis/aiService";
import useGeolocation from "../../hooks/useGeolocation";
import useAiPlacesStore from "../../stores/useAiPlacesStore";
import { stopPosition } from "../../utils/route";

const MapPanel = () => {
  const [activeTab, setActiveTab] = useState(1);
  const [selectedDestination, setSelectedDestination] = useState(null);
  const [popupId, setPopupId] = useState(null); // "user", a place id, or null
  const { location: userLocation, error: locationError } = useGeolocation();
  const [map, setMap] = useState(null);

  // Get AI places from store (shared with ChatPanel)
  const { aiPlaces } = useAiPlacesStore();

  // Transform AI places to destination format for map display
  const destinations = aiPlaces.map((place) => ({
    id: place.place_id,
    name: place.name,
    description: place.rating
      ? `${place.category || "Place"} - Rating: ${place.rating}`
      : place.category || "Place",
    location: {
      lat: place.lat,
      lng: place.lng,
    },
    type: place.category || "Place",
    category: place.category,
    rating: place.rating,
    distance_km: place.distance_km,
    address: place.address,
  }));

  const handleMarkerClick = (event, destination) => {
    // Otherwise the map's own click closes the popup we are opening.
    event.originalEvent.stopPropagation();
    setSelectedDestination(destination);
    setPopupId(destination.id);

    // Keep the popup clear of the toolbar that floats over the top of the map.
    const { lat, lng } = stopPosition(destination);
    const { y } = map.project([lng, lat]);
    if (y < 270) map.panBy([0, y - 270], { duration: 300 });
  };

  const hasUser = userLocation.loaded && Boolean(userLocation.coordinates.lat);
  const placed = destinations.filter((destination) => stopPosition(destination));
  const popupPlace = placed.find((destination) => destination.id === popupId);

  const handleCloseCards = () => {
    setSelectedDestination(null);
  };

  const handleLocateMe = () => {
    if (hasUser && map) {
      map.flyTo({
        center: [userLocation.coordinates.lng, userLocation.coordinates.lat],
        zoom: 14,
        duration: 1500,
      });
    } else {
      console.warn("Location not ready or map not initialized");
    }
  };

  return (
    <Box
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        backgroundColor: "var(--mantine-color-gray-1)",
        position: "relative",
        overflow: "hidden",
      }}
    >
      {/* Contextual Toolbar */}
      <Box
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          right: 0,
          zIndex: 1000,
          padding: "1rem",
          pointerEvents: "none",
        }}
      >
        <Box
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
          }}
        >
          <ContextualToolbar activeTab={activeTab} onTabChange={setActiveTab} />
          <TripBadge />
        </Box>
      </Box>

      {!userLocation.loaded && !locationError && (
        <Box
          style={{
            position: "absolute",
            top: "5rem",
            left: "50%",
            transform: "translateX(-50%)",
            zIndex: 1000,
            backgroundColor: "rgba(33, 150, 243, 0.95)",
            color: "white",
            padding: "0.75rem 1.5rem",
            borderRadius: "8px",
            boxShadow: "0 4px 12px rgba(0,0,0,0.15)",
            pointerEvents: "auto",
            maxWidth: "90%",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <Loader size="sm" color="white" />
            <div style={{ fontSize: "14px" }}>
              ⏳ Đang lấy vị trí của bạn...
            </div>
          </div>
        </Box>
      )}

      {/* Map Container */}
      <Box w="100%" h="100%" style={{ position: "relative" }}>
        <BaseMap
          initialViewState={{ longitude: 108.216996, latitude: 16.060793, zoom: 15.5 }}
          onReady={setMap}
          onClick={() => setPopupId(null)}
        >
          {/* User Location Marker - Only real location */}
          {hasUser && (
            <Marker
              longitude={userLocation.coordinates.lng}
              latitude={userLocation.coordinates.lat}
              anchor="top"
              offset={[0, -8]}
              onClick={(event) => {
                event.originalEvent.stopPropagation();
                setPopupId("user");
              }}
            >
              <div className="flex flex-col items-center gap-1 cursor-pointer">
                <div className="size-4 rounded-full bg-blue-500 border-2 border-white shadow-sm"></div>
                <div className="bg-white px-2 py-1 rounded-md text-xs font-bold shadow-sm whitespace-nowrap">You</div>
              </div>
            </Marker>
          )}

          {/* AI-suggested Place Markers */}
          {placed.map((destination) => (
            <Marker
              key={destination.id}
              longitude={stopPosition(destination).lng}
              latitude={stopPosition(destination).lat}
              anchor="bottom"
              onClick={(event) => handleMarkerClick(event, destination)}
            >
              <div className="flex flex-col items-center cursor-pointer">
                <div className="bg-purple-600 text-white p-2 rounded-lg shadow-md flex items-center gap-2">
                  <span className="material-symbols-outlined text-[18px]">temple_buddhist</span>
                  <span className="font-bold text-sm whitespace-nowrap">{destination.name}</span>
                </div>
                <div className="w-0 h-0 border-l-[6px] border-l-transparent border-r-[6px] border-r-transparent border-t-[8px] border-t-purple-600 -mt-px"></div>
              </div>
            </Marker>
          ))}

          {popupId === "user" && hasUser && (
            <Popup
              longitude={userLocation.coordinates.lng}
              latitude={userLocation.coordinates.lat}
              offset={16}
              closeOnClick={false}
              onClose={() => setPopupId(null)}
            >
              <h3 className="font-bold">Vị trí của bạn</h3>
            </Popup>
          )}

          {popupPlace && (
            <Popup
              key={popupPlace.id}
              longitude={stopPosition(popupPlace).lng}
              latitude={stopPosition(popupPlace).lat}
              anchor="bottom"
              offset={48}
              closeOnClick={false}
              onClose={() => setPopupId(null)}
            >
              <div className="p-2">
                <h3 className="font-bold">{popupPlace.name}</h3>
                <p className="text-sm text-slate-600">{popupPlace.description}</p>
                {popupPlace.rating && (
                  <p className="text-xs text-slate-500 mt-1">⭐ {popupPlace.rating}</p>
                )}
                {popupPlace.distance_km && (
                  <p className="text-xs text-slate-500 mt-1">
                    {popupPlace.distance_km.toFixed(2)} km away
                  </p>
                )}
              </div>
            </Popup>
          )}
        </BaseMap>

        {/* Locate Me Button */}
        <ActionIcon
          variant="default"
          size="xl"
          radius="xl"
          style={{
            position: "absolute",
            bottom: selectedDestination ? "240px" : "3rem",
            right: "1.5rem",
            zIndex: 1000,
            boxShadow: "var(--mantine-shadow-md)",
            color: "var(--mantine-color-dark-4)",
            transition: "bottom 0.3s ease",
          }}
          aria-label="Show my location"
          onClick={handleLocateMe}
          loading={!userLocation.loaded}
        >
          <IconCurrentLocation size={24} />
        </ActionIcon>

        {/* Floating Cards */}
        {selectedDestination && (
          <Box
            style={{
              position: "absolute",
              bottom: "1.5rem",
              right: "1.5rem",
              left: "1.5rem",
              zIndex: 999,
              pointerEvents: "none",
            }}
            w={{ base: "auto", md: 380 }}
            ml={{ base: 0, md: "auto" }}
          >
            <Stack gap="md">
              <DestinationCard
                destination={selectedDestination}
                onClose={handleCloseCards}
                onAddToItinerary={(destination) => {
                  console.log("Add to itinerary:", destination);
                  // Implement actual itinerary logic here
                }}
              />
              <GrabBookingWidget onClose={handleCloseCards} />
              {/* <HotelBookingWidget onClose={handleCloseCards} /> */}
            </Stack>
          </Box>
        )}
      </Box>
    </Box>
  );
};

export default MapPanel;
