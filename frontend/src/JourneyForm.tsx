import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ArrowRightIcon } from "@phosphor-icons/react/ArrowRight";
import { TruckIcon } from "@phosphor-icons/react/Truck";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { LocationSearch } from "./LocationSearch";
import { DeparturePicker } from "./DeparturePicker";
import { localInput, possibleDepartures } from "./clock";
import { type Journey, type Place, type Trip } from "./types";

const schema = z.object({
  load_weight_lbs: z
    .number({ error: "Enter a cargo weight." })
    .min(0, "Cargo weight must be zero or more."),
  checkpoint_interval_miles: z.enum(["10", "25", "50"]),
});

export function JourneyForm({
  initial,
  onSubmit,
  onEdit,
  pending,
}: {
  initial?: Journey;
  onSubmit: (trip: Trip) => void;
  onEdit: () => void;
  pending: boolean;
}) {
  const [origin, setOrigin] = useState<Place | undefined>(initial?.origin);
  const [destination, setDestination] = useState<Place | undefined>(
    initial?.destination,
  );
  const [local, setLocal] = useState(() =>
    initial?.origin.timezone
      ? localInput(initial.departure_time, initial.origin.timezone)
      : "",
  );
  const [choice, setChoice] = useState(
    initial ? new Date(initial.departure_time).toISOString() : "",
  );
  const [submitted, setSubmitted] = useState(false);
  const {
    register,
    formState: { errors },
    handleSubmit,
  } = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: {
      load_weight_lbs: initial?.load_weight_lbs,
      checkpoint_interval_miles: String(
        initial?.checkpoint_interval_miles ?? 25,
      ) as "10" | "25" | "50",
    },
  });
  const options = possibleDepartures(local, origin?.timezone);
  const departure =
    options.length === 1
      ? options[0]?.value
      : options.find((option) => option.value === choice)?.value;
  const samePlace =
    origin &&
    destination &&
    origin.latitude === destination.latitude &&
    origin.longitude === destination.longitude;
  const originError =
    origin && !origin.timezone
      ? "Select an origin with a known timezone."
      : submitted && !origin
        ? "Select an origin from the suggestions."
        : undefined;
  const destinationError = samePlace
    ? "Choose a different destination."
    : submitted && !destination
      ? "Select a destination from the suggestions."
      : undefined;
  let timeError;
  if (origin?.timezone && local && !options.length)
    timeError =
      "This time is skipped when the clocks change. Choose another time.";
  else if (submitted && !local)
    timeError = "Enter the departure date and time.";
  else if (submitted && options.length > 1 && !departure)
    timeError = "Choose which occurrence of this time to use.";
  else if (submitted && departure && Date.parse(departure) < Date.now())
    timeError = "Choose a future departure.";

  function edit() {
    setSubmitted(false);
    onEdit();
  }

  return (
    <form
      onSubmit={handleSubmit((fields) => {
        setSubmitted(true);
        if (
          !origin?.timezone ||
          !destination ||
          samePlace ||
          !departure ||
          Date.parse(departure) < Date.now()
        )
          return;
        onSubmit({
          origin: { ...origin, timezone: origin.timezone },
          destination,
          departure_time: departure,
          load_weight_lbs: fields.load_weight_lbs,
          checkpoint_interval_miles: Number(
            fields.checkpoint_interval_miles,
          ) as Trip["checkpoint_interval_miles"],
        });
      })}
      onChange={edit}
      autoComplete="off"
      noValidate
    >
      <div className="flex items-center justify-between">
        <h2>Plan a journey</h2>
        <TruckIcon size={23} className="text-secondary" aria-hidden />
      </div>
      <fieldset disabled={pending} className="fixed-fields">
        <LocationSearch
          name="Origin"
          place={origin}
          error={originError}
          onSelect={(place) => {
            setOrigin(place);
            setChoice("");
            edit();
          }}
        />
        <LocationSearch
          name="Destination"
          place={destination}
          error={destinationError}
          onSelect={(place) => {
            setDestination(place);
            edit();
          }}
        />
        <DeparturePicker
          zone={origin?.timezone}
          local={local}
          choice={choice}
          error={timeError}
          onConfirm={(value, offset) => {
            setLocal(value);
            setChoice(offset);
            edit();
          }}
        />
        {timeError && (
          <p role="alert" id="time-error">
            {timeError}
          </p>
        )}
      </fieldset>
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
