import { describe, expect, it } from "vitest";
import { maskMoney } from "./mask";

describe("maskMoney", () => {
  it("показывает через formatMinor когда не скрыто", () => {
    expect(maskMoney(123561, "EUR", false)).toBe("+1 235,61 €");
  });
  it("прячет цифры, оставляя символ валюты", () => {
    expect(maskMoney(123561, "EUR", true)).toBe("••• €");
    expect(maskMoney(-5000, "UAH", true)).toBe("••• ₴");
  });
});
