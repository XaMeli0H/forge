import { describe, expect, it } from "vitest";
import type { CategoryT } from "../api/client";
import { categoryOptions } from "./txCategories";

const cat = (over: Partial<CategoryT> & { id: string }): CategoryT => ({
  name: "Категория", icon: "▫️", parent_id: null, kind: "expense", ...over,
});

const CATS = [
  cat({ id: "food", name: "Продукты" }),
  cat({ id: "smoke", name: "Гадость" }),
  cat({ id: "salary", name: "Зарплата", kind: "income" }),
  cat({ id: "gift", name: "Подарок", kind: "income" }),
  cat({ id: "move", name: "Переводы", kind: "transfer" }),
];

describe("categoryOptions", () => {
  it("для расхода — только расходные", () => {
    const ids = categoryOptions(CATS, { isExpense: true, selectedId: "" }).map(c => c.id);
    expect(ids).toEqual(["food", "smoke"]);
  });

  it("для дохода — только доходные", () => {
    const ids = categoryOptions(CATS, { isExpense: false, selectedId: "" }).map(c => c.id);
    expect(ids).toEqual(["salary", "gift"]);
  });

  it("служебные переводы руками не выбираются", () => {
    const all = [
      ...categoryOptions(CATS, { isExpense: true, selectedId: "" }),
      ...categoryOptions(CATS, { isExpense: false, selectedId: "" }),
    ];
    expect(all.map(c => c.id)).not.toContain("move");
  });

  it("у перевода и долговой операции выбор не сужаем — им нужна служебная категория", () => {
    const ids = categoryOptions(CATS, { isExpense: true, selectedId: "", restricted: true }).map(c => c.id);
    expect(ids).toEqual(CATS.map(c => c.id));
  });

  it("уже проставленная чужая категория остаётся видна, чтобы не подменить её молча", () => {
    // Доход, которому до появления kind проставили расходную категорию.
    const ids = categoryOptions(CATS, { isExpense: false, selectedId: "food" }).map(c => c.id);
    expect(ids).toContain("food");
    expect(ids).toContain("salary");
  });

  it("выбранная категория не задваивается в списке", () => {
    const ids = categoryOptions(CATS, { isExpense: false, selectedId: "salary" }).map(c => c.id);
    expect(ids.filter(id => id === "salary")).toHaveLength(1);
  });

  it("«Без категории» ничего не добавляет в список", () => {
    const ids = categoryOptions(CATS, { isExpense: false, selectedId: "" }).map(c => c.id);
    expect(ids).toEqual(["salary", "gift"]);
  });

  it("неизвестный kind считаем расходом — так вела себя база до миграции", () => {
    const legacy = [cat({ id: "old", kind: "" })];
    expect(categoryOptions(legacy, { isExpense: true, selectedId: "" }).map(c => c.id)).toEqual(["old"]);
    expect(categoryOptions(legacy, { isExpense: false, selectedId: "" })).toEqual([]);
  });
});
