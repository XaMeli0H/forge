import { describe, expect, it } from "vitest";
import { formatMinor, parseAmountInput } from "./money";

describe("formatMinor", () => {
  it("EUR с узким пробелом тысяч и запятой", () => {
    expect(formatMinor(-134020, "EUR")).toBe("−1 340,20 €");
    expect(formatMinor(320000, "EUR")).toBe("+3 200,00 €");
    expect(formatMinor(-45000, "UAH")).toBe("−450,00 ₴");
  });
});

describe("parseAmountInput", () => {
  it("запятая и точка равнозначны", () => {
    expect(parseAmountInput("34,90")).toBe(3490);
    expect(parseAmountInput("34.9")).toBe(3490);
    expect(parseAmountInput("1200")).toBe(120000);
  });
  it("мусор бросает", () => {
    expect(() => parseAmountInput("abc")).toThrow();
    expect(() => parseAmountInput("")).toThrow();
  });
});
