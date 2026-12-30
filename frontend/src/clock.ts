// Compare civil time in the origin zone, independently of the browser's timezone.
function localStamp(instant: number, zone: string): string {
  const parts = new Intl.DateTimeFormat("sv-SE", {
    timeZone: zone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(instant);
  const part = (key: string) => parts.find((p) => p.type === key)?.value;
  return `${part("year")}-${part("month")}-${part("day")}T${part("hour")}:${part("minute")}`;
}

export function localInput(instant: string, zone: string) {
  return localStamp(Date.parse(instant), zone);
}

export function possibleDepartures(
  local: string,
  zone: string | null | undefined,
) {
  if (!zone || !local) return [];
  const wall = Date.parse(local + "Z");
  if (!Number.isFinite(wall)) return [];
  // Sample both sides of a clock change and retain only exact round trips.
  const options = new Map<string, string>();
  for (const hours of [-36, 0, 36]) {
    const sample = wall + hours * 3_600_000;
    const offset = Date.parse(localStamp(sample, zone) + "Z") - sample;
    const instant = wall - offset;
    if (localStamp(instant, zone) === local) {
      const label = new Intl.DateTimeFormat("en", {
        timeZone: zone,
        timeZoneName: "longOffset",
      })
        .formatToParts(instant)
        .find((p) => p.type === "timeZoneName")?.value;
      options.set(new Date(instant).toISOString(), label ?? zone);
    }
  }
  return Array.from(options, ([value, label]) => ({ value, label }));
}
