import { describe, expect, it } from "vitest";
import { buildEntityOptions } from "./overviewOptions";

describe("buildEntityOptions", () => {
  it("пустые данные → только Капитал и Инвестиции", () => {
    expect(buildEntityOptions([], [])).toEqual([
      { value: "capital", label: "Капитал", group: "Капитал" },
      { value: "investments", label: "Инвестиции", group: "Инвестиции" },
    ]);
  });

  it("undefined данные не падают, только базовые опции", () => {
    expect(buildEntityOptions(undefined, undefined)).toHaveLength(2);
  });

  it("добавляет позиции инвестиций с префиксом ↳ в группу Инвестиции", () => {
    const opts = buildEntityOptions([{ id: "i1", name: "Apple" }], []);
    expect(opts).toContainEqual({ value: "investment:i1", label: "↳ Apple", group: "Инвестиции" });
  });

  it("добавляет копилки отдельной группой Копилки", () => {
    const opts = buildEntityOptions([], [{ id: "p1", name: "Отпуск" }]);
    expect(opts).toContainEqual({ value: "pocket:p1", label: "↳ Отпуск", group: "Копилки" });
  });

  it("порядок: Капитал, Инвестиции, позиции, копилки", () => {
    const opts = buildEntityOptions([{ id: "i1", name: "Apple" }], [{ id: "p1", name: "Отпуск" }]);
    expect(opts.map(o => o.value)).toEqual(["capital", "investments", "investment:i1", "pocket:p1"]);
  });

  it("несколько позиций и копилок добавляются в исходном порядке", () => {
    const opts = buildEntityOptions(
      [{ id: "i1", name: "Apple" }, { id: "i2", name: "CS:GO кейсы" }],
      [{ id: "p1", name: "Отпуск" }, { id: "p2", name: "Подушка" }],
    );
    expect(opts.map(o => o.value)).toEqual([
      "capital", "investments", "investment:i1", "investment:i2", "pocket:p1", "pocket:p2",
    ]);
  });
});
