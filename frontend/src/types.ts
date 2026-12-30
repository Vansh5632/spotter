import type { components } from "./types/api";

type Schemas = components["schemas"];
export type Journey = Schemas["JourneyResponse"];
export type Trip = Schemas["JourneyRequest"];
export type Place = Schemas["Location"];
export type Route = Schemas["Route"];
export type Checkpoint = Schemas["Checkpoint"];
export type Risk = Schemas["RiskLevel"];
export type Position = Schemas["Position"];
export type Segment = Schemas["Segment"];

export function segmentCoordinates(route: Route, segment: Segment): Position[] {
  const start = route.checkpoints.find(
    (point) => point.id === segment.start_checkpoint_id,
  );
  const end = route.checkpoints.find(
    (point) => point.id === segment.end_checkpoint_id,
  );
  if (!start || !end) return [];
  const coordinates: Position[] = [[start.longitude, start.latitude]];
  for (const point of route.geometry.coordinates.slice(
    segment.vertex_start,
    segment.vertex_end,
  )) {
    const previous = coordinates[coordinates.length - 1]!;
    if (previous[0] !== point[0] || previous[1] !== point[1])
      coordinates.push(point);
  }
  const last: Position = [end.longitude, end.latitude];
  const previous = coordinates[coordinates.length - 1]!;
  if (previous[0] !== last[0] || previous[1] !== last[1])
    coordinates.push(last);
  return coordinates;
}

export const risks = {
  LOW: { label: "Low", color: "#16a34a", miles: "low_miles" },
  MODERATE: { label: "Moderate", color: "#ca8a04", miles: "moderate_miles" },
  HIGH: { label: "High", color: "#ea580c", miles: "high_miles" },
  SEVERE: { label: "Severe", color: "#dc2626", miles: "severe_miles" },
  NO_TRAVEL: { label: "No Travel", color: "#7f1d1d", miles: "no_travel_miles" },
  UNKNOWN: { label: "Unknown", color: "#64748b", miles: "unknown_miles" },
} as const satisfies Record<
  Risk,
  { label: string; color: string; miles: keyof Route["summary"] }
>;

export function localTime(value: string | null, timeZone: string | null) {
  if (!value) return "Unknown";
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: timeZone ?? "UTC",
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  }).format(new Date(value));
}

export function duration(seconds: number | null) {
  if (seconds === null) return "Unknown";
  const minutes = Math.round(seconds / 60);
  return `${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, "0")}m`;
}
