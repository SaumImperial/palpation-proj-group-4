import { describe, expect, it } from "vitest";
import { markAt, Mark } from "./charts";

describe("chart hit testing", () => {
  const bar: Mark = { id: "ID002", x: 50, y: 20, r: 0, tip: "", box: { x0: 40, y0: 10, x1: 60, y1: 200 } };
  const dots: Mark[] = [
    { id: "a", x: 100, y: 100, r: 8, tip: "" },
    { id: "b", x: 110, y: 100, r: 8, tip: "" },
  ];

  it("hits a bar anywhere in its column, not just at the top", () => {
    expect(markAt([bar], 50, 15)?.id).toBe("ID002");
    expect(markAt([bar], 45, 190)?.id).toBe("ID002");
    expect(markAt([bar], 70, 100)).toBeNull();
  });

  it("picks the nearest dot within reach", () => {
    expect(markAt(dots, 103, 100)?.id).toBe("a");
    expect(markAt(dots, 108, 101)?.id).toBe("b");
    expect(markAt(dots, 100, 130)).toBeNull();
  });
});
