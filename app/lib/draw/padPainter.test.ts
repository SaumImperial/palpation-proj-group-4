import { describe, expect, it } from "vitest";
import { fitPad, frameIndexAt } from "./padPainter";

describe("pad picture", () => {
  const pad = { rows: 44, cols: 52, pitch: 10 };     // 440 mm tall, 520 mm wide

  it("keeps the pad's shape and centres it in a wide canvas", () => {
    const f = fitPad(pad, 400, 300, 0);
    expect(f.height).toBeCloseTo(300);
    expect(f.width).toBeCloseTo(300 * 520 / 440);
    expect(f.oy).toBeCloseTo(0);
    expect(f.ox).toBeCloseTo((400 - f.width) / 2);
  });

  it("keeps the pad's shape and centres it in a tall canvas, inside the margin", () => {
    const f = fitPad(pad, 260, 400, 6);
    expect(f.width).toBeCloseTo(248);
    expect(f.height).toBeCloseTo(248 * 440 / 520);
    expect(f.ox).toBeCloseTo(6);
    expect(f.oy).toBeCloseTo((400 - f.height) / 2);
  });

  it("shows the last frame at or before the playback time", () => {
    const t = [0, 0.1, 0.2, 0.3];
    expect(frameIndexAt(t, -1)).toBe(0);
    expect(frameIndexAt(t, 0)).toBe(0);
    expect(frameIndexAt(t, 0.15)).toBe(1);
    expect(frameIndexAt(t, 0.3)).toBe(3);
    expect(frameIndexAt(t, 9)).toBe(3);
    expect(frameIndexAt([], 1)).toBe(0);
  });
});
