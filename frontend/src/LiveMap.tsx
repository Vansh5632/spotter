import { useEffect, useRef, useState, useEffectEvent } from "react";
import { CornersOutIcon } from "@phosphor-icons/react/CornersOut";
import type { Map as SDKMap, GeoJSONSource } from "@maptiler/sdk";
import { Button } from "./components/ui/button";
import { bounds, type MapProps } from "./JourneyMap";
import { risks, segmentCoordinates } from "./types";
import { Forecast } from "./Forecast";

const fit = (map: SDKMap, props: Pick<MapProps, "trip" | "routes">) => {
  if (!props.trip) return;
  const { west, east, south, north } = bounds(props);
  const narrow = map.getContainer().clientWidth < 680;
  const padding = narrow
    ? { top: 100, right: 112, bottom: 58, left: 60 }
    : { top: 85, right: 90, bottom: 58, left: 78 };
  map.fitBounds(
    [
      [west, south],
      [east, north],
    ],
    {
      padding,
      duration: 0,
      maxZoom: 12,
    },
  );
};

export function LiveMap(
  props: MapProps & { apiKey: string; onFailure: () => void },
) {
  const container = useRef<HTMLDivElement>(null);
  const [instance, setInstance] = useState<{
    map: SDKMap;
    sdk: typeof import("@maptiler/sdk");
  }>();
  const map = instance?.map;
  const { routes, active, checkpoint, select, trip, apiKey } = props;
  const fail = useEffectEvent(() => props.onFailure());
  const pick = useEffectEvent((routeId: string, pointId?: string) => {
    const route = routes?.find((r) => r.route_id === routeId);
    if (route)
      select(
        route,
        route.checkpoints.find((p) => p.id === pointId),
      );
  });

  useEffect(() => {
    let disposed = false;
    let instance: SDKMap | undefined;
    const timeout = window.setTimeout(() => fail(), 12000);
    async function start() {
      const sdk = await import("@maptiler/sdk");
      await import("@maptiler/sdk/style.css");
      if (disposed || !container.current) return;
      if (sdk.getWebGLSupportError()) return fail();
      sdk.config.telemetry = false;
      const map = new sdk.Map({
        container: container.current,
        apiKey,
        style: sdk.MapStyle.BRIGHT.PASTEL,
        center: [0, 0],
        zoom: 2,
        geolocateControl: false,
        terrainControl: false,
        fullscreenControl: false,
        navigationControl: "top-right",
        scaleControl: false,
        projection: "mercator",
        dragRotate: false,
      });
      instance = map;
      map.on("webglContextLost", () => fail());
      map.on("error", () => {
        if (!map.isStyleLoaded()) fail();
      });
      map.once("load", () => {
        if (disposed) return;
        clearTimeout(timeout);
        map.addSource("routes", {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        });
        for (const layer of ["outline", "segments"]) {
          map.addLayer({
            id: layer,
            type: "line",
            source: "routes",
            filter: [
              "all",
              ["==", ["geometry-type"], "LineString"],
              ["!", ["has", "restricted"]],
            ],
            layout: {
              "line-cap": "round",
              "line-join": "round",
              "line-sort-key": ["get", "priority"],
            },
            paint: {
              "line-width": [
                "+",
                ["get", "width"],
                layer === "outline" ? 4 : 0,
              ],
              "line-color": layer === "outline" ? "#fff" : ["get", "color"],
            },
          });
        }
        map.addLayer({
          id: "restrictions",
          type: "line",
          source: "routes",
          filter: ["has", "restricted"],
          paint: {
            "line-color": "#5b21b6",
            "line-width": 8,
            "line-dasharray": [1.2, 0.8],
          },
        });
        map.addLayer({
          id: "checkpoints",
          type: "circle",
          source: "routes",
          filter: ["==", ["geometry-type"], "Point"],
          layout: { "circle-sort-key": ["get", "priority"] },
          paint: {
            "circle-radius": ["get", "radius"],
            "circle-color": ["get", "color"],
            "circle-stroke-color": "#fff",
            "circle-stroke-width": 2.5,
          },
        });
        map.addLayer({
          id: "route-labels",
          type: "symbol",
          source: "routes",
          filter: ["has", "label"],
          layout: {
            "text-field": ["get", "label"],
            "text-font": ["Open Sans Bold"],
            "text-offset": [0, -1.4],
            "text-size": 14,
            "text-allow-overlap": true,
          },
          paint: {
            "text-color": "#0f202b",
            "text-halo-color": "white",
            "text-halo-width": 2,
          },
        });
        const layers = ["restrictions", "segments", "checkpoints"];
        map.on("mouseenter", layers, () => {
          map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", layers, () => {
          map.getCanvas().style.cursor = "";
        });
        map.on("click", layers, (event) => {
          const feature = event.features?.[0]?.properties;
          if (feature) pick(feature.routeId, feature.pointId);
        });
        setInstance({ map, sdk });
      });
    }
    void start().catch(() => {
      if (!disposed) fail();
    });
    return () => {
      disposed = true;
      clearTimeout(timeout);
      instance?.remove();
    };
  }, [apiKey]);

  useEffect(() => {
    if (!instance || !trip) return;
    const { map, sdk } = instance;
    const markers = [trip.origin, trip.destination].map((place, index) => {
      const element = document.createElement("div");
      element.className = index ? "pin end" : "pin";
      const label = document.createElement("span");
      label.textContent = place.name;
      label.title = place.name;
      element.append(label);
      return new sdk.MarkerMLGL({ element })
        .setLngLat([place.longitude, place.latitude])
        .addTo(map);
    });
    return () => markers.forEach((marker) => marker.remove());
  }, [instance, trip]);

  useEffect(() => {
    if (!map) return;
    const refit = () => fit(map, { trip, routes });
    refit();
    const subscription = map.on("resize", refit);
    return () => subscription.unsubscribe();
  }, [map, routes, trip]);

  useEffect(() => {
    if (!map) return;
    const features = (routes ?? []).flatMap((route) => {
      const routeId = route.route_id;
      const priority = routeId === active ? 1 : 0;
      const lines = route.segments.map((segment) => ({
        type: "Feature" as const,
        geometry: {
          type: "LineString" as const,
          coordinates: segmentCoordinates(route, segment),
        },
        properties: {
          color: risks[segment.risk_level].color,
          routeId,
          priority,
          width: priority ? 7 : 4,
        },
      }));
      const points = route.checkpoints.slice(1, -1).map((point) => ({
        type: "Feature" as const,
        geometry: {
          type: "Point" as const,
          coordinates: [point.longitude, point.latitude],
        },
        properties: {
          color: risks[point.risk.final_risk].color,
          routeId,
          pointId: point.id,
          priority,
          radius: point.id === checkpoint?.id ? 11 : priority ? 7 : 5,
          ...(point.sequence === Math.floor(route.checkpoints.length / 2)
            ? { label: routeId }
            : {}),
        },
      }));
      const restrictions = (route.summary.restricted_sections ?? []).map(
        (geometry) => ({
          type: "Feature" as const,
          geometry,
          properties: { routeId, restricted: true },
        }),
      );
      return [...lines, ...restrictions, ...points];
    });
    (map.getSource("routes") as GeoJSONSource).setData({
      type: "FeatureCollection",
      features,
    });
  }, [map, routes, active, checkpoint]);

  return (
    <>
      <div className="map-canvas" ref={container} />
      {map && props.journeyId && props.routes?.length ? (
        <Forecast key={props.journeyId} map={map} journeyId={props.journeyId} />
      ) : null}
      {map ? (
        <Button
          variant="outline"
          aria-label="Fit routes"
          onClick={() => fit(map, props)}
          className="fit"
        >
          <CornersOutIcon size={19} aria-hidden />
        </Button>
      ) : (
        <p className="map-status" role="status">
          Loading basemap…
        </p>
      )}
    </>
  );
}
