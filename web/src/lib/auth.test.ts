import { describe, expect, it } from "vitest";
import { is401, Unauthorized } from "./auth";

describe("is401", () => {
  it("true для Unauthorized", () => {
    expect(is401(new Unauthorized())).toBe(true);
  });
  it("false для обычной ошибки", () => {
    expect(is401(new Error("boom"))).toBe(false);
  });
  it("false для не-ошибок", () => {
    expect(is401("boom")).toBe(false);
    expect(is401(null)).toBe(false);
    expect(is401(undefined)).toBe(false);
  });
});
