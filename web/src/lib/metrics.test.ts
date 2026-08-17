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
  it("без моего значения — прочерк", () => {
    expect(standing(m({ my_value: null }))).toBe("—");
  });
  it("без значения соперника — тоже прочерк", () => {
    expect(standing(m({ rival_value: null }))).toBe("—");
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
    // Одиночная проверка ">50" не отличает разворот от его отсутствия —
    // нужна пара: тот же числовой разрыв должен давать отметки по разные
    // стороны середины в зависимости от direction, иначе полоса (красится
    // по is_green) и отметка соперника на одной карточке говорят о разных
    // вещах.
    expect(rivalMarkPct("900", "1000", "lower_wins")).toBeLessThan(50);
    expect(rivalMarkPct("900", "1000", "higher_wins")).toBeGreaterThan(50);
  });
  it("разворот не зависит от того, чьё число больше — только от direction", () => {
    expect(rivalMarkPct("0", "500", "lower_wins")).toBeLessThan(50);
    expect(rivalMarkPct("500", "0", "lower_wins")).toBeGreaterThan(50);
  });
  it("масштаб — большее по модулю из двух значений, а не только моё или только чужое", () => {
    // Каждая проверка берёт случай, где "неправильный" операнд (только a
    // или только b) не совпадает с истинным максимумом, и подставляет
    // точное ожидаемое число — так мутация в выборе масштаба не проходит
    // незамеченной.
    expect(rivalMarkPct("100", "10", "higher_wins")).toBe(5);
    expect(rivalMarkPct("10", "100", "higher_wins")).toBe(95);
  });
  it("клэмп держит отметку в 0..100 даже при развороте знака между my и rival", () => {
    expect(rivalMarkPct("-100", "100", "higher_wins")).toBe(100);
    expect(rivalMarkPct("100", "-100", "higher_wins")).toBe(0);
  });
  it("нули и null не ломают шкалу", () => {
    expect(rivalMarkPct(null, "30", "higher_wins")).toBe(50);
    expect(rivalMarkPct("0", "0", "higher_wins")).toBe(50);
  });
});
