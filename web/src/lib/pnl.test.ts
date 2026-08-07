import { describe, expect, it } from "vitest";
import { pnl } from "./pnl";

describe("pnl", () => {
  it("считает убыток: abs и pct с округлением", () => {
    const r = pnl(95300, 92729);
    expect(r.abs).toBe(-2571);
    expect(r.pct).toBeCloseTo(-2.7, 1);
  });

  it("не делит на ноль при cost=0", () => {
    expect(pnl(0, 500)).toEqual({ abs: 500, pct: 0 });
  });
});
