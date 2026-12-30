import { useEffect, useRef, useState } from "react";
import { CaretDownIcon } from "@phosphor-icons/react/CaretDown";
import { CaretLeftIcon } from "@phosphor-icons/react/CaretLeft";
import { CaretRightIcon } from "@phosphor-icons/react/CaretRight";
import { CheckCircleIcon } from "@phosphor-icons/react/CheckCircle";
import { WarningOctagonIcon } from "@phosphor-icons/react/WarningOctagon";
import { XIcon } from "@phosphor-icons/react/X";
import wind from "@bybas/weather-icons/production/fill/all/wind.svg";
import rain from "@bybas/weather-icons/production/fill/all/rain.svg";
import snow from "@bybas/weather-icons/production/fill/all/snow.svg";
import { Button } from "./components/ui/button";
import {
  duration,
  localTime,
  risks,
  type Journey,
  type Checkpoint,
  type Route,
} from "./types";

type Select = (route: Route, point?: Checkpoint) => void;
const categories = Object.values(risks);
const measurement = new Intl.NumberFormat("en-US", {
  maximumFractionDigits: 3,
});

export function RouteList({
  journey,
  active,
  select,
}: {
  journey: Journey;
  active: string | undefined;
  select: Select;
}) {
  const { recommendation, routes } = journey;
  const blocked =
    routes.length > 0 &&
    routes.every(({ summary }) => summary.eligibility_status === "RESTRICTED");
  return (
    <section className="results">
      <h2>
        Route options <span className="font-mono text-sm">{routes.length}</span>
      </h2>
      <div role="status" className="result-copy">
        <strong>
          {recommendation.status === "RECOMMENDED"
            ? "Recommended under the assignment model"
            : blocked
              ? "No eligible truck route found"
              : "No eligible route"}
        </strong>
        <p>
          {blocked
            ? "Every option has a restricted section. Check the marked roads or edit your trip."
            : recommendation.explanation}
        </p>
        {journey.snapshot_available !== undefined && (
          <p>
            Routes by{" "}
            <a className="underline" href="https://www.tomtom.com/">
              TomTom
            </a>
            {" · "}Weather by{" "}
            <a className="underline" href="https://open-meteo.com/">
              Open-Meteo
            </a>
          </p>
        )}
        {journey.warnings.map((warning) => (
          <p key={warning}>{warning}</p>
        ))}
      </div>
      {routes.map((route) => {
        const { summary, route_id } = route;
        const recommended =
          recommendation.recommended_route_ids.includes(route_id);
        const excluded = summary.eligibility_status !== "ELIGIBLE";
        return (
          <button
            type="button"
            key={route_id}
            className="route-card"
            aria-pressed={active === route_id}
            onClick={() => select(route)}
          >
            <span className="flex items-center justify-between">
              <strong>
                Route {route_id}
                {summary.detour && " · Detour"}
              </strong>
              {recommended && (
                <span className="winner">
                  <CheckCircleIcon weight="fill" size={16} aria-hidden />
                  Recommended
                </span>
              )}
              {excluded && (
                <span className="blocked">
                  <WarningOctagonIcon weight="fill" size={16} aria-hidden />
                  Excluded
                </span>
              )}
            </span>
            <span className="flex justify-between font-mono text-sm">
              <span>{measurement.format(summary.total_distance_miles)} mi</span>
              <span>{duration(summary.total_duration_seconds)}</span>
              <span>
                Weather {summary.average_risk?.toFixed(2) ?? "Unknown"} / 5
              </span>
            </span>
            <span className="risk-bar" aria-hidden>
              {categories.map(({ label, color, miles }) => (
                <span
                  key={label}
                  style={{ background: color, flex: summary[miles] }}
                />
              ))}
            </span>
            <span className="route-detail">
              Arrives{" "}
              {localTime(summary.arrival_time, journey.destination.timezone)}
            </span>
            {excluded && (
              <span className="blocked">
                {summary.eligibility_reasons.join(" ")}
              </span>
            )}
          </button>
        );
      })}
    </section>
  );
}

function PointDetails({
  point,
  load,
  onClose,
}: {
  point: Checkpoint;
  load: number;
  onClose: () => void;
}) {
  const { risk, weather } = point;
  const measurements = [
    {
      label: "Wind",
      image: wind,
      value: weather.wind_speed_mph,
      unit: "mph",
      level: risk.wind_risk,
    },
    {
      label: "Rain",
      image: rain,
      value: weather.rain_intensity_in_hr,
      unit: "in/hr",
      level: risk.rain_risk,
    },
    {
      label: "Snow",
      image: snow,
      value: weather.snow_intensity_in_hr,
      unit: "in/hr",
      level: risk.snow_risk,
    },
  ];
  return (
    <section className="point-details" aria-label="Checkpoint details">
      <div className="flex justify-between items-center">
        <h3>
          Mile {measurement.format(point.distance_from_origin_miles)}{" "}
          <span>
            {risks[risk.final_risk].label}{" "}
            {risk.risk_score !== null && `· ${risk.risk_score}/5`}
          </span>
        </h3>
        <Button
          variant="ghost"
          onClick={onClose}
          className="w-11"
          aria-label="Close checkpoint"
        >
          <XIcon size={18} aria-hidden />
        </Button>
      </div>
      <p className="font-mono text-sm">
        {localTime(point.eta, point.timezone)} · {load.toLocaleString("en-US")}{" "}
        lb
      </p>
      <dl>
        {measurements.map(({ label, image, value, unit, level }) => (
          <div key={label}>
            <dt>
              <img src={image} alt="" width={30} height={30} />
              {label}
            </dt>
            <dd>
              {value === null
                ? "Unknown"
                : `${measurement.format(value)} ${unit}`}
            </dd>
            <dd>{risks[level].label}</dd>
          </div>
        ))}
      </dl>
      <p>
        Load-adjusted wind ·{" "}
        <strong>{risks[risk.load_adjusted_wind_risk].label}</strong>
      </p>
      <p>{risk.reasons.join(" ")}</p>
      {weather.retrieved_at && weather.provider !== "synthetic" && (
        <p>
          Open-Meteo forecast retrieved {localTime(weather.retrieved_at, "UTC")}
        </p>
      )}
    </section>
  );
}

function Timeline({
  route,
  checkpoint,
  select,
}: {
  route: Route;
  checkpoint: Checkpoint | undefined;
  select: Select;
}) {
  const list = useRef<HTMLOListElement>(null);
  const [edges, setEdges] = useState({ previous: false, next: false });

  function updateEdges() {
    const row = list.current!;
    const previous = row.scrollLeft > 1;
    const next = row.scrollLeft + row.clientWidth < row.scrollWidth - 1;
    setEdges((old) =>
      old.previous === previous && old.next === next ? old : { previous, next },
    );
  }

  useEffect(() => {
    if (typeof ResizeObserver === "undefined") return;
    const row = list.current!;
    const observer = new ResizeObserver(updateEdges);
    observer.observe(row);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!checkpoint) return;
    const row = list.current!;
    const active = row.querySelector<HTMLButtonElement>(
      '[aria-pressed="true"]',
    );
    if (active) {
      const start = active.offsetLeft;
      const end = start + active.offsetWidth;
      if (start < row.scrollLeft || end > row.scrollLeft + row.clientWidth)
        row.scrollLeft = start - 3;
    }
  }, [checkpoint]);

  function move(direction: number) {
    const row = list.current!;
    row.scrollBy({ left: direction * row.clientWidth });
  }

  return (
    <div className="timeline">
      <div className="timeline-heading">
        <h3>Route {route.route_id} checkpoints</h3>
        {(edges.previous || edges.next) && (
          <div className="timeline-controls">
            <Button
              variant="outline"
              aria-controls="checkpoints"
              aria-label="Previous checkpoints"
              disabled={!edges.previous}
              onClick={() => move(-1)}
            >
              <CaretLeftIcon size={17} aria-hidden />
            </Button>
            <Button
              variant="outline"
              aria-controls="checkpoints"
              aria-label="Next checkpoints"
              disabled={!edges.next}
              onClick={() => move(1)}
            >
              <CaretRightIcon size={17} aria-hidden />
            </Button>
          </div>
        )}
      </div>
      <ol
        id="checkpoints"
        ref={list}
        data-previous={edges.previous}
        data-next={edges.next}
        onScroll={updateEdges}
      >
        {route.checkpoints.map((point) => (
          <li key={point.id}>
            <button
              type="button"
              onClick={() => select(route, point)}
              aria-pressed={checkpoint?.id === point.id}
            >
              <span>
                <i style={{ background: risks[point.risk.final_risk].color }} />
                {measurement.format(point.distance_from_origin_miles)} mi
              </span>
              <small>{localTime(point.eta, point.timezone)}</small>
              {risks[point.risk.final_risk].label}
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function Analysis({
  journey,
  route,
  checkpoint,
  select,
}: {
  journey: Journey;
  route: Route;
  checkpoint: Checkpoint | undefined;
  select: Select;
}) {
  const [expanded, setExpanded] = useState(false);
  return (
    <section className="analysis">
      <Button
        variant="ghost"
        aria-expanded={expanded}
        aria-controls="comparison"
        onClick={() => setExpanded(!expanded)}
        className="comparison-toggle"
      >
        Compare routes{" "}
        <CaretDownIcon
          size={18}
          aria-hidden
          className={expanded ? "rotate-180" : ""}
        />
      </Button>
      <div id="comparison" hidden={!expanded}>
        <table>
          <caption>Distance by risk level in miles</caption>
          <thead>
            <tr>
              <th>Route</th>
              {categories.map(({ label }) => (
                <th key={label}>{label}</th>
              ))}
              <th>Average</th>
              <th>Duration</th>
            </tr>
          </thead>
          <tbody>
            {journey.routes.map(({ route_id, summary }) => (
              <tr key={route_id}>
                <th scope="row">{route_id}</th>
                {categories.map(({ miles }) => (
                  <td key={miles}>{measurement.format(summary[miles])}</td>
                ))}
                <td>{summary.average_risk?.toFixed(2) ?? "Unknown"}</td>
                <td>{duration(summary.total_duration_seconds)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Timeline
        key={route.route_id}
        route={route}
        checkpoint={checkpoint}
        select={select}
      />
      {checkpoint && (
        <PointDetails
          point={checkpoint}
          load={journey.load_weight_lbs}
          onClose={() => select(route)}
        />
      )}
    </section>
  );
}
