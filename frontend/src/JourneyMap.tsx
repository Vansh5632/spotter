import { useState, useRef, type PointerEvent } from "react";
import { MinusIcon } from "@phosphor-icons/react/Minus";
import { PlusIcon } from "@phosphor-icons/react/Plus";
import { CornersOutIcon } from "@phosphor-icons/react/CornersOut";
import { Button } from "./components/ui/button";
import {
  risks,
  type Journey,
  type Route,
  type Checkpoint,
  type Position,
  segmentCoordinates,
} from "./types";
import { LiveMap } from "./LiveMap";

export type MapProps = {
  journeyId?: string;
  trip?: Pick<Journey, "origin" | "destination">;
  routes?: Route[];
  active?: string;
  checkpoint?: Checkpoint;
  select: (route: Route, point?: Checkpoint) => void;
};

export function bounds({ trip, routes }: Pick<MapProps, "trip" | "routes">) {
  const all = routes?.length
    ? routes.flatMap((r) => r.geometry.coordinates)
    : trip
      ? [
          [trip.origin.longitude, trip.origin.latitude],
          [trip.destination.longitude, trip.destination.latitude],
        ]
      : [];
  let west = 180,
    east = -180,
    south = 90,
    north = -90;
  for (const [lng, lat] of all as Position[]) {
    west = Math.min(west, lng);
    east = Math.max(east, lng);
    south = Math.min(south, lat);
    north = Math.max(north, lat);
  }
  return { west, east, south, north };
}

function Diagram(props: MapProps) {
  const { trip, routes, active, checkpoint, select } = props;
  const { west, east, south, north } = bounds(props);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState([0, 0] as Position);
  const drag = useRef<Position | null>(null);
  const scale = Math.min(
    600 / Math.max(0.001, east - west),
    410 / Math.max(0.001, north - south),
  );
  const project = ([lng, lat]: Position) =>
    [
      350 + (lng - (west + east) / 2) * scale,
      260 + ((north + south) / 2 - lat) * scale,
    ] as Position;
  const dragStart = (event: PointerEvent<SVGSVGElement>) => {
    if (event.target !== event.currentTarget) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = [event.clientX - pan[0], event.clientY - pan[1]];
  };
  const move = (event: PointerEvent<SVGSVGElement>) => {
    if (drag.current)
      setPan([
        event.clientX - drag.current[0],
        event.clientY - drag.current[1],
      ]);
  };
  return (
    <>
      <svg
        className="diagram"
        viewBox="0 0 700 520"
        role="img"
        aria-label="Schematic route map"
        onPointerDown={dragStart}
        onPointerMove={move}
        onLostPointerCapture={() => {
          drag.current = null;
        }}
      >
        <g
          transform={`translate(${pan[0]} ${pan[1]}) translate(350 260) scale(${zoom}) translate(-350 -260)`}
        >
          {routes
            ?.slice()
            .sort(
              (a, b) =>
                Number(a.route_id === active) - Number(b.route_id === active),
            )
            .map((route) => {
              const selected = active === route.route_id;
              return (
                <g key={route.route_id}>
                  {route.segments.map((segment) => (
                    <polyline
                      key={segment.id}
                      points={segmentCoordinates(route, segment)
                        .map((p) => project(p).join(","))
                        .join(" ")}
                      stroke={risks[segment.risk_level].color}
                      strokeWidth={selected ? 8 : 5}
                      fill="none"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      vectorEffect="non-scaling-stroke"
                      onClick={() => select(route)}
                    />
                  ))}
                  {route.summary.restricted_sections?.map((section, index) => (
                    <polyline
                      key={index}
                      points={section.coordinates
                        .map((p) => project(p).join(","))
                        .join(" ")}
                      stroke="#5b21b6"
                      strokeWidth={8}
                      strokeDasharray="10 6"
                      fill="none"
                      vectorEffect="non-scaling-stroke"
                      onClick={() => select(route)}
                    >
                      <title>
                        Restricted section on Route {route.route_id}
                      </title>
                    </polyline>
                  ))}
                  {route.checkpoints.slice(1, -1).map((point) => {
                    const [x, y] = project([point.longitude, point.latitude]);
                    return (
                      <circle
                        key={point.id}
                        cx={x}
                        cy={y}
                        r={checkpoint?.id === point.id ? 11 : 7}
                        stroke="white"
                        strokeWidth={3}
                        fill={risks[point.risk.final_risk].color}
                        onClick={() => select(route, point)}
                      >
                        <title>
                          Route {route.route_id}, mile{" "}
                          {point.distance_from_origin_miles}
                        </title>
                      </circle>
                    );
                  })}
                  {route.checkpoints.length > 2 && (
                    <text
                      className="route-label"
                      x={
                        project(
                          route.geometry.coordinates[
                            Math.floor(route.geometry.coordinates.length / 2)
                          ]!,
                        )[0]
                      }
                      y={
                        project(
                          route.geometry.coordinates[
                            Math.floor(route.geometry.coordinates.length / 2)
                          ]!,
                        )[1] - 16
                      }
                      onClick={() => select(route)}
                    >
                      {route.route_id}
                    </text>
                  )}
                </g>
              );
            })}
          {trip &&
            [trip.origin, trip.destination].map((place, index) => {
              const [x, y] = project([place.longitude, place.latitude]);
              return (
                <g key={place.name} transform={`translate(${x} ${y})`}>
                  <circle
                    r={12}
                    fill={index ? "#0f202b" : "#087f8c"}
                    stroke="white"
                    strokeWidth={3}
                  />
                  <text className="route-label" y={-20}>
                    {place.name}
                  </text>
                </g>
              );
            })}
        </g>
      </svg>
      <div className="diagram-controls">
        <Button
          variant="outline"
          aria-label="Zoom in"
          disabled={zoom >= 4}
          onClick={() => setZoom(zoom * 2)}
        >
          <PlusIcon size={19} />
        </Button>
        <Button
          variant="outline"
          aria-label="Zoom out"
          disabled={zoom <= 1}
          onClick={() => setZoom(zoom / 2)}
        >
          <MinusIcon size={19} />
        </Button>
        <Button
          variant="outline"
          aria-label="Fit routes"
          onClick={() => {
            setZoom(1);
            setPan([0, 0]);
          }}
        >
          <CornersOutIcon size={19} />
        </Button>
      </div>
      <p className="map-status" role="status">
        Basemap unavailable · Route diagram
        {props.journeyId && " · Forecast unavailable"}
      </p>
    </>
  );
}

export function JourneyMap(props: MapProps) {
  const [failed, setFailed] = useState(false);
  const key = import.meta.env.VITE_MAPTILER_KEY;
  return (
    <section className="map-frame" aria-label="Journey map">
      {key && !failed ? (
        <LiveMap {...props} apiKey={key} onFailure={() => setFailed(true)} />
      ) : (
        <Diagram {...props} />
      )}
      <ul className="legend" aria-label="Weather risk and road restrictions">
        {Object.values(risks).map(({ label, color }) => (
          <li key={label}>
            <i style={{ background: color }} />
            {label}
          </li>
        ))}
        {props.routes?.some(
          (route) => route.summary.restricted_sections?.length,
        ) && (
          <li>
            <i className="restricted-key" />
            Restricted road
          </li>
        )}
      </ul>
      {!props.routes && (
        <p className="map-hint">Evaluate routes to see checkpoint risks.</p>
      )}
    </section>
  );
}
