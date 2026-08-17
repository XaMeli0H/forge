import { describe, expect, it } from "vitest";
import { errText } from "./errText";

describe("errText", () => {
  it("строковый detail — возвращает его как есть", () => {
    expect(errText('{"detail":"ход дня уже выбран"}')).toBe("ход дня уже выбран");
  });
  it("detail-объект с message — возвращает message, а не весь JSON", () => {
    expect(errText('{"detail":{"message":"перегруз — что снимешь?","active":[],"limit":5}}'))
      .toBe("перегруз — что снимешь?");
  });
  it("не JSON (напр. statusText) — возвращает исходную строку", () => {
    expect(errText("Internal Server Error")).toBe("Internal Server Error");
  });
  it("JSON без detail — возвращает исходную строку, а не падает", () => {
    expect(errText('{"foo":"bar"}')).toBe('{"foo":"bar"}');
  });
  it("detail-объект без message — возвращает исходную строку", () => {
    const raw = '{"detail":{"active":[],"limit":5}}';
    expect(errText(raw)).toBe(raw);
  });
});
