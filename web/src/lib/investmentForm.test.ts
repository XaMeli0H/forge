import { describe, expect, it } from "vitest";
import { canSubmit } from "./investmentForm";

const empty = { ticker: "", quantity: "", cost: "", name: "", value: "" };

describe("canSubmit", () => {
  it("stock без автоподсказки, но с ticker+quantity+cost → true", () => {
    expect(canSubmit("stock", { ...empty, ticker: "AAPL", quantity: "3.5", cost: "950" })).toBe(true);
  });

  it("stock без тикера → false", () => {
    expect(canSubmit("stock", { ...empty, quantity: "3.5", cost: "950" })).toBe(false);
  });

  it("stock без количества → false", () => {
    expect(canSubmit("stock", { ...empty, ticker: "AAPL", cost: "950" })).toBe(false);
  });

  it("stock: тикер из пробелов → false", () => {
    expect(canSubmit("stock", { ...empty, ticker: "   ", quantity: "1", cost: "10" })).toBe(false);
  });

  it("cs_cases с name+cost+value → true", () => {
    expect(canSubmit("cs_cases", { ...empty, name: "CS cases", cost: "145", value: "150" })).toBe(true);
  });

  it("cs_cases без стоимости → false", () => {
    expect(canSubmit("cs_cases", { ...empty, name: "CS cases", cost: "145" })).toBe(false);
  });

  it("other без стоимости → false", () => {
    expect(canSubmit("other", { ...empty, name: "Gold", cost: "500" })).toBe(false);
  });
});
