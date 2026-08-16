import { describe, it, expect } from "vitest";
import { PRIMARY_TABS, MORE_ITEMS, isMoreActive, isTabActive } from "./nav";

describe("nav model", () => {
  it("4 основных таба ведут на корневые маршруты", () => {
    expect(PRIMARY_TABS.map((t) => t.to)).toEqual([
      "/",
      "/transactions",
      "/accounts",
      "/overview",
    ]);
  });

  it("остальное уходит в «Ещё»", () => {
    expect(MORE_ITEMS.map((t) => t.to)).toEqual([
      "/categories",
      "/goals",
      "/tasks",
      "/notes",
      "/investments",
      "/debts",
      "/import",
      "/settings",
    ]);
  });

  it("isMoreActive=true на overflow-маршрутах", () => {
    for (const p of ["/categories", "/goals", "/tasks", "/notes", "/investments", "/debts", "/import", "/settings"]) {
      expect(isMoreActive(p)).toBe(true);
    }
  });

  it("isMoreActive=false на основных маршрутах", () => {
    for (const p of ["/", "/transactions", "/accounts", "/overview"]) {
      expect(isMoreActive(p)).toBe(false);
    }
  });

  it("isTabActive: «/» активен только при точном совпадении", () => {
    expect(isTabActive("/", "/")).toBe(true);
    expect(isTabActive("/", "/transactions")).toBe(false);
  });

  it("isTabActive: вложенные пути активируют родителя", () => {
    expect(isTabActive("/accounts", "/accounts/123")).toBe(true);
    expect(isTabActive("/accounts", "/accounts")).toBe(true);
  });
});
