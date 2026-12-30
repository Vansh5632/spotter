import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, expect, test, vi } from "vitest";
import JourneyPreview from "../src/JourneyPreview";
import example from "../../contracts/three-route.json";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

function renderPreview(response: Response) {
  vi.stubEnv("VITE_MAPTILER_KEY", "");
  const fetch = vi.fn().mockResolvedValue(response);
  vi.stubGlobal("fetch", fetch);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <JourneyPreview />
    </QueryClientProvider>,
  );
  return fetch;
}

test("distinguishes truck access from a low weather score when no route qualifies", async () => {
  const route = example.routes[0]!;
  renderPreview(
    Response.json({
      ...example,
      routes: [
        {
          ...route,
          summary: {
            ...route.summary,
            average_risk: 1,
            eligibility_status: "RESTRICTED",
            eligibility_reasons: [
              "Truck travel is unavailable on part of this route.",
            ],
            restricted_sections: [route.geometry],
          },
        },
      ],
      recommendation: {
        ...example.recommendation,
        status: "NO_ELIGIBLE_ROUTE",
        recommended_route_ids: [],
      },
    }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Evaluate routes" }));
  await screen.findByText("No eligible truck route found");
  expect(screen.getByText("Weather 1.00 / 5")).toBeDefined();
  expect(screen.getByText("Restricted road")).toBeDefined();
  expect(screen.getByText("Restricted section on Route A")).toBeDefined();
  expect(screen.queryByText("Recommended")).toBeNull();
});

test("submits the example, keeps the recommendation when inspecting C, and clears stale results", async () => {
  const fetch = renderPreview(Response.json(example));
  expect(screen.queryByText("Recommended")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Evaluate routes" }));
  await screen.findByText("Recommended");
  expect(fetch).toHaveBeenCalledTimes(1);
  const [url, options] = fetch.mock.calls[0]!;
  expect(url).toBe("/api/v1/preview/evaluate/");
  expect(JSON.parse(options.body)).toEqual({
    origin: example.origin,
    destination: example.destination,
    departure_time: example.departure_time,
    load_weight_lbs: 45000,
    checkpoint_interval_miles: 25,
  });
  fireEvent.click(screen.getByRole("button", { name: /Route C.*Excluded/ }));
  fireEvent.click(screen.getByRole("button", { name: /50 mi.*No Travel/ }));
  expect(
    screen.getByRole("region", { name: "Checkpoint details" }).textContent,
  ).toContain("48 mph");
  expect(
    screen.getByRole("button", { name: /Route B.*Recommended/ }),
  ).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Edit trip" }));
  fireEvent.change(screen.getByLabelText("Cargo weight"), {
    target: { value: "0" },
  });
  expect(screen.queryByText("Recommended")).toBeNull();
  expect(
    screen.queryByRole("region", { name: "Checkpoint details" }),
  ).toBeNull();
});

test("preserves inputs after errors and submits new values", async () => {
  const fetch = renderPreview(
    Response.json({ message: "Forecast unavailable." }, { status: 503 }),
  );
  fireEvent.change(screen.getByLabelText("Cargo weight"), {
    target: { value: "0" },
  });
  fireEvent.click(screen.getByRole("radio", { name: "50 mi" }));
  fireEvent.click(screen.getByRole("button", { name: "Evaluate routes" }));
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Forecast unavailable.",
  );
  expect(JSON.parse(fetch.mock.calls[0]![1].body)).toMatchObject({
    load_weight_lbs: 0,
    checkpoint_interval_miles: 50,
  });
  expect(screen.getByLabelText<HTMLInputElement>("Cargo weight").value).toBe(
    "0",
  );
});

test("rejects negative load and leaves the network untouched", async () => {
  const fetch = renderPreview(Response.json(example));
  fireEvent.change(screen.getByLabelText("Cargo weight"), {
    target: { value: "-1" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Evaluate routes" }));
  expect((await screen.findByRole("alert")).textContent).toContain(
    "zero or more",
  );
  expect(fetch).not.toHaveBeenCalled();
});
