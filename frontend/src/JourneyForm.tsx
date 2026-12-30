import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ArrowRightIcon } from "@phosphor-icons/react/ArrowRight";
import { FlagCheckeredIcon } from "@phosphor-icons/react/FlagCheckered";
import { CircleIcon } from "@phosphor-icons/react/Circle";
import { TruckIcon } from "@phosphor-icons/react/Truck";
import { CalendarDotsIcon } from "@phosphor-icons/react/CalendarDots";
import { Button } from "./components/ui/button";
import { Input } from "./components/ui/input";
import { LocationSearch } from "./LocationSearch";
import { localInput, possibleDepartures } from "./clock";
import { localTime, type Journey, type Place, type Trip } from "./types";

const schema = z.object({
  load_weight_lbs: z
    .number({ error: "Enter a cargo weight." })
    .min(0, "Cargo weight must be zero or more."),
  checkpoint_interval_miles: z.enum(["10", "25", "50"]),
});

function FixedFields({ trip }: { trip: Trip }) {
  return (
    <>
      <label>
        Origin
        <span>
          <CircleIcon
            size={18}
            weight="bold"
            className="text-primary"
            aria-hidden
          />
          <Input readOnly name="origin" value={trip.origin.name} />
        </span>
      </label>
      <label>
        Destination
        <span>
          <FlagCheckeredIcon size={18} weight="fill" aria-hidden />
          <Input readOnly name="destination" value={trip.destination.name} />
        </span>
      </label>
      <label>
        Departure <small>Origin time</small>
        <span>
          <CalendarDotsIcon size={18} aria-hidden />
          <Input
            readOnly
            name="departure_time"
            value={localTime(trip.departure_time, trip.origin.timezone)}
          />
        </span>
      </label>
      <p className="hint">Places and departure are fixed for this example.</p>
    </>
  );
}

export function JourneyForm({
  initial,
  preview,
  onSubmit,
  onEdit,
  pending,
}: {
  initial?: Journey;
  preview?: Trip;
  onSubmit: (trip: Trip) => void;
  onEdit: () => void;
  pending: boolean;
}) {
  const trip = initial ?? preview;
  const [origin, setOrigin] = useState<Place | undefined>(trip?.origin);
  const [destination, setDestination] = useState<Place | undefined>(
    trip?.destination,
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
      load_weight_lbs: trip?.load_weight_lbs,
      checkpoint_interval_miles: String(
        trip?.checkpoint_interval_miles ?? 25,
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
        const cargo = {
          load_weight_lbs: fields.load_weight_lbs,
          checkpoint_interval_miles: Number(
            fields.checkpoint_interval_miles,
          ) as Trip["checkpoint_interval_miles"],
        };
        if (preview) return onSubmit({ ...preview, ...cargo });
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
          ...cargo,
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
        {preview ? (
          <FixedFields trip={preview} />
        ) : (
          <>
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
            <label>
              Departure <small>{origin?.timezone ?? "Origin time"}</small>
              <span>
                <CalendarDotsIcon size={18} aria-hidden />
                <Input
                  type="datetime-local"
                  name="departure_time"
                  value={local}
                  aria-invalid={!!timeError}
                  aria-describedby={timeError ? "time-error" : undefined}
                  onChange={(event) => {
                    setLocal(event.target.value);
                    setChoice("");
                  }}
                />
              </span>
            </label>
            {options.length > 1 && (
              <fieldset className="offset-choice">
                <legend>
                  Clocks change at this time. Choose a UTC offset.
                </legend>
                {options.map(({ value, label }) => (
                  <label key={value}>
                    <input
                      type="radio"
                      name="offset"
                      value={value}
                      checked={value === choice}
                      onChange={() => setChoice(value)}
                    />
                    {label}
                  </label>
                ))}
              </fieldset>
            )}
            {timeError && (
              <p role="alert" id="time-error">
                {timeError}
              </p>
            )}
          </>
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
