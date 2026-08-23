import { describe, expect, it } from "vitest";
import { formatRule, ruleKind, ruleWeekdays } from "./repeatRule";

describe("formatRule", () => {
  it("совпадает с формулировками сервера", () => {
    expect(formatRule("daily")).toBe("каждый день");
    expect(formatRule("every:3d")).toBe("каждые 3 дня");
    expect(formatRule("every:10d")).toBe("каждые 10 дней");
    expect(formatRule("weekly:mo,we,fr")).toBe("каждые пн, ср, пт");
    expect(formatRule("monthly:15")).toBe("15-го числа");
    expect(formatRule("yearly:03-08")).toBe("каждое 8 марта");
  });

  it("нет правила — нет подписи", () => {
    expect(formatRule(null)).toBe("");
    expect(formatRule("")).toBe("");
  });

  it("мусор не показываем как есть", () => {
    for (const bad of ["нечто", "weekly:", "weekly:xx", "every:0d", "monthly:32", "yearly:13-01"]) {
      expect(formatRule(bad)).toBe("");
    }
  });
});

describe("ruleKind", () => {
  it("узнаёт вид правила", () => {
    expect(ruleKind("daily")).toBe("daily");
    expect(ruleKind("every:2d")).toBe("every");
    expect(ruleKind("weekly:mo")).toBe("weekly");
    expect(ruleKind("monthly:1")).toBe("monthly");
    expect(ruleKind("yearly:01-01")).toBe("yearly");
  });

  it("нет правила или мусор — none", () => {
    expect(ruleKind(null)).toBe("none");
    expect(ruleKind("нечто")).toBe("none");
  });
});

describe("ruleWeekdays", () => {
  it("вынимает выбранные дни", () => {
    expect(ruleWeekdays("weekly:mo,fr")).toEqual(["mo", "fr"]);
  });

  it("не недельное правило — пусто", () => {
    expect(ruleWeekdays("daily")).toEqual([]);
  });
});
