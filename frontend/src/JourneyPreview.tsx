import example from "../../contracts/three-route.json";
import type { components } from "./types/api";

type Journey = components["schemas"]["JourneyResponse"];

export default function JourneyPreview() {
  // The contract tests validate the JSON against the OpenAPI schema.
  const journey = example as Journey;
  const { recommendation, routes } = journey;
  return (
    <section aria-labelledby="preview-heading">
      <h2 id="preview-heading">Development preview · Synthetic journey</h2>
      <p>
        {journey.load_weight_lbs.toLocaleString("en-US")} lb cargo ·{" "}
        {journey.checkpoint_interval_miles} mi between checkpoints
      </p>
      <p>{recommendation.explanation}</p>
      <ul>
        {routes.map(({ route_id, summary }) => {
          const exclusion = recommendation.excluded_routes.find(
            (route) => route.route_id === route_id,
          );
          return (
            <li key={route_id}>
              <h3>
                Route {route_id}
                {recommendation.recommended_route_ids.includes(route_id) &&
                  " · Recommended"}
                {exclusion && " · Excluded"}
              </h3>
              <p>
                {summary.total_distance_miles} mi · {summary.severe_miles} mi
                Severe · {summary.no_travel_miles} mi No Travel
              </p>
              {exclusion && <p>{exclusion.reasons.join(", ")}</p>}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
