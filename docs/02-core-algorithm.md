# 02 — Normative core algorithm

This is the agreed conceptual business logic. Do not substitute an alternative weighted scoring model. All route examples are synthetic. Implement pure functions with deterministic unit tests.

## 1. Inputs and relation

```text
origin, destination, departure, load, checkpoint interval
  -> distinct truck-oriented candidate routes (request primary + 2 alternatives)
  -> route geometry and cumulative distance/duration
  -> checkpoints + ETA
  -> ETA/location-matched weather (wind, rain, snow)
  -> independent risk categories + load adjustment on wind
  -> final checkpoint risk
  -> risk-classified segments
  -> route risk-mile totals + average + travel duration
  -> filter ineligible routes; compare eligible routes lexicographically
```

Separate visualization path: routes -> buffered corridor -> weather grid/time series -> map overlay with 0–48 h slider. Changing slider hour/layer cannot change route risk or recommendation.

## 2. Validation

- Origin and destination: required, resolvable, distinct; disambiguate ambiguous names, validate coordinates. Reject an effectively zero-length journey.
- Departure: valid timezone-aware timestamp, not in the past; reject if departure is outside forecast coverage needed for initial evaluation.
- Load: finite, non-negative lbs; zero allowed; no arbitrary upper limit in assignment. Cargo load is not gross vehicle weight.
- Interval: one of 10, 25, 50 miles; 25 default. All routes use the same interval.
- Return available distinct routes if fewer than three. Return a clear no-route result if none; do not synthesize or duplicate alternatives.
- Known truck restrictions/road closures make a route ineligible; note that missing truck dimensions, gross weight, and provider coverage prevent comprehensive route compliance checks.
- Invalid values (null, NaN, infinity, negative weather measurements) and out-of-coverage data are not zero. They are unavailable/Unknown.

## 3. Checkpoints and ETA

For a positive distance D (miles), interval delta (miles):

```text
N = ceil(D / delta) + 1                     # includes both origin and destination
d_i = min(i * delta, D), i = 0 ... N - 1
ETA_i = departure_time + cumulative_duration_at(d_i)
```

Examples: 100 mi / 25 -> [0,25,50,75,100]; 120 mi -> [0,25,50,75,100,120]; 15 mi -> [0,15]. Destination appears once; tolerate floating representation when detecting exact multiples.

Use cumulative route progress points (TomTom provides distance and duration anchors tied to geometry indices; exact field names depend on API version). Locate target distance along route geometry, interpolate within the surrounding distance/time anchors, preserve original route shape, and use endpoint totals from the provider. If progress anchors are sparse, interpolate using traveled geometric length through intervening vertices, not raw point count; never approximate entire journey with constant speed if detailed data are missing. Missing or invalid route timing means incomplete route evaluation, not invented ETAs.

For neighboring valid anchors (distance d_a <= d_i <= d_b, duration t_a and t_b) with positive length:
```text
f = (d_i - d_a) / (d_b - d_a)
t_i = t_a + f * (t_b - t_a)
```
Canonical provider quantities: meters/seconds; 1 mile = 1609.344 m. Convert to miles for reporting and segment lengths. Use UTC internally and show clearly labeled local time with date/time zone. Arrival at destination is departure plus route duration. ETAs are estimates (no additional weather-delay feedback loop was agreed).

## 4. Forecast matching and normalized units

- At every checkpoint, use its own geographic coordinate and ETA, not current conditions. Retrieve hourly forecasts covering actual ETA; unavailable times become Unknown, never perpetuate the last hour indefinitely.
- Wind = wind_speed_10m in mph. Rain = large-scale rain + convective showers, converted to inches per 1-hour interval. Snow = fresh snowfall depth converted to inches per 1-hour interval, not snow depth on ground or liquid-water-equivalent snow.
- Open-Meteo precipitation accumulations are labeled by the preceding hour; do not equate total precipitation to rain, and do not assume the timestamp represents the next hour's accumulation.
- Proposed matching convention for implementation review: use precipitation bucket ending at the relevant hour (e.g. 09:30 belongs to the 09:00–10:00 bucket labelled 10:00), with exact-hour endpoints explicitly defined and tested; for instantaneous wind consider interpolation between enclosing timestamps only when both are valid. Confirm this policy against real provider payloads before implementation (doc 08). Declare aggregation resolution; do not claim sub-hour observational precision.
- Convert units from response metadata, not from an assumed unit. Keep raw measurement precision through classification (round for display only). Preserve source/model/provider, valid time, issue time if supplied and retrieval time; do not present retrieval as issuance.
- No extrapolation. If a valid parameter already independently produces No Travel, use No Travel even when other fields are missing. Otherwise an unavailable parameter yields Unknown.

## 5. Weather threshold rules (approved exact bounds)

Wind/rain/snow are finite and nonnegative. Values outside that domain are invalid. Endpoints assigned to higher-risk bands where the original PDF overlaps, except explicit strict No Travel thresholds.

| Risk | Score | Wind W (mph) | Rain R (in/hr) | Snow S (in/hr) |
|---|---:|---|---|---|
| Low | 1 | 0 <= W < 25 | 0 <= R < 0.10 | 0 <= S < 0.5 |
| Moderate | 2 | 25 <= W < 35 | 0.10 <= R < 0.25 | 0.5 <= S < 1.0 |
| High | 3 | 35 <= W < 45 | 0.25 <= R < 0.50 | 1.0 <= S < 2.0 |
| Severe | 4 | 45 <= W < 55 | 0.50 <= R <= 1.00 | 2.0 <= S <= 3.0 |
| No Travel | 5 | W >= 55 | R > 1.00 | S > 3.0 |
| Unknown | null | missing/invalid | missing/invalid | missing/invalid |

Scale is **1–5**; this is an ordinal convention with equal intervals for averaging, NOT measured accident probability or a scientifically calibrated severity scale. Low means low under this model, not zero risk.

## 6. Load-dependent rules

Apply strictly to wind; do not change rain or snowfall classifications.

Order matters (highest applicable risk first):
1. W >= 55 mph: No Travel, any load.
2. 45 <= W < 55 AND load > 30,000 lbs: No Travel.
3. 35 <= W < 45 AND load > 40,000 lbs: Severe.
4. Otherwise original wind risk.

These load rules are from the PDF and are retained exactly, even though real-world blow-over risk may differ. Do not add real-world risk factors to scoring. Weight thresholds are strict: 30,000 and 40,000 do NOT trigger their respective escalation; 30,001 and 40,001 do. Use maximum risk between existing and adjusted wind risk; load does not reduce risk.

## 7. Final checkpoint risk

```text
if any valid component (including load-adjusted wind) is NO_TRAVEL:
    final = NO_TRAVEL
elif any required component is UNKNOWN:
    final = UNKNOWN
else:
    final = max(load_adjusted_wind, rain_risk, snow_risk) by score
```

Retain all component classifications, final risk, numeric score or null, and explainable reasons for triggered thresholds.

## 8. Segment risk and route aggregation

For adjacent checkpoints i and i+1:

```text
segment_length_i = d_(i+1) - d_i
segment_risk_i =
    NO_TRAVEL if either endpoint is NO_TRAVEL
    UNKNOWN if either endpoint is UNKNOWN (and neither NO_TRAVEL)
    max(endpoint risks) otherwise
```

Segment geometry is the sliced road polyline between checkpoints, not a direct line between coordinates. Assign the entire segment the higher endpoint risk as a conservative approximation; actual conditions between samples may be different. Do not interpolate weather risk classifications to create false precision.

Risk miles for category k: sum lengths of all segments in k (exactly one category per segment). Total of Low + Moderate + High + Severe + No Travel + Unknown miles must equal route distance, within numeric tolerance. Total travel duration is the provider estimate.

For completed routes, average risk is distance weighted:
```text
mean = sum(segment_length_i * segment_score_i) / total_route_distance
```
Use scores 1..5. No Travel contributes score 5 to a fully known route's informational average, but the route is ineligible; never recommend based on that average. If any required checkpoint forecast is Unknown, the route has incomplete data and average is null (even if a known No Travel segment covers that unknown checkpoint). Do not compute an average over just the known fraction. Use full precision for comparisons; display e.g. two decimals.

Route summary includes distance, duration, arrival, all six risk-mile categories, average or null, data completeness, eligibility and reasons.

## 9. Eligibility and recommendation

No Travel is a hard constraint. Known No Travel on any checkpoint/segment makes the route ineligible. Unknown checkpoint(s), missing route timing or a detected restriction make the route ineligible as well. Record all reasons, not only the primary one. No Travel and restriction/unknown are distinct reasons; choose a consistent display precedence and preserve the underlying flags.

Only eligible routes participate in ranking:
```text
sort by (severe_miles, high_miles, average_risk, duration_seconds) ascending
```

Compare the next field only when the prior field is equal; do not introduce weighted travel-time tradeoffs or percentages instead of miles. Define a documented numerical tolerance/precision to prevent noise-driven tie breaks while avoiding arbitrary rounding; actual criteria values displayed may be rounded independently (see open item doc 08). If all fields tie, return all equally recommended route IDs. If no routes eligible, return no recommendation; show original alternatives, reasons and a clear status.

## 10. Worked end-to-end synthetic example

User: 45,000 lbs, 25-mile interval, 08:00 departure. Simulated routes:

| Route | Distance mi | Duration min | Destination ETA |
|---|---:|---:|---|
| A | 100 | 120 | 10:00 |
| B | 125 | 150 | 10:30 |
| C | 75 | 90 | 09:30 |

All unstated rain = 0.05 in/hr, snow = 0, wind = 20 mph.

| Route | Checkpoint mi | ETA | Changed weather | Final risk |
|---|---:|---|---|---|
| A | 0 | 08:00 | baseline | Low |
| A | 25 | 08:25 | wind 40 | Severe (load) |
| A | 50 | 09:00 | baseline | Low |
| A | 75 | 09:30 | rain 0.30 | High |
| A | 100 | 10:00 | baseline | Low |
| B | 0 | 08:00 | baseline | Low |
| B | 25 | 08:30 | wind 30 | Moderate |
| B | 50 | 09:00 | snow 1.2 | High |
| B | 75 | 09:30 | rain 0.15 | Moderate |
| B | 100 | 10:00 | baseline | Low |
| B | 125 | 10:30 | baseline | Low |
| C | 0 | 08:00 | baseline | Low |
| C | 25 | 08:30 | baseline | Low |
| C | 50 | 09:00 | wind 48 | No Travel (load) |
| C | 75 | 09:30 | baseline | Low |

| Route | Low mi | Moderate mi | High mi | Severe mi | No Travel mi | Unknown mi | Average | Eligible |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| A | 0 | 0 | 50 | 50 | 0 | 0 | 3.50 | Yes |
| B | 25 | 50 | 50 | 0 | 0 | 0 | 2.20 | Yes |
| C | 25 | 0 | 0 | 0 | 50 | 0 | 3.6667 | No |

Expected: B wins despite 30 additional minutes compared with A, because it has fewer Severe miles. C is excluded despite its shortest duration. Checks: A = (50*3+50*4)/100; B = (25*1+50*2+50*3)/125; C = (25*1+50*5)/75. Use this as a deterministic integration/E2E fixture (not a live forecast).

## 11. Weather corridor visualization

Construct a geographic buffer around all candidate route polylines (not just their bounding box or the selected route). Generate a weather grid within/near it, collect hourly wind/rain/snow and mask areas without data. Resolution may adapt to corridor size within a chosen budget; this is independent of checkpoint interval. The selected slider value addresses 49 frames (0–48 inclusive) at a shared forecast reference; show actual timestamp plus relative hour. Do not alter departure, checkpoint ETAs, risk or recommendations. If forecast coverage is missing, show unavailable cells/frames; never draw fabricated intensity. Document chosen reference time, grid method and limits (doc 08).
