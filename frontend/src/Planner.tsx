import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { ArrowRightIcon } from "@phosphor-icons/react/ArrowRight";
import { PathIcon } from "@phosphor-icons/react/Path";
import { PencilSimpleIcon } from "@phosphor-icons/react/PencilSimple";
import { Button } from "./components/ui/button";
import { JourneyMap } from "./JourneyMap";
import { Analysis, RouteList } from "./Results";
import { JourneyForm } from "./JourneyForm";
import { evaluate } from "./api";
import { localTime, type Route, type Checkpoint } from "./types";

export default function Planner() {
  const [editing, setEditing] = useState(true);
  const [active, setActive] = useState<string>();
  const [checkpoint, setCheckpoint] = useState<Checkpoint>();
  const evaluation = useMutation({
    mutationFn: evaluate,
    retry: false,
    onSuccess: () => {
      setEditing(false);
      setActive(undefined);
      setCheckpoint(undefined);
    },
  });
  const journey = evaluation.data;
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
    evaluation.reset();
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
          </div>
        )}
        <div hidden={!!journey && !editing}>
          <JourneyForm
            onSubmit={evaluation.mutate}
            onEdit={edit}
            pending={evaluation.isPending}
          />
        </div>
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
          journeyId={journey?.journey_id}
          trip={journey}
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
