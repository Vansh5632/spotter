import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { Map as SDKMap } from "@maptiler/sdk";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { Forecast, drawFrame } from "../src/Forecast";
import type { components } from "../src/types/api";

const grid: components["schemas"]["Heatmap"] = {
  width: 2,
  height: 2,
  bounds: [-88, 41, -84, 43],
  corridor_mask: [true, false, true, true],
  grid_points: [
    [-87, 42.5],
    [-85, 42.5],
    [-87, 41.5],
    [-85, 41.5],
  ],
  units: { wind: "mph", rain: "in/hr", snow: "in/hr" },
  reference_time: "2027-01-01T08:00:00Z",
  frames: Array.from({ length: 49 }, (_, hour) => ({
    hour,
    time: new Date(Date.UTC(2027, 0, 1, 8 + hour)).toISOString(),
    wind: [10, 20, null, 0],
    rain: [0.2, null, 0.5, 1],
    snow: [null, null, null, null],
  })),
};
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function setup(response: Response) {
  const request = vi.fn().mockResolvedValue(response);
  vi.stubGlobal("fetch", request);
  const source = { updateImage: vi.fn() };
  const map = {
    addSource: vi.fn(),
    addLayer: vi.fn(),
    fitBounds: vi.fn(),
    getSource: () => source,
    getLayer: () => true,
    removeLayer: vi.fn(),
    removeSource: vi.fn(),
  };
  const context = { fillRect: vi.fn(), clearRect: vi.fn(), fillStyle: "" };
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(
    context as unknown as CanvasRenderingContext2D,
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Forecast map={map as unknown as SDKMap} journeyId="sample" />
    </QueryClientProvider>,
  );
  return { request, source, map, context };
}

test("draws NW to SE, skips missing or masked values and retains a valid zero", () => {
  const canvas = document.createElement("canvas");
  const colors: string[] = [];
  const context = {
    clearRect: vi.fn(),
    fillStyle: "",
    fillRect: vi.fn(() => colors.push(context.fillStyle)),
  };
  vi.spyOn(canvas, "getContext").mockReturnValue(
    context as unknown as CanvasRenderingContext2D,
  );
  drawFrame(canvas, grid, 0, "wind");
  expect(context.clearRect).toHaveBeenCalledWith(0, 0, 2, 2);
  expect(context.fillRect.mock.calls).toEqual([
    [0, 0, 1, 1],
    [1, 1, 1, 1],
  ]);
  expect(colors).toEqual(["#6ec6de", "#c7e9f1"]);
  drawFrame(canvas, grid, 48, "wind");
  expect(colors.slice(2)).toEqual(colors.slice(0, 2));
});

test("loads once, uses the four raster corners, and updates the same source across hours and layers", async () => {
  const { request, source, map } = setup(Response.json(grid));
  expect(request).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Forecast" }));
  const slider = await screen.findByRole("slider", { name: "Forecast hour" });
  expect(slider.getAttribute("min")).toBe("0");
  expect(slider.getAttribute("max")).toBe("48");
  expect(screen.getByText("mph")).toBeDefined();
  await waitFor(() => expect(source.updateImage).toHaveBeenCalledTimes(1));
  expect(map.addSource).toHaveBeenCalledWith("corridor-forecast", {
    type: "image",
    coordinates: [
      [-88, 43],
      [-84, 43],
      [-84, 41],
      [-88, 41],
    ],
  });
  expect(map.addLayer).toHaveBeenCalledWith(
    expect.objectContaining({ type: "raster" }),
    "outline",
  );
  fireEvent.change(slider, { target: { value: "24" } });
  await waitFor(() => expect(source.updateImage).toHaveBeenCalledTimes(2));
  expect(slider.getAttribute("aria-valuetext")).toContain("+24 hours");
  fireEvent.change(slider, { target: { value: "48" } });
  fireEvent.click(screen.getByRole("button", { name: "Rain" }));
  expect(screen.getByText("in/hr")).toBeDefined();
  expect(slider.getAttribute("aria-valuetext")).toContain("3 Jan 2027");
  await waitFor(() => expect(source.updateImage).toHaveBeenCalledTimes(3));
  fireEvent.click(screen.getByRole("button", { name: "Snow" }));
  expect(screen.getByText(/No forecast data/)).toBeDefined();
  expect(map.addLayer).toHaveBeenCalledTimes(1);
  expect(map.fitBounds).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Hide forecast" }));
  expect(map.removeLayer).toHaveBeenCalledWith("corridor-forecast");
  expect(map.removeSource).toHaveBeenCalledWith("corridor-forecast");
  fireEvent.click(screen.getByRole("button", { name: "Forecast" }));
  expect(request).toHaveBeenCalledTimes(1);
  expect(request.mock.calls[0]![0]).toBe("/api/v1/journeys/sample/heatmap/");
});

test.each([
  Response.json({}, { status: 503 }),
  Response.json({ ...grid, frames: grid.frames.slice(0, 48) }),
])("isolates invalid or unavailable forecasts", async (response) => {
  const { request, map } = setup(response);
  fireEvent.click(screen.getByRole("button", { name: "Forecast" }));
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Forecast unavailable",
  );
  expect(request).toHaveBeenCalledTimes(1);
  expect(map.addLayer).not.toHaveBeenCalled();
  expect(screen.queryByRole("slider")).toBeNull();
});
