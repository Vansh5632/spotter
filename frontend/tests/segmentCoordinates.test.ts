import { expect, test } from "vitest";
import example from "../../contracts/three-route.json";
import { segmentCoordinates, type Route } from "../src/types";

test("rebuilds a risk segment from route vertices and checkpoint endpoints", () => {
  const route = example.routes[0] as Route;
  const segment = route.segments[0]!;
  expect(segmentCoordinates(route, segment)).toEqual([
    [route.checkpoints[0]!.longitude, route.checkpoints[0]!.latitude],
    [route.checkpoints[1]!.longitude, route.checkpoints[1]!.latitude],
  ]);
});
