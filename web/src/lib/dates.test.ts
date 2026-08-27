import { describe, expect, it, vi } from "vitest";
import { dayLabel, groupByDay } from "./dates";

describe("groupByDay", () => {
  it("группирует и подписывает Сегодня/Вчера", () => {
    vi.setSystemTime(new Date("2026-07-29T15:00:00Z"));
    const g = groupByDay([
      { occurred_at: "2026-07-29T10:00:00Z" },
      { occurred_at: "2026-07-29T08:00:00Z" },
      { occurred_at: "2026-07-28T10:00:00Z" },
      { occurred_at: "2026-07-20T10:00:00Z" },
    ]);
    expect(g.map(x => x.label)).toEqual(["Сегодня", "Вчера", "20 июля"]);
    expect(g[0].items).toHaveLength(2);
  });
});

describe("dayLabel", () => {
  it("даёт день и месяц по-русски", () => {
    expect(dayLabel("2026-08-14T12:00:00Z")).toBe("14 августа");
  });

  it("сегодняшний день называет словом", () => {
    expect(dayLabel(new Date().toISOString())).toBe("Сегодня");
  });
});
