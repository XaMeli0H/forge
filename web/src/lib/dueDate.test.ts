import { describe, expect, it } from "vitest";
import { dueLabel, isOverdue, localDay } from "./dueDate";

describe("localDay", () => {
  it("берёт локальную дату, а не UTC", () => {
    // 23:30 по местному времени: toISOString() здесь дал бы следующий день
    // при положительном смещении — и срок «сегодня» превратился бы во «вчера».
    expect(localDay(new Date(2026, 7, 23, 23, 30))).toBe("2026-08-23");
  });
});

describe("dueLabel", () => {
  it("сегодня", () => expect(dueLabel("2026-08-23", "2026-08-23")).toBe("сегодня"));
  it("завтра", () => expect(dueLabel("2026-08-24", "2026-08-23")).toBe("завтра"));
  it("вчера", () => expect(dueLabel("2026-08-22", "2026-08-23")).toBe("вчера"));
  it("дальняя дата — число и месяц", () => {
    expect(dueLabel("2026-09-14", "2026-08-23")).toBe("14 сен");
  });
  it("переход через год", () => {
    expect(dueLabel("2027-01-01", "2026-12-31")).toBe("завтра");
  });
});

describe("isOverdue", () => {
  it("срок в прошлом и не сделано — просрочено", () => {
    expect(isOverdue("2026-08-22", false, "2026-08-23")).toBe(true);
  });
  it("выполненная карточка не просрочена", () => {
    expect(isOverdue("2026-08-01", true, "2026-08-23")).toBe(false);
  });
  it("сегодняшний срок ещё не просрочен", () => {
    expect(isOverdue("2026-08-23", false, "2026-08-23")).toBe(false);
  });
  it("без срока просрочки не бывает", () => {
    expect(isOverdue(null, false, "2026-08-23")).toBe(false);
  });
});
