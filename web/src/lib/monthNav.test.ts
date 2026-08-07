import { describe, expect, it } from "vitest";
import { currentMonth, shiftMonth } from "./monthNav";

describe("shiftMonth", () => {
  it("переносит год вперёд при переходе через декабрь", () => {
    expect(shiftMonth("2026-12", 1)).toBe("2027-01");
  });

  it("переносит год назад при переходе через январь", () => {
    expect(shiftMonth("2026-01", -1)).toBe("2025-12");
  });

  it("двигает месяц внутри года без смены года", () => {
    expect(shiftMonth("2026-07", 1)).toBe("2026-08");
  });
});

describe("currentMonth", () => {
  it("форматирует переданную дату как YYYY-MM", () => {
    expect(currentMonth(new Date("2026-03-15"))).toBe("2026-03");
  });
});
