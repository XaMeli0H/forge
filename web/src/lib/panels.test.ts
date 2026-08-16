// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from "vitest";
import { loadPanel, savePanel } from "./panels";

beforeEach(() => localStorage.clear());

describe("panels", () => {
  it("без записи отдаёт значение по умолчанию", () => {
    expect(loadPanel("debtSuggestions", true)).toBe(true);
    expect(loadPanel("debtSuggestions", false)).toBe(false);
  });

  it("помнит выбор между заходами", () => {
    savePanel("debtSuggestions", false);
    expect(loadPanel("debtSuggestions", true)).toBe(false);
  });

  it("не затирает соседние блоки", () => {
    savePanel("a", false);
    savePanel("b", true);
    expect(loadPanel("a", true)).toBe(false);
    expect(loadPanel("b", false)).toBe(true);
  });

  it("мусор в хранилище не роняет страницу", () => {
    localStorage.setItem("forge.panels", "не json");
    expect(loadPanel("a", true)).toBe(true);
    savePanel("a", false);
    expect(loadPanel("a", true)).toBe(false);
  });

  it("не-булево значение игнорируется", () => {
    localStorage.setItem("forge.panels", JSON.stringify({ a: "да" }));
    expect(loadPanel("a", true)).toBe(true);
  });
});
