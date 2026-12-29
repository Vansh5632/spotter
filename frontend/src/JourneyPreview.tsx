import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ArrowRightIcon } from "@phosphor-icons/react/ArrowRight";
import { PathIcon } from "@phosphor-icons/react/Path";
import { FlagCheckeredIcon } from "@phosphor-icons/react/FlagCheckered";
import { CircleIcon } from "@phosphor-icons/react/Circle";
import { TruckIcon } from "@phosphor-icons/react/Truck";
import { CalendarDotsIcon } from "@phosphor-icons/react/CalendarDots";
import { MapPinIcon } from "@phosphor-icons/react/MapPin";
import { PencilSimpleIcon } from "@phosphor-icons/react/PencilSimple";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { JourneyMap } from "./JourneyMap";
import { Analysis, RouteList } from "./Results";
import {
  localTime,
  type Journey,
  type Trip,
  type Route,
  type Checkpoint,
} from "./types";
import example from "../../contracts/three-route.json";

const initial: Trip = {
  origin: example.origin,
  destination: example.destination,
  departure_time: example.departure_time,
  load_weight_lbs: example.load_weight_lbs,
  checkpoint_interval_miles: 25,
};

const schema = z.object({
  load_weight_lbs: z
    .number({ error: "Enter a cargo weight." })
    .min(0, "Cargo weight must be zero or more."),
  checkpoint_interval_miles: z.enum(["10", "25", "50"]),
});

async function evaluate(trip: Trip): Promise<Journey> {
  const response = await fetch("/api/v1/preview/evaluate/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(trip),
    signal: AbortSignal.timeout(20000),
  });
  const body = await response.json().catch(() => null);
  if (!response.ok || !Array.isArray(body?.routes) || !body?.recommendation) {
    throw new Error(
      typeof body?.message === "string"
        ? body.message
        : "Unable to evaluate this trip. Try again.",
    );
  }
  return body;
}

function JourneyForm({
  onSubmit,
  onEdit,
  pending,
}: {
  onSubmit: (trip: Trip) => void;
  onEdit: () => void;
  pending: boolean;
}) {
  const {
    register,
    formState: { errors },
    handleSubmit,
  } = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: {
      load_weight_lbs: initial.load_weight_lbs,
      checkpoint_interval_miles: "25",
    },
  });
  return (
    <form
      onSubmit={handleSubmit((fields) =>
        onSubmit({
          ...initial,
          ...fields,
          checkpoint_interval_miles: Number(
            fields.checkpoint_interval_miles,
          ) as Trip["checkpoint_interval_miles"],
        }),
      )}
      onChange={onEdit}
      autoComplete="off"
      noValidate
    >
      <div className="flex items-center justify-between">
        <h2>Plan a journey</h2>
        <TruckIcon size={23} className="text-secondary" aria-hidden />
      </div>
      <div className="fixed-fields">
        <label>
          Origin
          <span>
            <CircleIcon
              size={18}
              weight="bold"
              className="text-primary"
              aria-hidden
            />
            <Input name="origin" readOnly value={initial.origin.name} />
          </span>
        </label>
        <label>
          Destination
          <span>
            <FlagCheckeredIcon size={18} weight="fill" aria-hidden />
            <Input
              name="destination"
              readOnly
              value={initial.destination.name}
            />
          </span>
        </label>
        <label>
          Departure <small>Origin time</small>
          <span>
            <CalendarDotsIcon size={18} aria-hidden />
            <Input
              name="departure_time"
              readOnly
              value={localTime(initial.departure_time, initial.origin.timezone)}
            />
          </span>
        </label>
      </div>
      <p className="hint">Places and departure are fixed for this example.</p>
      <fieldset disabled={pending} className="space-y-4">
        <label htmlFor="cargo">Cargo weight</label>
        <div className="weight">
          <Input
            id="cargo"
            type="number"
            min="0"
            inputMode="decimal"
            step="any"
            aria-invalid={!!errors.load_weight_lbs}
            aria-describedby={
              errors.load_weight_lbs ? "weight-error" : undefined
            }
            {...register("load_weight_lbs", { valueAsNumber: true })}
          />
          <span>lb</span>
        </div>
        {errors.load_weight_lbs && (
          <p role="alert" id="weight-error">
            {errors.load_weight_lbs.message}
          </p>
        )}
        <fieldset>
          <legend>Checkpoint spacing</legend>
          <div className="spacing">
            {([10, 25, 50] as const).map((distance) => (
              <label key={distance}>
                <input
                  type="radio"
                  value={distance}
                  {...register("checkpoint_interval_miles")}
                  className="sr-only"
                />
                <span>{distance} mi</span>
              </label>
            ))}
          </div>
        </fieldset>
        <Button type="submit" className="w-full">
          {pending ? (
            "Evaluating…"
          ) : (
            <>
              Evaluate routes{" "}
              <ArrowRightIcon weight="bold" size={17} aria-hidden />
            </>
          )}
        </Button>
      </fieldset>
    </form>
  );
}

export default function JourneyPreview() {
  const [editing, setEditing] = useState(true);
  const [active, setActive] = useState<string>();
  const [checkpoint, setCheckpoint] = useState<Checkpoint>();
  const evaluation = useMutation({
    mutationFn: evaluate,
    retry: false,
    onSuccess: ({ recommendation, routes }) => {
      setEditing(false);
      setActive(recommendation.recommended_route_ids[0] ?? routes[0]?.route_id);
      setCheckpoint(undefined);
    },
  });
  const journey = evaluation.data;
  const selected = journey?.routes.find((route) => route.route_id === active);
  function select(route: Route, point?: Checkpoint) {
    setActive(route.route_id);
    setCheckpoint(point);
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
        <span className="preview-label">
          <MapPinIcon size={17} aria-hidden /> Synthetic journey
        </span>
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
                <PencilSimpleIcon size={16} aria-hidden /> Edit trip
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
            onEdit={() => {
              evaluation.reset();
              setActive(undefined);
              setCheckpoint(undefined);
            }}
            pending={evaluation.isPending}
          />
        </div>
        {evaluation.isError && <p role="alert">{evaluation.error.message}</p>}
        {evaluation.isPending && (
          <p role="status">Checking weather at each checkpoint…</p>
        )}
        {journey && (
          <RouteList journey={journey} active={active} select={select} />
        )}
      </aside>
      <div className="workspace">
        <JourneyMap
          trip={initial}
          routes={journey?.routes}
          active={active}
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
