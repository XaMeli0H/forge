import { describe, expect, it } from "vitest";
import { rivalMarkPct, scoreLine, standing, type MetricT } from "./metrics";

const m = (over: Partial<MetricT> = {}): MetricT => ({
  id: "1", title: "Норма сбережений", unit: "%", source: "finance_auto",
  auto_kind: "savings_rate", my_value: "22", rival_kind: "target",
  rival_label: "таргет 30%", rival_value: "30", direction: "higher_wins",
  is_green: false, hint: "", ...over,
});

describe("scoreLine", () => {
  it("считает зелёные из всех", () => {
    expect(scoreLine([m({ is_green: true }), m(), m({ is_green: true })]))
      .toEqual({ green: 2, total: 3 });
  });
  it("пустое табло — 0 из 0, а не падение", () => {
    expect(scoreLine([])).toEqual({ green: 0, total: 0 });
  });
});

describe("standing", () => {
  it("зелёная — впереди", () => expect(standing(m({ is_green: true }))).toBe("впереди"));
  it("красная — догоняешь", () => expect(standing(m())).toBe("догоняешь"));
  it("без значения — прочерк", () => {
    expect(standing(m({ my_value: null }))).toBe("—");
  });
});

describe("rivalMarkPct", () => {
  it("соперник впереди — отметка правее моего значения", () => {
    expect(rivalMarkPct("22", "30", "higher_wins")).toBeGreaterThan(50);
  });
  it("равные значения дают середину", () => {
    expect(rivalMarkPct("30", "30", "higher_wins")).toBe(50);
  });
  it("для lower_wins шкала переворачивается", () => {
    expect(rivalMarkPct("900", "1000", "lower_wins")).toBeGreaterThan(50);
  });
  it("нули и null не ломают шкалу", () => {
    expect(rivalMarkPct(null, "30", "higher_wins")).toBe(50);
    expect(rivalMarkPct("0", "0", "higher_wins")).toBe(50);
  });
});
