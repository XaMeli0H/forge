import { describe, expect, it } from "vitest";
import { monthGrid, shiftMonth } from "./calendarGrid";

describe("monthGrid", () => {
  it("недели начинаются с понедельника", () => {
    // 1 августа 2026 — суббота, значит первая неделя стартует 27 июля.
    expect(monthGrid(2026, 8)[0][0].date).toBe("2026-07-27");
  });

  it("каждая неделя — ровно семь дней", () => {
    for (const week of monthGrid(2026, 8)) expect(week).toHaveLength(7);
  });

  it("дни соседних месяцев помечены как чужие", () => {
    const first = monthGrid(2026, 8)[0];
    expect(first[0].inMonth).toBe(false);
    expect(first[5].date).toBe("2026-08-01");
    expect(first[5].inMonth).toBe(true);
  });

  it("февраль високосного года содержит 29-е", () => {
    const days = monthGrid(2028, 2).flat().filter((d) => d.inMonth).map((d) => d.date);
    expect(days).toContain("2028-02-29");
    expect(days).toHaveLength(29);
  });

  it("февраль невисокосного года заканчивается 28-м", () => {
    const days = monthGrid(2026, 2).flat().filter((d) => d.inMonth);
    expect(days).toHaveLength(28);
  });

  it("месяц целиком помещается в сетку", () => {
    for (const [y, m, len] of [[2026, 1, 31], [2026, 4, 30], [2026, 12, 31]] as const) {
      expect(monthGrid(y, m).flat().filter((d) => d.inMonth)).toHaveLength(len);
    }
  });

  it("декабрь дотягивает до января следующего года", () => {
    const last = monthGrid(2026, 12).at(-1)!;
    expect(last[6].date.startsWith("2027-01")).toBe(true);
  });
});

describe("shiftMonth", () => {
  it("вперёд через год", () => expect(shiftMonth(2026, 12, 1)).toEqual([2027, 1]));
  it("назад через год", () => expect(shiftMonth(2026, 1, -1)).toEqual([2025, 12]));
  it("внутри года", () => expect(shiftMonth(2026, 5, 2)).toEqual([2026, 7]));
});
