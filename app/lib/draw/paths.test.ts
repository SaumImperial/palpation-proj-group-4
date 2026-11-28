import { describe, expect, it } from "vitest";
import type { Breast } from "../api";
import { GROUP_COLOURS } from "./charts";
import { regionColour, regionKind, regionName, REGION_COLOURS, UNDER_COLOUR } from "./paths";

const breasts: Breast[] = [{ key: "negZ", label: "Right breast", cx: 16, cz: -112, radius: 68 }];

describe("region names", () => {
  it("reads the breast and the quadrant", () => {
    expect(regionName("negZ:upper_outer", breasts)).toBe("Right breast, upper outer");
    expect(regionName("periphery", breasts)).toMatch(/Periphery/);
  });
  it("colours by kind of region", () => {
    expect(regionKind("posZ:centre")).toBe("centre");
    expect(regionColour("negZ:lower_inner")).toBe(REGION_COLOURS.lower_inner);
  });
  it("gives 'under the breast' a colour no other region, group or motif uses", () => {
    const others = Object.entries(REGION_COLOURS).filter(([k]) => k !== "under").map(([, c]) => c.toLowerCase());
    expect([...others, ...GROUP_COLOURS.map((c) => c.toLowerCase())]).not.toContain(UNDER_COLOUR.toLowerCase());
    expect(regionColour("posZ:under")).toBe(UNDER_COLOUR);
  });
});
