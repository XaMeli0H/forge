import { describe, expect, it } from "vitest";
import { netTotal } from "./total";
import type { Summary } from "../api/client";

function summary(overrides: Partial<Summary>): Summary {
  return {
    balance_base_minor: 0,
    accounts: [],
    month: { spent_base_minor: 0, prev_spent_base_minor: 0 },
    pockets: { total_minor: 0, items: [] },
    debts: { lent_open_minor: 0, borrowed_open_minor: 0, overdue_count: 0, next_due: null },
    investments: { cost_base_minor: 0, value_base_minor: 0, count: 0 },
    ...overrides,
  };
}

describe("netTotal", () => {
  it("складывает счета и стоимость инвестиций", () => {
    const s = summary({
      balance_base_minor: 123561,
      investments: { cost_base_minor: 95300, value_base_minor: 92729, count: 2 },
    });
    expect(netTotal(s)).toBe(216290);
  });

  it("без инвестиций — просто balance", () => {
    const s = summary({ balance_base_minor: 45000 });
    // @ts-expect-error намеренно проверяем отсутствие поля в рантайме
    delete s.investments;
    expect(netTotal(s)).toBe(45000);
  });
});
