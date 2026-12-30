/* global document, innerWidth */
import assert from "node:assert/strict";
import console from "node:console";
import { URL } from "node:url";
import { readFileSync } from "node:fs";
import { chromium } from "playwright";

const fixture = (file) =>
  JSON.parse(
    readFileSync(new URL("../../contracts/" + file, import.meta.url), "utf8"),
  );
const { request } = fixture("three-route-input.json");
const journey = { ...fixture("three-route.json"), snapshot_available: true };
const base = "http://127.0.0.1:5173";
const endpoint = "/api/v1/journeys/";
const saved = endpoint + journey.journey_id + "/";
const forecast = {
  width: 2,
  height: 2,
  bounds: [-1.65, 50.8, -0.16, 52.1],
  grid_points: [
    [-1.2, 51.7],
    [-0.4, 51.7],
    [-1.2, 51.1],
    [-0.4, 51.1],
  ],
  corridor_mask: [true, true, true, true],
  units: { wind: "mph", rain: "in/hr", snow: "in/hr" },
  reference_time: journey.departure_time,
  frames: Array.from({ length: 49 }, (_, hour) => ({
    hour,
    time: new Date(
      Date.parse(journey.departure_time) + hour * 3600000,
    ).toISOString(),
    wind: [hour, 0, 10, 20],
    rain: [1, 1, 1, 1],
    snow: [null, null, null, null],
  })),
};

async function intercept(page) {
  const calls = { trips: [], snapshots: 0, forecasts: 0, unexpected: [] };
  const release = Promise.withResolvers();
  page.on("pageerror", (error) => calls.unexpected.push(error.name));
  await page.route("**/*", async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const path = url.pathname;
    if (url.protocol === "blob:") return route.continue();
    if (url.origin !== base) {
      // Render the real geographic layers over a local, tile-free style.
      if (path.endsWith("/style.json")) {
        return route.fulfill({
          json: {
            version: 8,
            name: "Test",
            sources: {},
            layers: [
              {
                id: "bg",
                type: "background",
                paint: { "background-color": "#ecece8" },
              },
            ],
          },
        });
      }
      return route.fulfill({ json: {} });
    }
    if (!path.startsWith("/api/")) return route.continue();
    if (path === "/api/v1/locations/search/") {
      const q = url.searchParams.get("q");
      return route.fulfill({
        json: [request.origin, request.destination].filter((place) =>
          place.name.startsWith(q),
        ),
      });
    }
    if (path === "/api/v1/health/") {
      return route.fulfill({
        json: { status: "ok" },
        headers: { "set-cookie": "csrftoken=fixture; Path=/; SameSite=Lax" },
      });
    }
    if (path === endpoint && req.method() === "POST") {
      calls.trips.push({
        body: req.postDataJSON(),
        token: req.headers()["x-csrftoken"],
      });
      if (calls.trips.length > 1) {
        return route.fulfill({
          status: 503,
          json: {
            code: "provider_unavailable",
            message: "Routing temporarily unavailable.",
          },
        });
      }
      await release.promise;
      return route.fulfill({ status: 201, json: journey });
    }
    if (path === saved && req.method() === "GET") {
      calls.snapshots++;
      return route.fulfill({ json: journey });
    }
    if (path === saved + "heatmap/") {
      calls.forecasts++;
      return route.fulfill({ json: forecast });
    }
    calls.unexpected.push(path);
    return route.abort();
  });
  return { calls, release: release.resolve };
}

async function assertLayout(page) {
  await page.evaluate(() => document.fonts.ready);
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
    "Page overflows viewport",
  );
}

async function checkForecast(page, calls) {
  const button = (name) => page.getByRole("button", { name, exact: true });
  await page.locator(".fit,.diagram").first().waitFor({ timeout: 15000 });
  if (await page.locator(".diagram").isVisible()) {
    await page.getByText(/Basemap unavailable/).waitFor();
    assert.equal(calls.forecasts, 0);
    return "route diagram";
  }
  const pins = () =>
    page
      .locator(".pin")
      .evaluateAll((nodes) => nodes.map((node) => node.style.transform));
  const before = await pins();
  assert.equal(before.length, 2);
  assert.equal(calls.forecasts, 0);
  await button("Forecast").press("Enter");
  const slider = page.getByRole("slider", { name: "Forecast hour" });
  await slider.waitFor();
  await slider.press("Home");
  assert.match(
    await slider.getAttribute("aria-valuetext"),
    /^\+0 hours, 1 Jan/,
  );
  const canvas = page.locator(".map-canvas canvas");
  const first = await canvas.screenshot();
  for (let i = 0; i < 24; i++) await slider.press("ArrowRight");
  assert.match(
    await slider.getAttribute("aria-valuetext"),
    /^\+24 hours, 2 Jan/,
  );
  const middle = await canvas.screenshot();
  await slider.press("End");
  assert.match(
    await slider.getAttribute("aria-valuetext"),
    /^\+48 hours, 3 Jan/,
  );
  assert.notDeepEqual(first, middle, "Wind raster did not change at hour 24");
  assert.notDeepEqual(
    middle,
    await canvas.screenshot(),
    "Wind raster did not change at hour 48",
  );
  await button("Rain").click();
  await page.getByText("in/hr", { exact: true }).waitFor();
  await button("Snow").click();
  await page.getByText("No forecast data for this hour and layer.").waitFor();
  await assertLayout(page);
  await button("Hide forecast").click();
  await button("Forecast").click();
  await slider.waitFor();
  assert.equal(calls.forecasts, 1);
  assert.deepEqual(await pins(), before);
  return "geographic overlay";
}

async function testJourney(browser, viewport) {
  const page = await browser.newPage({
    viewport,
    serviceWorkers: "block",
    reducedMotion: "reduce",
  });
  page.setDefaultTimeout(8000);
  await page.clock.setFixedTime(new Date("2026-12-29T00:00:00Z"));
  const { calls, release } = await intercept(page);
  const button = (name) => page.getByRole("button", { name });
  const evaluate = button("Evaluate routes");
  const recommended = button(/Route B.*Recommended/);
  const explanation = page.getByText(journey.recommendation.explanation);
  try {
    await page.goto(base);
    await assertLayout(page);
    const origin = page.getByLabel("Origin", { exact: true });
    await origin.fill("Origin");
    await button(request.origin.name).waitFor();
    await origin.press("ArrowDown");
    await page.keyboard.press("Enter");
    await page.getByLabel("Destination", { exact: true }).fill("Destination");
    await button(request.destination.name).click();
    const departure = button(/^Departure /);
    await departure.click();
    await page.getByRole("dialog").waitFor();
    await page.keyboard.press("Escape");
    await page.getByRole("dialog").waitFor({ state: "hidden" });
    assert.ok(await departure.evaluate((node) => node.matches(":focus")));
    await departure.press("Enter");
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("ArrowRight");
    assert.equal(
      await button("Friday, 1 January 2027").getAttribute("aria-pressed"),
      "true",
    );
    await page.getByLabel("Hour", { exact: true }).fill("08");
    await page.getByLabel("Minute", { exact: true }).fill("00");
    await button("Set departure").click();
    await page.getByLabel("Cargo weight").fill("45000");
    await evaluate.click();
    await page.getByText(/Checking weather at each checkpoint/).waitFor();
    assert.ok(await button("Evaluating…").isDisabled());
    release();
    await explanation.waitFor();
    assert.deepEqual(calls.trips, [
      {
        body: {
          ...request,
          departure_time: new Date(request.departure_time).toISOString(),
        },
        token: "fixture",
      },
    ]);
    assert.equal(
      new URL(page.url()).searchParams.get("journey_id"),
      journey.journey_id,
    );
    assert.equal(await recommended.getAttribute("aria-pressed"), "true");
    await assertLayout(page);
    const timeline = page.locator("#checkpoints");
    if (await timeline.evaluate((row) => row.scrollWidth > row.clientWidth)) {
      await button("Next checkpoints").press("Enter");
      await page
        .locator('button[aria-label="Previous checkpoints"]:enabled')
        .waitFor();
      await button("Previous checkpoints").click();
      await page
        .locator('button[aria-label="Previous checkpoints"]:disabled')
        .waitFor();
      assert.equal(await timeline.evaluate((row) => row.scrollLeft), 0);
    }
    const details = page.getByRole("region", { name: "Checkpoint details" });
    await button(/Route A/).press("Enter");
    await button(/25 mi.*Severe/).press("Enter");
    await details.getByText("40 mph", { exact: true }).waitFor();
    await button(/Route C.*Excluded/).click();
    await button(/50 mi.*No Travel/).press("Enter");
    await details.getByText("48 mph", { exact: true }).waitFor();
    await button("Compare routes").click();
    await page.getByRole("table").waitFor();
    assert.equal(await page.getByRole("rowheader").count(), 3);
    assert.ok(
      await page
        .locator("#comparison")
        .evaluate((panel) => panel.scrollWidth <= panel.clientWidth),
    );
    await assertLayout(page);
    const map = await checkForecast(page, calls);
    await explanation.waitFor();
    assert.equal(await recommended.getAttribute("aria-pressed"), "false");
    await page.reload();
    await page.getByText(/Saved evaluation from/).waitFor();
    assert.equal(calls.snapshots, 1);
    assert.equal(calls.trips.length, 1);
    assert.equal(await recommended.getAttribute("aria-pressed"), "true");
    await button("Edit trip").click();
    await page.getByLabel("Cargo weight").fill("35000");
    await evaluate.click();
    await page.getByText("Routing temporarily unavailable.").waitFor();
    assert.equal(calls.trips.length, 2);
    assert.equal(await recommended.count(), 0);
    assert.equal(new URL(page.url()).searchParams.has("journey_id"), false);
    assert.deepEqual(calls.unexpected, []);
    console.log(
      `${viewport.width}×${viewport.height}: journey, keyboard inspection, comparison, ${map}, retrieval and error checks passed.`,
    );
  } finally {
    release();
    await page.close();
  }
}

const browser = await chromium.launch();
try {
  await testJourney(browser, { width: 1440, height: 900 });
  await testJourney(browser, { width: 390, height: 844 });
} finally {
  await browser.close();
}
