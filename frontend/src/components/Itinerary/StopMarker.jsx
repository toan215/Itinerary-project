import React from "react";
import PropTypes from "prop-types";
import { Marker } from "@vis.gl/react-maplibre";
import { safeImageUrl } from "../../utils/safeHtml";

/** A stop on the itinerary map. No blur or large shadows: they slow the 3D map. */
const StopMarker = ({ stop, position }) => {
  if (stop.type === "start") {
    return (
      <Marker longitude={position.lng} latitude={position.lat} anchor="center">
        <div className="relative flex items-center justify-center">
          <div className="size-10 rounded-2xl bg-gradient-to-br from-slate-700 to-slate-900 flex items-center justify-center text-white shadow-md border-2 border-white">
            <span className="material-symbols-outlined text-[20px]">home_pin</span>
          </div>
          <div className="absolute -bottom-3 bg-white dark:bg-slate-900 border border-slate-200 px-2 py-0.5 rounded-full text-[10px] font-bold shadow-sm whitespace-nowrap text-slate-800 dark:text-white">
            {stop.locationName || "Start"}
          </div>
        </div>
      </Marker>
    );
  }

  const image = safeImageUrl(stop.destination?.image);

  return (
    <Marker longitude={position.lng} latitude={position.lat} anchor="bottom">
      <div className="flex flex-col items-center">
        <div className="bg-white dark:bg-slate-900 p-1.5 rounded-2xl shadow-md flex items-center gap-2 border border-slate-200 dark:border-slate-800">
          <div
            className="w-9 h-9 rounded-xl bg-cover bg-center shrink-0 bg-slate-200"
            style={image ? { backgroundImage: `url("${image}")` } : undefined}
          />
          <div className="flex flex-col pr-2">
            <span className="font-bold text-xs whitespace-nowrap text-slate-800 dark:text-white">
              {stop.destination?.name}
            </span>
            <span className="text-[9px] text-slate-500 uppercase font-semibold tracking-wider">
              {stop.destination?.type || "Destination"}
            </span>
          </div>
        </div>
        <div className="w-0 h-0 border-l-[6px] border-l-transparent border-r-[6px] border-r-transparent border-t-[8px] border-t-white dark:border-t-slate-900 -mt-px" />
      </div>
    </Marker>
  );
};

StopMarker.propTypes = {
  stop: PropTypes.shape({
    type: PropTypes.string,
    locationName: PropTypes.string,
    destination: PropTypes.shape({
      name: PropTypes.string,
      image: PropTypes.string,
      type: PropTypes.string,
    }),
  }).isRequired,
  position: PropTypes.shape({ lat: PropTypes.number, lng: PropTypes.number }).isRequired,
};

export default StopMarker;
