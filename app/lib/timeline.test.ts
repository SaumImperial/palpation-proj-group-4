import { describe, expect, it } from "vitest";
import type { Exam, GridInfo, Settings } from "./api";
import { countUpTo, coverageSoFar, firstPress, forceLevel, valueAt } from "./timeline";

const settings = { contactForce: 0.25, lightMax: 0.7, mediumMax: 1.5 } as Settings;

describe("timeline", () => {
  it("finds the first press, ignoring a single noisy reading", () => {
    const samples = { t: [0, 1, 2, 3, 4, 5, 6], f1: [0, 0.9, 0, 0, 0, 0, 0], f2: [0, 0, 0, 0.5, 0.6, 0.7, 0] } as unknown as Exam["samples"];
    expect(firstPress(samples, 0.25)).toBe(3);
    expect(firstPress({ ...samples, f2: [0, 0, 0, 0, 0, 0, 0] }, 0.25)).toBeNull();
  });

  it("counts the samples up to a time", () => {
    const t = [0, 1, 2, 3];
    expect(countUpTo(t, -1)).toBe(0);
    expect(countUpTo(t, 1.5)).toBe(2);
    expect(countUpTo(t, 3)).toBe(4);
  });

  it("interpolates between samples and holds the ends", () => {
    const t = [0, 1, 2], v = [0, 10, 30];
    expect(valueAt(t, v, 0.5)).toBeCloseTo(5);
    expect(valueAt(t, v, 1.5)).toBeCloseTo(20);
    expect(valueAt(t, v, -2)).toBe(0);
    expect(valueAt(t, v, 9)).toBe(30);
  });

  it("puts a force in the right pressure band", () => {
    expect(forceLevel(0.1, settings)).toBe("none");
    expect(forceLevel(0.5, settings)).toBe("light");
    expect(forceLevel(1.0, settings)).toBe("medium");
    expect(forceLevel(2.0, settings)).toBe("deep");
  });

  it("counts coverage only over breast cells touched so far", () => {
    const grid = { anyBreast: [1, 1, 1, 1, 0] } as GridInfo;
    const exam = { firstTouch: [5, 20, -1, 1, 0] } as unknown as Exam;   // -1 = never; the last cell is off the breast
    expect(coverageSoFar(exam, grid, 0)).toBe(0);
    expect(coverageSoFar(exam, grid, 10)).toBe(50);
    expect(coverageSoFar(exam, grid, 100)).toBe(75);
  });
});
