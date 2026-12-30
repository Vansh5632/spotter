import type { Journey, Trip, Place } from "./types";

async function read(response: Response) {
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    throw new Error(
      typeof data?.message === "string"
        ? data.message
        : "The service is unavailable. Try again.",
    );
  }
  return data;
}

export async function searchLocations(
  query: string,
  signal: AbortSignal,
): Promise<Place[]> {
  const data = await read(
    await fetch("/api/v1/locations/search/?q=" + encodeURIComponent(query), {
      signal,
    }),
  );
  if (!Array.isArray(data))
    throw new Error("Unable to find places. Try again.");
  return data;
}

async function readJourney(response: Response): Promise<Journey> {
  const data = await read(response);
  if (!Array.isArray(data.routes) || !data.recommendation || !data.journey_id) {
    throw new Error("The journey response is incomplete. Try again.");
  }
  return data;
}

export async function snapshot(id: string, signal: AbortSignal) {
  return readJourney(
    await fetch(`/api/v1/journeys/${encodeURIComponent(id)}/`, { signal }),
  );
}

function csrfToken() {
  return document.cookie
    .split("; ")
    .find((cookie) => cookie.startsWith("csrftoken="))
    ?.slice(10);
}

export async function evaluate(trip: Trip, preview: boolean) {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  const signal = AbortSignal.timeout(30000);
  if (!preview) {
    if (!csrfToken())
      await read(await fetch("/api/v1/health/", { signal, cache: "no-store" }));
    const token = csrfToken();
    if (!token)
      throw new Error("Enable cookies and reload to evaluate routes.");
    headers["X-CSRFToken"] = decodeURIComponent(token);
  }
  return readJourney(
    await fetch(preview ? "/api/v1/preview/evaluate/" : "/api/v1/journeys/", {
      method: "POST",
      headers,
      body: JSON.stringify(trip),
      signal,
    }),
  );
}
