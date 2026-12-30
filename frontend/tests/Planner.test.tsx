import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import Planner from "../src/Planner";
import { possibleDepartures } from "../src/clock";
import example from "../../contracts/three-route.json";

const chicago = {
  name: "Chicago, IL",
  latitude: 41.8781,
  longitude: -87.6298,
  timezone: "America/Chicago",
};
const detroit = {
  name: "Detroit, MI",
  latitude: 42.3314,
  longitude: -83.0458,
  timezone: "America/Detroit",
};
const fetch = vi.fn();

function renderPlanner() {
  vi.stubEnv("VITE_MAPTILER_KEY", "");
  vi.stubGlobal("fetch", fetch);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Planner />
    </QueryClientProvider>,
  );
}

// jsdom lacks the browser dialog methods. Playwright exercises native focus and Escape.
function mockDialog() {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
    this.dispatchEvent(new Event("close"));
  };
}

afterEach(() => {
  cleanup();
  fetch.mockReset();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
  document.cookie = "csrftoken=; Max-Age=0";
  window.history.replaceState(null, "", "/");
});

test("converts origin time to UTC and identifies both DST edge cases", () => {
  expect(
    possibleDepartures("2027-01-01T08:00", chicago.timezone)[0]?.value,
  ).toBe("2027-01-01T14:00:00.000Z");
  expect(possibleDepartures("2027-03-14T02:30", chicago.timezone)).toEqual([]);
  expect(possibleDepartures("2027-11-07T01:30", chicago.timezone)).toEqual([
    { label: "GMT-05:00", value: "2027-11-07T06:30:00.000Z" },
    { label: "GMT-06:00", value: "2027-11-07T07:30:00.000Z" },
  ]);
});

test("selects search results, requires a repeated time choice and sends CSRF-protected UTC", async () => {
  mockDialog();
  vi.spyOn(Date, "now").mockReturnValue(Date.parse("2030-10-31T13:00:00Z"));
  fetch
    .mockResolvedValueOnce(Response.json([chicago]))
    .mockResolvedValueOnce(Response.json([detroit]))
    .mockImplementationOnce(() => {
      document.cookie = "csrftoken=local-test";
      return Response.json({ status: "ok" });
    })
    .mockResolvedValueOnce(
      Response.json(
        {
          ...example,
          origin: chicago,
          destination: detroit,
          snapshot_available: true,
        },
        { status: 201 },
      ),
    );
  renderPlanner();
  fireEvent.change(screen.getByLabelText("Origin"), {
    target: { value: "Chicago" },
  });
  fireEvent.click(await screen.findByRole("button", { name: /Chicago, IL/ }));
  fireEvent.change(screen.getByLabelText("Destination"), {
    target: { value: "Detroit" },
  });
  fireEvent.click(await screen.findByRole("button", { name: /Detroit, MI/ }));
  fireEvent.change(screen.getByLabelText("Cargo weight"), {
    target: { value: "0" },
  });
  fireEvent.click(screen.getByLabelText(/Departure/));
  fireEvent.click(screen.getByRole("button", { name: "Next month" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Sunday, 3 November 2030" }),
  );
  fireEvent.change(screen.getByLabelText("Hour"), { target: { value: "01" } });
  fireEvent.change(screen.getByLabelText("Minute"), {
    target: { value: "30" },
  });
  expect(
    screen.getByRole<HTMLButtonElement>("button", { name: "Set departure" })
      .disabled,
  ).toBe(true);
  expect(fetch).toHaveBeenCalledTimes(2);
  fireEvent.click(screen.getByRole("radio", { name: "GMT-06:00" }));
  fireEvent.click(screen.getByRole("button", { name: "Set departure" }));
  fireEvent.click(screen.getByRole("button", { name: "Evaluate routes" }));
  await screen.findByText("Recommended");
  expect(fetch.mock.calls.map(([url]) => url)).toEqual([
    "/api/v1/locations/search/?q=Chicago",
    "/api/v1/locations/search/?q=Detroit",
    "/api/v1/health/",
    "/api/v1/journeys/",
  ]);
  const options = fetch.mock.calls[3]![1];
  expect(options.headers["X-CSRFToken"]).toBe("local-test");
  expect(JSON.parse(options.body)).toEqual({
    origin: chicago,
    destination: detroit,
    departure_time: "2030-11-03T07:30:00.000Z",
    load_weight_lbs: 0,
    checkpoint_interval_miles: 25,
  });
  expect(location.search).toBe("?journey_id=" + example.journey_id);
  fireEvent.click(screen.getByRole("button", { name: "Edit trip" }));
  fireEvent.change(screen.getByLabelText("Origin"), {
    target: { value: "Ch" },
  });
  expect(screen.queryByText("Recommended")).toBeNull();
  expect(location.search).toBe("");
});

test("reloads a saved evaluation without another POST", async () => {
  history.replaceState(null, "", "/?journey_id=" + example.journey_id);
  fetch.mockResolvedValueOnce(Response.json(example));
  renderPlanner();
  await screen.findByText(/Saved evaluation from/);
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(fetch.mock.calls[0]![0]).toBe(
    "/api/v1/journeys/" + example.journey_id + "/",
  );
  fireEvent.click(screen.getByRole("button", { name: "Edit trip" }));
  expect(screen.getByLabelText(/Departure/).textContent).toBe(
    "1 Jan 2027 · 08:00",
  );
});

async function submitLiveTrip(
  journeyResponse: Response,
  cargo = "45000",
  spacing?: "10" | "25" | "50",
) {
  mockDialog();
  vi.spyOn(Date, "now").mockReturnValue(Date.parse("2030-10-31T13:00:00Z"));
  fetch
    .mockResolvedValueOnce(Response.json([chicago]))
    .mockResolvedValueOnce(Response.json([detroit]))
    .mockImplementationOnce(() => {
      document.cookie = "csrftoken=local-test";
      return Response.json({ status: "ok" });
    })
    .mockResolvedValueOnce(journeyResponse);
  renderPlanner();
  fireEvent.change(screen.getByLabelText("Origin"), {
    target: { value: "Chicago" },
  });
  fireEvent.click(await screen.findByRole("button", { name: /Chicago, IL/ }));
  fireEvent.change(screen.getByLabelText("Destination"), {
    target: { value: "Detroit" },
  });
  fireEvent.click(await screen.findByRole("button", { name: /Detroit, MI/ }));
  fireEvent.change(screen.getByLabelText("Cargo weight"), {
    target: { value: cargo },
  });
  if (spacing)
    fireEvent.click(screen.getByRole("radio", { name: `${spacing} mi` }));
  fireEvent.click(screen.getByLabelText(/Departure/));
  fireEvent.click(screen.getByRole("button", { name: "Next month" }));
  fireEvent.click(
    screen.getByRole("button", { name: "Sunday, 3 November 2030" }),
  );
  fireEvent.change(screen.getByLabelText("Hour"), { target: { value: "01" } });
  fireEvent.change(screen.getByLabelText("Minute"), {
    target: { value: "30" },
  });
  fireEvent.click(screen.getByRole("radio", { name: "GMT-06:00" }));
  fireEvent.click(screen.getByRole("button", { name: "Set departure" }));
  fireEvent.click(screen.getByRole("button", { name: "Evaluate routes" }));
}

test("distinguishes truck access from a low weather score when no route qualifies", async () => {
  const route = example.routes[0]!;
  await submitLiveTrip(
    Response.json(
      {
        ...example,
        origin: chicago,
        destination: detroit,
        snapshot_available: true,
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
      },
      { status: 201 },
    ),
  );
  await screen.findByText("No eligible truck route found");
  expect(screen.getByText("Weather 1.00 / 5")).toBeDefined();
  expect(screen.getByText("Restricted road")).toBeDefined();
  expect(screen.getByText("Restricted section on Route A")).toBeDefined();
  expect(screen.queryByText("Recommended")).toBeNull();
});

test("keeps the recommendation when inspecting C and clears stale results", async () => {
  await submitLiveTrip(
    Response.json(
      {
        ...example,
        origin: chicago,
        destination: detroit,
        snapshot_available: true,
      },
      { status: 201 },
    ),
  );
  await screen.findByText("Recommended");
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
  await submitLiveTrip(
    Response.json({ message: "Forecast unavailable." }, { status: 503 }),
    "0",
    "50",
  );
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Forecast unavailable.",
  );
  const journeyCall = fetch.mock.calls.find(
    ([url]) => url === "/api/v1/journeys/",
  );
  expect(JSON.parse(journeyCall![1].body)).toMatchObject({
    load_weight_lbs: 0,
    checkpoint_interval_miles: 50,
  });
  expect(screen.getByLabelText<HTMLInputElement>("Cargo weight").value).toBe(
    "0",
  );
});

test("rejects negative load and leaves the network untouched", async () => {
  renderPlanner();
  fireEvent.change(screen.getByLabelText("Cargo weight"), {
    target: { value: "-1" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Evaluate routes" }));
  expect((await screen.findByRole("alert")).textContent).toContain(
    "zero or more",
  );
  expect(fetch).not.toHaveBeenCalled();
});

test("does not let a failed place search become a resolved origin", async () => {
  fetch.mockResolvedValueOnce(
    Response.json({ message: "Search unavailable." }, { status: 503 }),
  );
  renderPlanner();
  fireEvent.change(screen.getByLabelText("Origin"), {
    target: { value: "Chicago" },
  });
  await screen.findByText("Search unavailable.");
  fireEvent.change(screen.getByLabelText("Cargo weight"), {
    target: { value: "0" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Evaluate routes" }));
  await waitFor(() =>
    expect(screen.getByText(/Select an origin/)).toBeDefined(),
  );
  expect(fetch).toHaveBeenCalledTimes(1);
});
