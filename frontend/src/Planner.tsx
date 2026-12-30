import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRightIcon } from "@phosphor-icons/react/ArrowRight";
import { PathIcon } from "@phosphor-icons/react/Path";
import { MapPinIcon } from "@phosphor-icons/react/MapPin";
import { PencilSimpleIcon } from "@phosphor-icons/react/PencilSimple";
import { Button } from "./components/ui/button";
import { JourneyMap } from "./JourneyMap";
import { Analysis, RouteList } from "./Results";
import { JourneyForm } from "./JourneyForm";
import { evaluate, snapshot } from "./api";
import {
  localTime,
  type Journey,
  type Trip,
  type Route,
  type Checkpoint,
} from "./types";

function updateLocation(id?: string) {
  const url = new URL(window.location.href);
  if (id) url.searchParams.set("journey_id", id);
  else url.searchParams.delete("journey_id");
  window.history.replaceState(null, "", url);
}

export default function Planner({ preview }: { preview?: Trip }) {
  const [id, setId] = useState(() =>
    preview
      ? null
      : new URLSearchParams(window.location.search).get("journey_id"),
  );
  const saved = useQuery({
    queryKey: ["journey", id],
    queryFn: ({ signal }) => snapshot(id!, signal),
    enabled: !!id,
    retry: false,
    staleTime: Infinity,
  });
  if (id && saved.isPending) return <p role="status">Loading saved journey…</p>;
  return (
    <Workspace
      preview={preview}
      initial={saved.data}
      snapshotError={id ? saved.error : null}
      clearSnapshot={() => setId(null)}
    />
  );
}

function Workspace({
  preview,
  initial,
  snapshotError,
  clearSnapshot,
}: {
  preview?: Trip;
  initial?: Journey;
  snapshotError: Error | null;
  clearSnapshot: () => void;
}) {
  const [editing, setEditing] = useState(!initial);
  const [active, setActive] = useState<string>();
  const [checkpoint, setCheckpoint] = useState<Checkpoint>();
  const [showSnapshot, setShowSnapshot] = useState(!!initial);
  const evaluation = useMutation({
    mutationFn: (trip: Trip) => evaluate(trip, !!preview),
    retry: false,
    onSuccess: (result) => {
      setEditing(false);
      setActive(undefined);
      setCheckpoint(undefined);
      setShowSnapshot(false);
      if (!preview)
        updateLocation(
          result.snapshot_available ? result.journey_id : undefined,
        );
    },
  });
  const journey = evaluation.data ?? (showSnapshot ? initial : undefined);
  const selectedId =
    active ??
    journey?.recommendation.recommended_route_ids[0] ??
    journey?.routes[0]?.route_id;
  const selected = journey?.routes.find(
    (route) => route.route_id === selectedId,
  );
  function select(route: Route, point?: Checkpoint) {
    setActive(route.route_id);
    setCheckpoint(point);
  }
  function edit() {
    if (journey || snapshotError) updateLocation();
    if (snapshotError) clearSnapshot();
    evaluation.reset();
    setShowSnapshot(false);
    setActive(undefined);
    setCheckpoint(undefined);
  }
  return (
    <main className="planner">
      <header className="masthead">
        <h1>
          <span>
            <PathIcon size={26} weight="bold" aria-hidden />
          </span>
          Spotter
        </h1>
        <span className="head-sub">Weather-aware truck routing</span>
        {import.meta.env.DEV && (
          <a href={preview ? "./" : "?preview"} className="preview-label">
            <MapPinIcon size={17} aria-hidden />{" "}
            {preview
              ? "Synthetic journey · Live planner"
              : "Try synthetic journey"}
          </a>
        )}
      </header>
      <aside className="sidebar">
        {journey && !editing && (
          <div className="trip-summary">
            <div className="flex items-center justify-between">
              <h2>Journey</h2>
              <Button
                variant="ghost"
                className="px-3 text-primary"
                onClick={() => setEditing(true)}
              >
                <PencilSimpleIcon size={16} aria-hidden />
                Edit trip
              </Button>
            </div>
            <p>
              {journey.origin.name} <ArrowRightIcon size={16} aria-hidden />{" "}
              {journey.destination.name}
            </p>
            <p>{localTime(journey.departure_time, journey.origin.timezone)}</p>
            <p>
              {journey.load_weight_lbs.toLocaleString("en-US")} lb ·{" "}
              {journey.checkpoint_interval_miles} mi spacing
            </p>
            {showSnapshot && (
              <p>
                Saved evaluation from {localTime(journey.created_at, "UTC")}
              </p>
            )}
            {journey.snapshot_available === false && (
              <p>Full route details are available on this page only.</p>
            )}
          </div>
        )}
        <div hidden={!!journey && !editing}>
          <JourneyForm
            preview={preview}
            initial={initial}
            onSubmit={evaluation.mutate}
            onEdit={edit}
            pending={evaluation.isPending}
          />
        </div>
        {snapshotError && (
          <p role="alert">
            This saved journey is unavailable. Plan a new trip.
          </p>
        )}
        {evaluation.isError && <p role="alert">{evaluation.error.message}</p>}
        {evaluation.isPending && (
          <p role="status">Checking weather at each checkpoint…</p>
        )}
        {journey && (
          <RouteList journey={journey} active={selectedId} select={select} />
        )}
      </aside>
      <div className="workspace">
        <JourneyMap
          journeyId={preview ? undefined : journey?.journey_id}
          trip={journey ?? preview}
          routes={journey?.routes}
          active={selectedId}
          checkpoint={checkpoint}
          select={select}
        />
        {journey && selected && (
          <Analysis
            journey={journey}
            route={selected}
            checkpoint={checkpoint}
            select={select}
          />
        )}
      </div>
    </main>
  );
}
