import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import JourneyPreview from "../src/JourneyPreview";

test("shows the synthetic journey and the supplied recommendation and exclusion", () => {
  render(<JourneyPreview />);
  expect(
    screen.getByRole("heading", { name: /synthetic journey/i }),
  ).toBeDefined();
  expect(screen.getAllByRole("listitem")).toHaveLength(3);
  expect(screen.getByRole("heading", { name: "Route A" })).toBeDefined();
  expect(
    screen.getByRole("heading", { name: /Route B.*Recommended/ }),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { name: /Route C.*Excluded/ }),
  ).toBeDefined();
  expect(screen.getByText(/50 mi No Travel/)).toBeDefined();
});
