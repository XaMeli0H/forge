import { describe, expect, it } from "vitest";
import type { Investment } from "../api/client";
import { needsRefresh } from "./staleness";

const base: Investment = {
  id: "1", kind: "stock", name: "Apple", currency: "USD", ticker: "AAPL",
  quantity: 1, cost_minor: 10000, unit_price_minor: 10000, value_minor: 10000,
  price_source: "auto", last_priced_at: null, alert_price_minor: null, is_active: true, note: "",
};

describe("needsRefresh", () => {
  it("true когда авто-позиция без даты цены", () => {
    expect(needsRefresh([base], 3600_000, Date.now())).toBe(true);
  });

  it("false когда авто-позиция свежая", () => {
    const now = Date.now();
    const fresh: Investment = { ...base, last_priced_at: new Date(now - 1000).toISOString() };
    expect(needsRefresh([fresh], 3600_000, now)).toBe(false);
  });

  it("игнорирует manual-позиции даже без даты", () => {
    const manual: Investment = { ...base, price_source: "manual", last_priced_at: null };
    expect(needsRefresh([manual], 3600_000, Date.now())).toBe(false);
  });

  it("true когда авто-позиция старше ttl", () => {
    const now = Date.now();
    const stale: Investment = { ...base, last_priced_at: new Date(now - 7_200_000).toISOString() };
    expect(needsRefresh([stale], 3_600_000, now)).toBe(true);
  });

  it("false для пустого списка", () => {
    expect(needsRefresh([], 3600_000, Date.now())).toBe(false);
  });
});
