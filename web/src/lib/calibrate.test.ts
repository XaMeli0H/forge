import { describe, expect, it } from "vitest";
import type { AccountT, Summary } from "../api/client";
import { buildGroups, diffOf, isInvalid, parseActual, pendingItems } from "./calibrate";

const acc = (id: string, name: string, extra: Partial<AccountT> = {}): AccountT => ({
  id, name, currency: "EUR", kind: "bank", is_active: true,
  parent_account_id: null, target_minor: null, ...extra,
});

const bal = (id: string, name: string, balance_minor: number): Summary["accounts"][number] =>
  ({ id, name, currency: "EUR", balance_minor, balance_base_minor: balance_minor });

describe("buildGroups", () => {
  const accounts = [
    acc("bank", "C24"),
    acc("apple", "Apple", { kind: "pocket", parent_account_id: "bank" }),
    acc("sparen", "Sparen", { kind: "pocket", parent_account_id: "bank" }),
    acc("cash", "Наличные", { kind: "cash" }),
  ];
  const balances = [
    bal("bank", "C24", 143300), bal("apple", "Apple", 158300),
    bal("sparen", "Sparen", 20000), bal("cash", "Наличные", 55000),
  ];

  it("вкладывает копилки в свой банк и не показывает их верхним уровнем", () => {
    const groups = buildGroups(accounts, balances);
    expect(groups.map(g => g.head.name)).toEqual(["C24", "Наличные"]);
    expect(groups[0].pockets.map(p => p.name)).toEqual(["Apple", "Sparen"]);
  });

  it("итог группы — то, что показывает банк: счёт плюс его копилки", () => {
    expect(buildGroups(accounts, balances)[0].total_minor).toBe(143300 + 158300 + 20000);
  });

  it("счёт без движений получает нулевой баланс, а не падает", () => {
    const groups = buildGroups([acc("new", "Монобанк")], []);
    expect(groups[0].head.balance_minor).toBe(0);
  });

  it("пустую служебную копилку прячет, непустую показывает под понятным именем", () => {
    const withQueue = [...accounts, acc("q", "__unattributed__", { kind: "pocket", parent_account_id: "bank" })];
    expect(buildGroups(withQueue, balances)[0].pockets.map(p => p.name)).toEqual(["Apple", "Sparen"]);

    const nonEmpty = buildGroups(withQueue, [...balances, bal("q", "__unattributed__", 500)]);
    expect(nonEmpty[0].pockets.map(p => p.name)).toContain("Не распределено");
  });
});

describe("parseActual", () => {
  it("читает запятую и пробелы", () => {
    expect(parseActual("1 433,00")).toBe(143300);
    expect(parseActual("38")).toBe(3800);
  });

  it("принимает минус — счёт может уйти в минус", () => {
    expect(parseActual("-12,50")).toBe(-1250);
    expect(parseActual("−12,50")).toBe(-1250);   // типографский минус
  });

  it("пустое и мусор дают null", () => {
    expect(parseActual("")).toBeNull();
    expect(parseActual("   ")).toBeNull();
    expect(parseActual("abc")).toBeNull();
    expect(parseActual("1,")).toBeNull();
  });

  it("isInvalid отличает мусор от нетронутого поля", () => {
    expect(isInvalid("")).toBe(false);
    expect(isInvalid("abc")).toBe(true);
    expect(isInvalid("38")).toBe(false);
  });
});

describe("diffOf и pendingItems", () => {
  const groups = buildGroups(
    [acc("bank", "C24"), acc("apple", "Apple", { kind: "pocket", parent_account_id: "bank" }),
     acc("cash", "Наличные", { kind: "cash" })],
    [bal("bank", "C24", 143300), bal("apple", "Apple", 158300), bal("cash", "Наличные", 55000)],
  );

  it("разница считается от остатка в приложении", () => {
    expect(diffOf(groups[0].head, { bank: "1 400,00" })).toBe(-3300);
    expect(diffOf(groups[0].head, {})).toBeNull();
  });

  it("отправляет только заполненные строки с ненулевой разницей", () => {
    const items = pendingItems(groups, { bank: "1 433,00", apple: "1 600,00", cash: "380" });
    expect(items).toEqual([
      { account_id: "apple", actual_balance_minor: 160000 },
      { account_id: "cash", actual_balance_minor: 38000 },
    ]);
  });

  it("мусор в поле не уезжает на сервер", () => {
    expect(pendingItems(groups, { cash: "триста" })).toEqual([]);
  });

  it("копилки попадают в отправку наравне со счетами", () => {
    expect(pendingItems(groups, { apple: "0" })).toEqual([
      { account_id: "apple", actual_balance_minor: 0 },
    ]);
  });
});
