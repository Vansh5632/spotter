import example from "../../contracts/three-route-input.json";
import Planner from "./Planner";
import type { Trip } from "./types";

export default function JourneyPreview() {
  return <Planner preview={example.request as Trip} />;
}
