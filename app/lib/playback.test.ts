import { describe, expect, it } from "vitest";
import { Clock } from "./playback";

describe("playback clock", () => {
  it("keeps the position inside the examination", () => {
    const clock = new Clock();
    clock.setSpan(120);
    clock.seek(50);
    expect(clock.position).toBe(50);
    clock.seek(500);
    expect(clock.position).toBe(120);
    clock.seek(-3);
    expect(clock.position).toBe(0);
  });

  it("tells listeners about every change, and starts again from 0 on a new examination", () => {
    const clock = new Clock();
    const seen: number[] = [];
    clock.subscribe(() => seen.push(clock.state.position));
    clock.setSpan(60);
    clock.seek(30);
    clock.setSpan(90);
    expect(seen.at(-1)).toBe(0);
    expect(seen).toContain(30);
    expect(clock.state.span).toBe(90);
  });
});
