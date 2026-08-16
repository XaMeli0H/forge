import { describe, expect, it } from "vitest";
import { NO_CATEGORY, rankCategories, type CategoryStatItem } from "./categoryStats";

const item = (over: Partial<CategoryStatItem> = {}): CategoryStatItem => ({
  category_id: "c1", name: "Продукты", icon: "🛒",
  spent_base_minor: -2000, prev_spent_base_minor: -1000, ...over,
});

describe("rankCategories", () => {
  it("переворачивает знак: на экране траты положительные", () => {
    const { rows, total_minor } = rankCategories([item()]);
    expect(rows[0].spend_minor).toBe(2000);
    expect(rows[0].prev_spend_minor).toBe(1000);
    expect(total_minor).toBe(2000);
  });

  it("сортирует по убыванию траты", () => {
    const { rows } = rankCategories([
      item({ category_id: "a", name: "А", spent_base_minor: -1000 }),
      item({ category_id: "b", name: "Б", spent_base_minor: -5000 }),
      item({ category_id: "c", name: "В", spent_base_minor: -3000 }),
    ]);
    expect(rows.map(r => r.name)).toEqual(["Б", "В", "А"]);
  });

  it("доли считаются от итога месяца", () => {
    const { rows } = rankCategories([
      item({ category_id: "a", name: "А", spent_base_minor: -7500 }),
      item({ category_id: "b", name: "Б", spent_base_minor: -2500 }),
    ]);
    expect(rows.map(r => r.share_pct)).toEqual([75, 25]);
  });

  it("delta положительная, когда потратил больше прошлого месяца", () => {
    const { rows } = rankCategories([
      item({ spent_base_minor: -5000, prev_spent_base_minor: -2000 }),
    ]);
    expect(rows[0].delta_minor).toBe(3000);
  });

  it("delta отрицательная, когда потратил меньше", () => {
    const { rows } = rankCategories([
      item({ spent_base_minor: -2000, prev_spent_base_minor: -5000 }),
    ]);
    expect(rows[0].delta_minor).toBe(-3000);
  });

  it("категория, пропавшая в этом месяце, видна с нулём", () => {
    const { rows } = rankCategories([
      item({ spent_base_minor: -1000, prev_spent_base_minor: -1000 }),
      item({ category_id: "gone", name: "Клуб", spent_base_minor: 0, prev_spent_base_minor: -9000 }),
    ]);
    const gone = rows.find(r => r.name === "Клуб")!;
    expect(gone.spend_minor).toBe(0);
    expect(gone.delta_minor).toBe(-9000);
    expect(rows.at(-1)!.name).toBe("Клуб");   // нулевая трата уезжает вниз
  });

  it("операции без категории подписаны и получают иконку по умолчанию", () => {
    const { rows } = rankCategories([item({ category_id: null, name: null, icon: "" })]);
    expect(rows[0].name).toBe(NO_CATEGORY);
    expect(rows[0].icon).not.toBe("");
    expect(rows[0].key).toBe("none");
  });

  it("перекрытая компенсациями категория не даёт отрицательную долю", () => {
    const { rows } = rankCategories([
      item({ category_id: "a", name: "А", spent_base_minor: -10000 }),
      item({ category_id: "b", name: "Б", spent_base_minor: 2000 }),
    ]);
    const b = rows.find(r => r.name === "Б")!;
    expect(b.spend_minor).toBe(-2000);
    expect(b.share_pct).toBe(0);
  });

  it("пустой месяц не делит на ноль", () => {
    const { rows, total_minor } = rankCategories([]);
    expect(rows).toEqual([]);
    expect(total_minor).toBe(0);
  });
});
