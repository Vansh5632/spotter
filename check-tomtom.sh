#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

key=$(sed -n 's/^TOMTOM_API_KEY=//p' .env)
if [[ ! $key =~ ^[[:alnum:]_-]+$ ]]; then
  echo 'Set TOMTOM_API_KEY in .env before running the checks.' >&2
  exit 1
fi

request() {
  local path=$1
  shift
  printf '\nGET %s\n' "$path" >&2
  # Keep the key out of process arguments, terminal output and shell history.
  printf 'data-urlencode = "key=%s"\n' "$key" |
    curl -q --config - --get --silent --show-error --max-time 25 \
      --write-out '%{stderr}HTTP %{http_code} in %{time_total}s\n' \
      "https://api.tomtom.com/$path" "$@" |
    sed "s/$key/[redacted]/g"
}

for place in Chicago '233%20S%20Wacker%20Dr%20Chicago' 'Willis%20Tower%20Chicago'; do
  request "search/2/search/$place.json" -d countrySet=US -d limit=1 -d timeZone=iana |
    jq 'if .results then {summary, results: [.results[] | {type, address: .address.freeformAddress, position, zone: .poi.timeZone.ianaId}]} else . end'
done

departure=$(date -u -d '+1 hour' +%Y-%m-%dT%H:%M:%SZ)
echo "Departure $departure"
for trip in '41.8781,-87.6298:42.3314,-83.0458' \
            '41.8781,-87.6298:41.8818,-87.6298' \
            '37.8159,-122.4775:37.8271,-122.4797'; do
  request "routing/1/calculateRoute/$trip/json" \
    -d travelMode=truck -d routeType=fastest -d traffic=true --data-urlencode "departAt=$departure" \
    -d maxAlternatives=2 -d alternativeType=anyRoute -d routeRepresentation=polyline \
    -d extendedRouteRepresentation=distance -d extendedRouteRepresentation=travelTime \
    -d sectionType=travelMode -d sectionType=traffic -d sectionType=ferry -d sectionType=carTrain |
    jq 'if .routes then {
      count: (.routes | length),
      distinct_geometries: ([.routes[] | [.legs[].points[]]] | unique | length),
      routes: [.routes[] | {
        summary, vertices: ([.legs[].points[]] | length), anchors: (.progress | length),
        geometry_valid: ([.legs[].points[]] | length >= 2 and all(.[];
          (.latitude | type == "number" and . >= -90 and . <= 90) and
          (.longitude | type == "number" and . >= -180 and . <= 180))),
        timing_valid: (. as $route | ([.legs[].points[]] | length) as $n |
          .progress | length >= 2 and
          .[0].pointIndex == 0 and .[0].distanceInMeters == 0 and .[0].travelTimeInSeconds == 0 and
          .[-1].pointIndex == ($n - 1) and .[-1].distanceInMeters == $route.summary.lengthInMeters and
          .[-1].travelTimeInSeconds == $route.summary.travelTimeInSeconds and
          all(range(1; length); . as $i | $route.progress[$i] as $p | $route.progress[$i-1] as $prev |
            ($p.pointIndex | type == "number" and floor == . and . < $n and . > $prev.pointIndex) and
            ($p.distanceInMeters | type == "number" and . >= $prev.distanceInMeters) and
            ($p.travelTimeInSeconds | type == "number" and . >= $prev.travelTimeInSeconds))),
        first: .progress[0], middle: .progress[(.progress | length / 2 | floor)], last: .progress[-1],
        sections: [.sections[]? | select(.sectionType != "TRAFFIC" or .simpleCategory == "ROAD_CLOSURE")]
      }]
    } else . end'
done
