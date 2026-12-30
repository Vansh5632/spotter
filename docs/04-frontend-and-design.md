# 04 — Frontend, UX and visual system

## 1. Stack (agreed)

React + TypeScript + Vite; Tailwind CSS; shadcn/ui component primitives; TanStack Query for server state; React Hook Form + Zod for forms; browser Fetch API. React hooks for local UI state. MapTiler SDK with WebGL map, GeoJSON for routes/markers, Canvas-based absolute weather intensity rendering as geographic raster overlays. Phosphor Icons (@phosphor-icons/react) for general UI, Meteocons for weather (static for dense maps; selective animation in detail), Manrope for interface text, IBM Plex Mono for measurements. Vitest, React Testing Library, Playwright, ESLint and Prettier.

Avoid Next.js, Redux, Axios, multiple map engines, heavy animation libraries and extra chart libraries initially. Risk distributions can use CSS/HTML bars. Recharts only if justified later. Replace default Lucide icons from UI primitives with the selected icon family where practical; maintain a single visual style.

## 2. Original design direction

Industrial minimalism / weather intelligence. A hybrid map-first operations dashboard (chosen Option A + expanded route comparison from Option B). Existing tool references were research inspiration only: Trucker Path Command organization, Drive Weather and Weather on the Way checkpoint/ETA readability, Windy layer and timeline interactions, Highway Weather comparison. Do NOT copy any proprietary interface, brand, imagery or assets. The actual app is an original layout.

- Desktop: planning/sidebar about 25–30% width and map about 70–75%; expandable bottom analysis panel for route comparison and chronological checkpoints. Controls must not obscure map attribution or essential route details.
- Mobile: stack form, map and route summary; collapsible detail drawer; appropriately sized touch controls. Make the map usable without forcing users to scroll through large decorative content.
- Initial state: form and neutral map, meaningful empty status. No fake journey results.
- Form: origin/destination search and selection, departure date/time with origin timezone, cargo weight in lbs, 10/25/50-mile interval (default 25), explicit evaluate action. Validate on client for usability, backend authoritative.
- Sidebar: recommended route prominently indicated, show all candidate routes including excluded (reason, elapsed time, ETA, miles, mean score or unavailable). User selection/highlighting is not a change to recommendation.
- Expandable analysis: aligned comparison metrics, absolute risk miles (and optional proportional bars), reason why winning route wins; checkpoint timeline ordered by elapsed distance/ETA. Show primary deciding criterion and tradeoffs, do not suggest No Travel is safe. Route labels independent of risk colors.
- Map: zoom/pan/fit to routes, origin/destination markers, three routes where available, risk-colored road geometry and checkpoint markers, selected route outline/line weight, route label and accessible list of checkpoints. The map rebuilds each risk-colored slice from the route LineString, `vertex_start`/`vertex_end` and the checkpoint endpoints. At low zoom, manage clustering/marker visibility without losing access to data; selected route on top where paths overlap. Forecast is available on the MapTiler map. The diagram fallback labels Forecast as unavailable.
- Click a checkpoint: distance, actual ETA and zone, wind/rain/snow values and units, load, individual and adjusted risk, final risk/score and triggered rule(s). Unknown shown explicitly.
- Heatmap: selectable Wind / Rain / Snow layers, slider 0 through 48 inclusive, absolute units and timestamp; optionally playback/pause with no auto-play on page load, reduced-motion support. Heatmap opacity and visibility may be controlled so risk-colored lines are legible. Do not conflate risk legend and absolute weather intensity legend.
- Distinct loading/error states for location search, evaluation and heatmap. Valid journey with fewer routes, no eligible routes, incomplete data and heatmap failure must be readable. Don't retain outdated active recommendation after edited inputs without clearly marking stale view.

## 3. Visual language

| Token | Value / role |
|---|---|
| Midnight | #0F202B — text/header |
| Teal | #087F8C — primary actions and active control |
| Canvas | #F1F5F9 — neutral background |
| Surface | #FFFFFF — cards and inset panels |
| Low | #16A34A |
| Moderate | #CA8A04 |
| High | #EA580C |
| Severe | #DC2626 |
| No Travel | #7F1D1D |
| Unknown | #64748B |

Risk palette is a starting design palette; ensure actual contrast against light map surfaces. Use text, icons/patterns, line treatments and labels alongside hue. Use neutral/teal selection outlines rather than hijacking risk colors. Use tabular/mono values for miles, mph, lbs, timestamps, score. Clear focus rings, semantic accessible buttons/labels, keyboard-operable forecast slider, direct data list for keyboard/screen-reader users, legible text and sufficient contrast. Validate with WCAG 2.2 guidance, automated tools plus manual checks.

Original assets: own route-inspired logo (no Spotter logo/brand mimicry), lightweight custom markers for origin/destination/checkpoint/No Travel, muted road basemap, weather intensity palettes, minimal empty/error illustrations only if useful, skeletons. Phosphor regular/duotone/fill weights as appropriate; use Meteocons sparingly and preserve license attribution. Keep weather chart units visible. Use no redundant decoration, marketing sections, unrelated imagery or filler copy.

## 4. Data and component architecture

```text
frontend/src/
  main.tsx              # planner entry
  Planner.tsx           # live journey shell
  JourneyForm.tsx       # origin, destination, departure, cargo, spacing
  LocationSearch.tsx    # suggestion search
  DeparturePicker.tsx   # origin-local calendar and time
  Results.tsx           # route list, comparison, checkpoints
  LiveMap.tsx           # MapTiler map, segments, Forecast
  JourneyMap.tsx        # diagram fallback
  Forecast.tsx          # 0–48 h overlay
  api.ts
  types.ts              # shared types and segmentCoordinates()
  types/api.d.ts        # generated from OpenAPI
  clock.ts
  style.css
  components/ui/        # button, input
```

- React Hook Form/Zod checks form; server validates and computes. Share enum/types via a documented API contract, not independent duplicate risk algorithms.
- TanStack Query handles geocoding queries, mutation/evaluate result, journey retrieval, heatmap query, aborts/caching/error handling. Configure stale/retry policy for forecast context; no automatic costly reruns.
- UI state: selected route ID, selected checkpoint, forecast hour, selected layer, panel state, viewport. Keep map instance persistent, separate map data updates from state and manage lifecycle/listeners.
- New origin/destination/departure/interval: invalidate old evaluation and submit new one; load edits require backend reevaluation, can reuse valid route/forecast data. Selection, zoom, slider and layer changes do not recalculate route score.
- API secrets stay server-side (public restricted map tile key exception).

## 5. Heatmap rendering

Render absolute weather intensities, not a conventional heatmap showing density of sample points. Draw colors representing measurements per grid cell/continuous interpolation, with fixed physical-unit scales per variable across frames. Clip to corridor validity mask; unknown cells transparent or neutral hatched with legend. Use geographically appropriate projections when generating raster image bounds/coordinates; avoid misleading interpolation across large missing areas; indicate sampled/interpolated estimates and actual forecast resolution. Route geometry remains above raster. For Canvas/ImageData frames, use existing image/raster source replacement supported by pinned SDK; confirm in prototype. Cache raw arrays/decoded frames with bounded memory, cancel unnecessary rendering, avoid rebuilding map on each slider movement. Keep the ETA-based route evaluation independent from displayed map time.

If raster approach fails a feasibility test, propose an alternative (e.g. grid fill layer) to the user with tradeoffs; do not silently change data source to a prebuilt current-weather-only overlay. Prebuilt MapTiler weather was considered but not selected for core visualization because it could disagree with Open-Meteo scoring data.

## 6. UX acceptance

- Map-first dashboard with recommended vs selected route clearly distinct.
- All required map/route/checkpoint/summary data available; no fabricated status.
- Risk bar represents actual distance distribution; comparison shows absolute Severe and High miles before average/time.
- Real timestamps and timezone semantics are visible for ETA vs forecast layer.
- Slider and layer changes affect only weather visualization; no external weather call per slider change after frames are loaded.
- Accessible labels/legend; map not the only way to understand recommendations.
- No claim “guaranteed safe”; use “recommended under the assignment model” and “forecast estimate,” appropriate visibility for No Travel/Unknown.
