import { describe, expect, it } from "vitest";
import { buildImportOverrides, type ImportPreviewRow } from "./importOverrides";

function row(over: Partial<ImportPreviewRow>): ImportPreviewRow {
  return {
    booked: "2026-08-10", amount_minor: -1500, merchant: "Kiosk", purpose: "",
    c24_category: null, category_id: null, category_name: null,
    needs_category: true, ask_always: false, external_id: "e1", duplicate: false,
    kind: "regular", manual_match: null,
    ...over,
  };
}

const emptyMarks = { catChoice: {}, skipped: new Set<string>(), anchorOf: {}, dontLearn: new Set<string>() };

describe("buildImportOverrides", () => {
  it("ручной выбор категории по умолчанию учит правило (learn: true)", () => {
    const rows = [row({ external_id: "e1" })];
    const out = buildImportOverrides(rows, { ...emptyMarks, catChoice: { e1: "cat-1" } });
    expect(out).toEqual([{
      external_id: "e1", category_id: "cat-1", merchant: "Kiosk", learn: true,
      role: undefined, anchor_external_id: undefined,
    }]);
  });

  it("тап по кнопке (dontLearn) гасит обучение для этой строки", () => {
    const rows = [row({ external_id: "e1" })];
    const out = buildImportOverrides(rows, {
      ...emptyMarks, catChoice: { e1: "cat-1" }, dontLearn: new Set(["e1"]),
    });
    expect(out[0].learn).not.toBe(true);  // false или отсутствие флага — обе формы «не учить»
  });

  it("перевод физлицу (ask_always) никогда не учится — даже если строку не отключали явно", () => {
    const rows = [row({ external_id: "e1", ask_always: true })];
    const withoutDontLearn = buildImportOverrides(rows, { ...emptyMarks, catChoice: { e1: "cat-1" } });
    expect(withoutDontLearn[0].learn).not.toBe(true);
    // и даже если этот же extid параллельно оказался в dontLearn — тоже не true
    const withDontLearn = buildImportOverrides(rows, {
      ...emptyMarks, catChoice: { e1: "cat-1" }, dontLearn: new Set(["e1"]),
    });
    expect(withDontLearn[0].learn).not.toBe(true);
  });

  it("без выбранной категории learn не передаётся вовсе", () => {
    const rows = [row({ external_id: "e1" })];
    // строка «затронута» через anchorOf, но категорию не выбирали
    const out = buildImportOverrides(rows, { ...emptyMarks, anchorOf: { e1: "e2" } });
    expect(out[0].category_id).toBeUndefined();
    expect(out[0].learn).toBeUndefined();
  });

  it("skip исключает остальную разметку той же строки", () => {
    const rows = [row({ external_id: "e1" })];
    const out = buildImportOverrides(rows, {
      catChoice: { e1: "cat-1" }, skipped: new Set(["e1"]), anchorOf: {}, dontLearn: new Set(),
    });
    expect(out).toEqual([{ external_id: "e1", skip: true }]);
  });
});
