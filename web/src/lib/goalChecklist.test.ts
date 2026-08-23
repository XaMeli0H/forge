import { describe, expect, it } from "vitest";
import type { GoalChecklistItemT } from "../api/client";
import { CHECKLIST, checklistDef, checklistGroups, remainingSteps } from "./goalChecklist";

// Тот же литерал лежит в api/tests/test_goal_checklist_calc.py. Переименование
// ключа с одной стороны уронит соответствующий тест — иначе уже сохранённые
// заметки потерялись бы молча.
const EXPECTED_KEYS = [
  "written", "clarity", "first_person", "as_order", "root_cause",
  "specific", "measurable", "attainable", "relevant", "time_bound", "visible",
  "responsible", "start_date", "deadline", "review", "incentives", "reward",
];

const EXPECTED_AUTO = [
  "written", "measurable", "relevant", "visible", "start_date", "deadline", "review",
];

describe("состав чек-листа", () => {
  it("ровно 17 пунктов в ожидаемом порядке", () => {
    expect(CHECKLIST.map((d) => d.key)).toEqual(EXPECTED_KEYS);
  });

  it("ключи уникальны", () => {
    expect(new Set(CHECKLIST.map((d) => d.key)).size).toBe(17);
  });

  it("авто-пункты совпадают с серверными", () => {
    expect(CHECKLIST.filter((d) => d.kind === "auto").map((d) => d.key))
      .toEqual(EXPECTED_AUTO);
  });

  it("группы дают 5, 6 и 6", () => {
    expect(checklistGroups().map((g) => g.items.length)).toEqual([5, 6, 6]);
  });

  it("группы покрывают все пункты без потерь", () => {
    expect(checklistGroups().flatMap((g) => g.items.map((d) => d.key)))
      .toEqual(EXPECTED_KEYS);
  });

  it("у каждого пункта непустой заголовок и текст", () => {
    for (const d of CHECKLIST) {
      expect(d.title.trim().length).toBeGreaterThan(0);
      expect(d.text.trim().length).toBeGreaterThan(40);
    }
  });

  it("у каждого авто-пункта задано поле, у осознанных его нет", () => {
    for (const d of CHECKLIST) {
      if (d.kind === "auto") expect(d.field).toBeTruthy();
      else expect(d.field).toBeUndefined();
    }
  });

  it("у каждого осознанного пункта есть подсказка для поля", () => {
    for (const d of CHECKLIST.filter((x) => x.kind === "reflect")) {
      expect(d.placeholder?.trim().length ?? 0).toBeGreaterThan(0);
    }
  });

  it("checklistDef находит пункт и не выдумывает несуществующий", () => {
    expect(checklistDef("reward")?.title).toBe("Вознаграждение за достижение цели");
    expect(checklistDef("нет-такого")).toBeUndefined();
  });
});

function item(key: string, done: boolean): GoalChecklistItemT {
  return { key, done, note: "" };
}

describe("remainingSteps", () => {
  it("всё проработано — проходить нечего", () => {
    expect(remainingSteps(EXPECTED_KEYS.map((k) => item(k, true)))).toEqual([]);
  });

  it("ничего не проработано — все 17 в порядке групп", () => {
    const steps = remainingSteps(EXPECTED_KEYS.map((k) => item(k, false)));
    expect(steps.map((d) => d.key)).toEqual(EXPECTED_KEYS);
  });

  it("возвращает только непроработанные", () => {
    const checklist = EXPECTED_KEYS.map((k) => item(k, k !== "reward" && k !== "clarity"));
    expect(remainingSteps(checklist).map((d) => d.key)).toEqual(["clarity", "reward"]);
  });

  it("незнакомый ключ с сервера не роняет проход", () => {
    const checklist = [...EXPECTED_KEYS.map((k) => item(k, true)), item("новьё", false)];
    expect(remainingSteps(checklist)).toEqual([]);
  });

  it("пустой ответ сервера означает, что проходить надо всё", () => {
    expect(remainingSteps([]).length).toBe(17);
  });
});
