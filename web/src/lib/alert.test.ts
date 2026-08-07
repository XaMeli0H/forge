import { describe, expect, it } from "vitest";
import type { Investment } from "../api/client";
import { alertTriggered } from "./alert";

const base: Investment = {
  id: "1", kind: "stock", name: "Apple", currency: "USD", ticker: "AAPL",
  quantity: 1, cost_minor: 10000, unit_price_minor: 10000, value_minor: 10000,
  price_source: "auto", last_priced_at: null, alert_price_minor: null, is_active: true, note: "",
};

describe("alertTriggered", () => {
  it("false когда порог не задан", () => {
    expect(alertTriggered(base)).toBe(false);
  });

  it("false когда нет текущей цены", () => {
    const inv: Investment = { ...base, unit_price_minor: null, alert_price_minor: 10000 };
    expect(alertTriggered(inv)).toBe(false);
  });

  it("true когда цена равна порогу", () => {
    const inv: Investment = { ...base, unit_price_minor: 20000, alert_price_minor: 20000 };
    expect(alertTriggered(inv)).toBe(true);
  });

  it("true когда цена выше порога", () => {
    const inv: Investment = { ...base, unit_price_minor: 20001, alert_price_minor: 20000 };
    expect(alertTriggered(inv)).toBe(true);
  });

  it("false когда цена ниже порога", () => {
    const inv: Investment = { ...base, unit_price_minor: 19999, alert_price_minor: 20000 };
    expect(alertTriggered(inv)).toBe(false);
  });
});
