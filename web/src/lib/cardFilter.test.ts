import { describe, expect, it } from "vitest";
import { buildCardQuery, describeFilter, hasActiveFilter } from "./cardFilter";

describe("buildCardQuery", () => {
  it("пустой фильтр — пустая строка", () => {
    expect(buildCardQuery({})).toBe("");
  });

  it("пробелы вокруг запроса не попадают в URL", () => {
    expect(buildCardQuery({ q: "  банк  " })).toBe("?q=%D0%B1%D0%B0%D0%BD%D0%BA");
  });

  it("пустой запрос из одних пробелов не добавляет параметр", () => {
    expect(buildCardQuery({ q: "   " })).toBe("");
  });

  it("done=false — это фильтр, а не отсутствие фильтра", () => {
    expect(buildCardQuery({ done: false })).toBe("?done=false");
  });

  it("archived=false не гоняем — это умолчание сервера", () => {
    expect(buildCardQuery({ archived: false })).toBe("");
    expect(buildCardQuery({ archived: true })).toBe("?archived=true");
  });

  it("собирает несколько параметров", () => {
    expect(buildCardQuery({ boardId: "b1", priority: "high", dueBefore: "2026-09-01" }))
      .toBe("?board_id=b1&priority=high&due_before=2026-09-01");
  });
});

describe("describeFilter", () => {
  it("без фильтров — пусто", () => {
    expect(describeFilter({})).toBe("");
  });

  it("перечисляет активные условия", () => {
    expect(describeFilter({ q: "отчёт", priority: "high", done: false }))
      .toBe("«отчёт» · высокий приоритет · невыполненные");
  });

  it("показывает имя метки, а не её id", () => {
    expect(describeFilter({ labelId: "l1" }, "срочно")).toBe("метка срочно");
  });
});

describe("hasActiveFilter", () => {
  it("пустой фильтр неактивен", () => {
    expect(hasActiveFilter({})).toBe(false);
  });

  it("доска и цель не считаются фильтром — это область просмотра", () => {
    expect(hasActiveFilter({ boardId: "b1", goalId: "g1" })).toBe(false);
  });

  it("done=false активен", () => {
    expect(hasActiveFilter({ done: false })).toBe(true);
  });
});
