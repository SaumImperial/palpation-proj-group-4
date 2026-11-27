import { describe, expect, it } from "vitest";
import type { MetricInfo } from "./api";
import { clockText, formatValue, median } from "./format";

const pct: MetricInfo = { key: "coverage_total_pct", label: "Area", unit: "%", decimals: 0, group: "Coverage" };
const firstTouch: MetricInfo = { key: "lump1_first_s", label: "Lump 1", unit: "s", decimals: 1, group: "Lumps" };

describe("format", () => {
  it("writes times as minutes and seconds", () => {
    expect(clockText(0)).toBe("0:00");
    expect(clockText(65.9)).toBe("1:05");
  });

  it("formats measures with their unit, and missing values plainly", () => {
    expect(formatValue(86.4, pct)).toBe("86 %");
    expect(formatValue(-3, pct, true)).toBe("-3 %");
    expect(formatValue(3, pct, true)).toBe("+3 %");
    expect(formatValue(null, pct)).toBe("–");
    expect(formatValue(null, firstTouch)).toBe("never");   // a lump that was never touched
  });

  it("finds the median", () => {
    expect(median([])).toBeNull();
    expect(median([3, 1, 2])).toBe(2);
    expect(median([4, 1, 2, 3])).toBe(2.5);
  });
});
