import { describe, expect, it } from "vitest";
import type { Tx } from "../api/client";
import { NO_CATEGORY, rankCategories, txsForCategory, type CategoryStatItem } from "./categoryStats";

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

const tx = (over: Partial<Tx> = {}): Tx => ({
  id: "t1", account_id: "a1", amount_minor: -2000, currency: "EUR",
  amount_base_minor: -2000, occurred_at: "2026-08-10T12:00:00Z", merchant: "Rewe", note: "",
  category_id: "c1", source: "manual", status: "posted", kind: "regular", debt_id: null,
  offsets_transaction_id: null, role: null, ...over,
});

describe("txsForCategory", () => {
  it("оставляет только операции своей категории", () => {
    const mine = tx({ id: "mine" });
    const other = tx({ id: "other", category_id: "c2" });
    expect(txsForCategory([mine, other], "c1").map(t => t.id)).toEqual(["mine"]);
  });

  it("ключ «none» собирает операции без категории", () => {
    const none = tx({ id: "none", category_id: null });
    expect(txsForCategory([none, tx()], "none").map(t => t.id)).toEqual(["none"]);
  });

  it("переводы и долговые проводки тратами не считаются", () => {
    const rows = txsForCategory([
      tx({ id: "transfer", kind: "transfer" }),
      tx({ id: "debt", kind: "debt" }),
      tx({ id: "spend" }),
    ], "c1");
    expect(rows.map(t => t.id)).toEqual(["spend"]);
  });

  it("доход в расходной категории в разрез не попадает", () => {
    // spent_expr берёт regular только с минусом — иначе строки не сойдутся с шапкой.
    const rows = txsForCategory([tx({ id: "income", amount_base_minor: 5000 }), tx({ id: "spend" })], "c1");
    expect(rows.map(t => t.id)).toEqual(["spend"]);
  });

  it("компенсация попадает, даже будучи положительной", () => {
    const rows = txsForCategory([tx({ id: "comp", kind: "compensation", amount_base_minor: 1500 })], "c1");
    expect(rows.map(t => t.id)).toEqual(["comp"]);
  });

  it("крупные траты сверху, компенсации в самом низу", () => {
    const rows = txsForCategory([
      tx({ id: "small", amount_base_minor: -1000 }),
      tx({ id: "comp", kind: "compensation", amount_base_minor: 500 }),
      tx({ id: "big", amount_base_minor: -9000 }),
    ], "c1");
    expect(rows.map(t => t.id)).toEqual(["big", "small", "comp"]);
  });

  it("сумма строк сходится с числом в шапке карточки", () => {
    const txs = [
      tx({ id: "a", amount_base_minor: -7000 }),
      tx({ id: "b", amount_base_minor: -3000 }),
      tx({ id: "comp", kind: "compensation", amount_base_minor: 2000 }),
      tx({ id: "transfer", kind: "transfer", amount_base_minor: -50000 }),
    ];
    const { rows } = rankCategories([item({ spent_base_minor: -8000 })]);
    const sum = txsForCategory(txs, "c1").reduce((s, t) => s + (0 - t.amount_base_minor), 0);
    expect(sum).toBe(rows[0].spend_minor);
  });
});
