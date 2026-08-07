import { describe, expect, it } from "vitest";
import { kpiForEntity } from "./overviewKpi";
import { netTotal } from "./total";
import type { Investment, PocketT, Summary } from "../api/client";

const summary: Summary = {
  balance_base_minor: 500000,
  accounts: [],
  month: { spent_base_minor: 0, prev_spent_base_minor: 0 },
  pockets: { total_minor: 30000, items: [] },
  debts: { lent_open_minor: 10000, borrowed_open_minor: 5000, overdue_count: 0, next_due: null },
  investments: { cost_base_minor: 200000, value_base_minor: 235000, count: 2 },
};

const investments: Investment[] = [
  {
    id: "i1", kind: "stock", name: "Apple", currency: "USD", ticker: "AAPL",
    quantity: 10, cost_minor: 100000, unit_price_minor: 11000, value_minor: 115000,
    price_source: "auto", last_priced_at: null, alert_price_minor: null, is_active: true, note: "",
  },
];

const pockets: PocketT[] = [
  { id: "p1", name: "Отпуск", balance_minor: 30000, target_minor: 100000 },
];

describe("kpiForEntity", () => {
  it("capital: значение = последняя точка серии + аннотация долгов", () => {
    const series = [
      { at: "2026-01-01", value_base_minor: 400000 },
      { at: "2026-02-01", value_base_minor: 450000 },
    ];
    const r = kpiForEntity("capital", { summary, investments, pockets, series });
    expect(r.kind).toBe("capital");
    expect(r.tiles).toEqual([{ label: "Капитал сейчас", minor: 450000, currency: "EUR" }]);
    expect(r.debts).toEqual({ lentMinor: 10000, borrowedMinor: 5000 });
  });

  it("capital: без серии — фолбэк на netTotal(summary)", () => {
    const r = kpiForEntity("capital", { summary, investments, pockets, series: [] });
    expect(r.tiles[0].minor).toBe(netTotal(summary));
  });

  it("investments: вложено/сейчас/pnl из summary.investments (EUR)", () => {
    const r = kpiForEntity("investments", { summary, investments, pockets, series: [] });
    expect(r.kind).toBe("investments");
    expect(r.tiles).toHaveLength(3);
    expect(r.tiles[0]).toEqual({ label: "Вложено", minor: 200000, currency: "EUR" });
    expect(r.tiles[1]).toEqual({ label: "Сейчас", minor: 235000, currency: "EUR" });
    expect(r.tiles[2].label).toBe("P&L");
    expect(r.tiles[2].pnl?.abs).toBe(35000);
    expect(r.tiles[2].pnl?.pct).toBeCloseTo(17.5, 1);
  });

  it("investments: без summary — безопасный дефолт", () => {
    const r = kpiForEntity("investments", { investments, pockets, series: [] });
    expect(r.kind).toBe("investments");
    expect(r.tiles).toEqual([]);
  });

  it("investment:{id}: данные конкретной позиции в её валюте", () => {
    const r = kpiForEntity("investment:i1", { summary, investments, pockets, series: [] });
    expect(r.kind).toBe("investment");
    expect(r.investment?.id).toBe("i1");
    expect(r.tiles[0]).toEqual({ label: "Вложено", minor: 100000, currency: "USD" });
    expect(r.tiles[1]).toEqual({ label: "Сейчас", minor: 115000, currency: "USD" });
    expect(r.tiles[2].pnl?.abs).toBe(15000);
    expect(r.tiles[2].pnl?.pct).toBeCloseTo(15, 1);
  });

  it("investment:{id} без совпадения → пустые тайлы", () => {
    const r = kpiForEntity("investment:missing", { summary, investments, pockets, series: [] });
    expect(r.kind).toBe("investment");
    expect(r.tiles).toEqual([]);
    expect(r.investment).toBeUndefined();
  });

  it("pocket:{id}: текущая стоимость копилки в EUR", () => {
    const r = kpiForEntity("pocket:p1", { summary, investments, pockets, series: [] });
    expect(r.kind).toBe("pocket");
    expect(r.pocket?.id).toBe("p1");
    expect(r.tiles).toEqual([{ label: "Отпуск", minor: 30000, currency: "EUR" }]);
  });

  it("pocket:{id} без совпадения → пустые тайлы", () => {
    const r = kpiForEntity("pocket:missing", { summary, investments, pockets, series: [] });
    expect(r.tiles).toEqual([]);
    expect(r.pocket).toBeUndefined();
  });

  it("неизвестная сущность → безопасный дефолт", () => {
    const r = kpiForEntity("unknown-entity", { summary, investments, pockets, series: [] });
    expect(r.kind).toBe("unknown");
    expect(r.tiles).toEqual([]);
  });

  it("отсутствующие данные (undefined) не падают", () => {
    const r = kpiForEntity("capital", {});
    expect(r.kind).toBe("capital");
    expect(r.tiles[0].minor).toBe(0);
    expect(r.debts).toBeUndefined();
  });
});
