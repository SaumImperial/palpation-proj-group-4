import { describe, expect, it } from "vitest";
import type { Breast } from "../api";
import { regionColour, regionKind, regionName, REGION_COLOURS } from "./paths";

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
});
