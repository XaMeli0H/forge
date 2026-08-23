import { describe, it, expect } from "vitest";
import {
  PRIMARY_TABS, MORE_ITEMS, FINANCE_TABS, LEGACY_REDIRECTS, BOARD_VIEWS,
  boardPath, cardPath, isMoreActive, isTabActive,
} from "./nav";

describe("nav model", () => {
  it("главная навигация — 4 пункта, финансы одним разделом", () => {
    expect(PRIMARY_TABS.map(t => t.to)).toEqual(["/", "/finance", "/goals", "/settings"]);
  });

  it("критерий §4.7: пунктов навигации не больше восьми", () => {
    expect(PRIMARY_TABS.length + MORE_ITEMS.length).toBeLessThanOrEqual(8);
  });

  it("финансовое подменю накрывает все прежние финансовые экраны", () => {
    expect(FINANCE_TABS.map(t => t.to)).toEqual([
      "/finance/overview", "/finance/transactions", "/finance/accounts",
      "/finance/categories", "/finance/investments", "/finance/debts", "/finance/import", "/finance/calibrate",
    ]);
  });

  it("старые адреса ведут на новые — закладки и PWA не ломаются", () => {
    expect(LEGACY_REDIRECTS).toEqual({
      "/transactions": "/finance/transactions",
      "/accounts": "/finance/accounts",
      "/overview": "/finance/overview",
      "/investments": "/finance/investments",
      "/debts": "/finance/debts",
      "/import": "/finance/import",
      "/categories": "/finance/categories",
      "/calibrate": "/finance/calibrate",
      "/tasks": "/goals",
      "/goals/goals": "/goals",
    });
  });

  it("виды доски: канбан, список, календарь", () => {
    expect(BOARD_VIEWS.map(v => v.label)).toEqual(["Доска", "Список", "Календарь"]);
  });

  it("boardPath собирает адрес вида", () => {
    expect(boardPath("abc", "")).toBe("/goals/b/abc");
    expect(boardPath("abc", "/list")).toBe("/goals/b/abc/list");
  });

  it("вкладка «Цели» остаётся активной на доске и её видах", () => {
    for (const p of ["/goals", "/goals/all", "/goals/b/abc",
                     "/goals/b/abc/list", "/goals/card/abc"]) {
      expect(isTabActive("/goals", p)).toBe(true);
    }
  });

  it("cardPath собирает ссылку на карточку", () => {
    expect(cardPath("abc")).toBe("/goals/card/abc");
  });

  it("isTabActive держит вкладку «Финансы» активной на вложенных экранах", () => {
    expect(isTabActive("/finance", "/finance/transactions")).toBe(true);
  });

  it("isMoreActive=false везде, пока MORE_ITEMS пуст", () => {
    for (const p of ["/", "/finance", "/goals", "/settings"]) {
      expect(isMoreActive(p)).toBe(false);
    }
  });

  it("isTabActive: «/» активен только при точном совпадении", () => {
    expect(isTabActive("/", "/")).toBe(true);
    expect(isTabActive("/", "/finance")).toBe(false);
  });

  it("isTabActive: вложенные пути активируют родителя", () => {
    expect(isTabActive("/finance", "/finance/accounts")).toBe(true);
    expect(isTabActive("/finance", "/finance")).toBe(true);
  });
});
