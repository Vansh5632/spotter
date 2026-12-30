import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ImageSource, Map as SDKMap } from "@maptiler/sdk";
import { CloudSunIcon } from "@phosphor-icons/react/CloudSun";
import { XIcon } from "@phosphor-icons/react/X";
import { Button } from "./components/ui/button";
import { localTime } from "./types";
import type { components } from "./types/api";

type Heatmap = components["schemas"]["Heatmap"];
type Variable = keyof Heatmap["units"];

// Absolute intensity bands stay constant throughout the forecast.
const scales = {
  wind: {
    label: "Wind",
    breaks: [0, 10, 20, 30, 40],
    colors: ["#c7e9f1", "#6ec6de", "#2695c7", "#37579b", "#48236b"],
  },
  rain: {
    label: "Rain",
    breaks: [0, 0.1, 0.25, 0.5, 1],
    colors: ["#d2efe5", "#7cd4c6", "#1d9d99", "#2368ad", "#312477"],
  },
  snow: {
    label: "Snow",
    breaks: [0, 0.5, 1, 2, 3],
    colors: ["#edefef", "#b5d7f3", "#8da5df", "#635eba", "#402074"],
  },
};
const variables = Object.keys(scales) as Variable[];
const sourceId = "corridor-forecast";

async function fetchForecast(
  id: string,
  signal: AbortSignal,
): Promise<Heatmap> {
  const response = await fetch(
    `/api/v1/journeys/${encodeURIComponent(id)}/heatmap/`,
    { signal },
  );
  if (!response.ok) throw new Error("Forecast unavailable.");
  const grid: Heatmap = await response.json();
  const { width, height, bounds, corridor_mask, grid_points, units, frames } =
    grid;
  const cells = width * height;
  const reference = Date.parse(grid.reference_time);
  if (
    !Number.isSafeInteger(width) ||
    !Number.isSafeInteger(height) ||
    width < 1 ||
    height < 1 ||
    cells > 4096 ||
    bounds.length !== 4 ||
    !bounds.every(Number.isFinite) ||
    bounds[0]! >= bounds[2]! ||
    bounds[1]! >= bounds[3]! ||
    corridor_mask.length !== cells ||
    grid_points.length !== cells ||
    !corridor_mask.every((item) => typeof item === "boolean") ||
    units.wind !== "mph" ||
    units.rain !== "in/hr" ||
    units.snow !== "in/hr" ||
    frames.length !== 49 ||
    !frames.every(
      (frame, i) =>
        frame.hour === i &&
        Date.parse(frame.time) === reference + i * 3600000 &&
        variables.every((variable) => frame[variable].length === cells),
    )
  ) {
    throw new Error("Invalid forecast grid.");
  }
  return grid;
}

export function drawFrame(
  canvas: HTMLCanvasElement,
  grid: Heatmap,
  hour: number,
  variable: Variable,
) {
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Cannot draw the weather layer.");
  ctx.clearRect(0, 0, grid.width, grid.height);
  const { breaks, colors } = scales[variable];
  const values = grid.frames[hour]![variable];
  for (const [index, value] of values.entries()) {
    if (
      !grid.corridor_mask[index] ||
      value === null ||
      !Number.isFinite(value) ||
      value < 0
    )
      continue;
    let band = 0;
    while (band + 1 < breaks.length && value >= breaks[band + 1]!) band++;
    ctx.fillStyle = colors[band]!;
    ctx.fillRect(index % grid.width, Math.floor(index / grid.width), 1, 1);
  }
}

function ForecastLayer({
  map,
  grid,
  hour,
  variable,
  onError,
}: {
  map: SDKMap;
  grid: Heatmap;
  hour: number;
  variable: Variable;
  onError: (failed: boolean) => void;
}) {
  const canvas = useRef<HTMLCanvasElement | null>(null);
  useEffect(() => {
    const [west, south, east, north] = grid.bounds as [
      number,
      number,
      number,
      number,
    ];
    const image = document.createElement("canvas");
    image.width = grid.width;
    image.height = grid.height;
    canvas.current = image;
    try {
      map.addSource(sourceId, {
        type: "image",
        coordinates: [
          [west, north],
          [east, north],
          [east, south],
          [west, south],
        ],
      });
      map.addLayer(
        {
          id: sourceId,
          source: sourceId,
          type: "raster",
          paint: {
            "raster-opacity": 0.58,
            "raster-resampling": "nearest",
            "raster-fade-duration": 0,
          },
        },
        "outline",
      );
    } catch {
      onError(true);
    }
    return () => {
      if (map.getLayer(sourceId)) map.removeLayer(sourceId);
      if (map.getSource(sourceId)) map.removeSource(sourceId);
      canvas.current = null;
    };
  }, [map, grid, onError]);

  useEffect(() => {
    const image = canvas.current;
    if (!image) return;
    const pending = requestAnimationFrame(() => {
      try {
        drawFrame(image, grid, hour, variable);
        (map.getSource(sourceId) as ImageSource).updateImage({ image });
      } catch {
        onError(true);
      }
    });
    return () => cancelAnimationFrame(pending);
  }, [map, grid, hour, variable, onError]);
  return null;
}

export function Forecast({
  map,
  journeyId,
}: {
  map: SDKMap;
  journeyId: string;
}) {
  const [open, setOpen] = useState(false);
  const [hour, setHour] = useState(0);
  const [variable, setVariable] = useState<Variable>("wind");
  const [failed, setFailed] = useState(false);
  const query = useQuery({
    queryKey: ["heatmap", journeyId],
    queryFn: ({ signal }) => fetchForecast(journeyId, signal),
    enabled: open,
    retry: false,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
  const grid = query.data;
  const frame = grid?.frames[hour];
  const scale = scales[variable];
  const time = frame && localTime(frame.time, "UTC");
  const cellMiles =
    grid &&
    Math.max(
      1,
      Math.round(
        ((grid.bounds[2]! - grid.bounds[0]!) *
          69.17 *
          Math.cos(((grid.bounds[1]! + grid.bounds[3]!) * Math.PI) / 360)) /
          grid.width,
      ),
    );
  const available = frame?.[variable].some(
    (value, index) =>
      grid?.corridor_mask[index] && value !== null && value >= 0,
  );
  if (!open)
    return (
      <Button
        variant="outline"
        className="forecast-toggle"
        onClick={() => setOpen(true)}
        aria-expanded={false}
      >
        <CloudSunIcon size={20} aria-hidden />
        Forecast
      </Button>
    );
  return (
    <section className="forecast" aria-label="Corridor forecast">
      <div className="flex items-center justify-between gap-2">
        <h3>Corridor forecast</h3>
        <Button
          variant="ghost"
          aria-label="Hide forecast"
          className="w-11"
          onClick={() => setOpen(false)}
        >
          <XIcon size={18} aria-hidden />
        </Button>
      </div>
      {query.isPending && <p role="status">Loading forecast…</p>}
      {(query.isError || failed) && (
        <p role="alert">
          Forecast unavailable. Route results are still available.
        </p>
      )}
      {grid && frame && !failed && (
        <>
          <ForecastLayer
            map={map}
            grid={grid}
            hour={hour}
            variable={variable}
            onError={setFailed}
          />
          <div
            className="forecast-switch"
            role="group"
            aria-label="Weather layer"
          >
            {variables.map((key) => (
              <Button
                key={key}
                variant="ghost"
                aria-pressed={variable === key}
                onClick={() => setVariable(key)}
              >
                {scales[key].label}
              </Button>
            ))}
          </div>
          <label className="forecast-time" htmlFor="forecast-hour">
            <span>+{hour} h</span>
            <time dateTime={frame.time}>{time}</time>
          </label>
          <input
            type="range"
            id="forecast-hour"
            name="forecast-hour"
            min="0"
            max="48"
            step="1"
            value={hour}
            aria-label="Forecast hour"
            aria-valuetext={`+${hour} hours, ${time}`}
            onChange={(event) => setHour(event.currentTarget.valueAsNumber)}
          />
          <div
            className="forecast-scale"
            aria-label={`${scale.label} in ${grid.units[variable]}`}
          >
            {scale.breaks.map((value, index) => (
              <span key={value} style={{ borderColor: scale.colors[index] }}>
                {value}
                {index === scale.breaks.length - 1 ? "+" : ""}
              </span>
            ))}
            <strong>{grid.units[variable]}</strong>
          </div>
          <p className="hint" role="status">
            {available
              ? `Forecast estimates · ~${cellMiles} mi grid · Gaps indicate missing data.`
              : "No forecast data for this hour and layer."}
          </p>
        </>
      )}
    </section>
  );
}
