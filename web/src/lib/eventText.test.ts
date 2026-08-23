import { describe, expect, it } from "vitest";
import { eventText, eventTime } from "./eventText";

function ev(kind: string, payload: Record<string, string | null> = {}) {
  return { id: "1", kind, payload, created_at: "2026-08-23T14:35:00+00:00" };
}

describe("eventText", () => {
  it("создание называет колонку", () => {
    expect(eventText(ev("created", { column: "Надо" }))).toBe("создана в «Надо»");
  });

  it("создание подзадачи — без колонки", () => {
    expect(eventText(ev("created", { column: null }))).toBe("создана");
  });

  it("перенос показывает обе колонки", () => {
    expect(eventText(ev("moved", { from: "Надо", to: "Готово" })))
      .toBe("перенесена: Надо → Готово");
  });

  it("снятый срок показан прочерком, а не пустотой", () => {
    expect(eventText(ev("due_changed", { from: "2026-09-01", to: null })))
      .toBe("срок: 2026-09-01 → —");
  });

  it("метки называются по имени", () => {
    expect(eventText(ev("label_added", { label: "срочно" }))).toBe("метка срочно добавлена");
  });

  it("неизвестное событие не прячем", () => {
    expect(eventText(ev("нечто_новое"))).toBe("нечто_новое");
  });
});

describe("eventTime", () => {
  it("сегодня — время", () => {
    expect(eventTime("2026-08-23T14:35:00+00:00", "2026-08-23")).toBe("14:35");
  });

  it("раньше — дата", () => {
    expect(eventTime("2026-07-04T09:00:00+00:00", "2026-08-23")).toBe("4.07");
  });
});
