import { describe, expect, it } from "vitest";
import { columnDroppableId, findCardColumn, resolveCardDrop } from "./boardDrop";

const columns = [
  { id: "todo", cards: [{ id: "a" }, { id: "b" }, { id: "c" }] },
  { id: "doing", cards: [{ id: "x" }] },
  { id: "done", cards: [] },
];

describe("resolveCardDrop", () => {
  it("на карточку в своей колонке — встаём на её место", () => {
    expect(resolveCardDrop(columns, "a", "c")).toEqual({ columnId: "todo", index: 2 });
  });

  it("на карточку в другой колонке", () => {
    expect(resolveCardDrop(columns, "a", "x")).toEqual({ columnId: "doing", index: 0 });
  });

  it("на тело пустой колонки — в конец", () => {
    expect(resolveCardDrop(columns, "a", columnDroppableId("done")))
      .toEqual({ columnId: "done", index: 0 });
  });

  it("на тело непустой чужой колонки — в конец", () => {
    expect(resolveCardDrop(columns, "a", columnDroppableId("doing")))
      .toEqual({ columnId: "doing", index: 1 });
  });

  it("на тело собственной колонки — в конец с поправкой на изъятие", () => {
    expect(resolveCardDrop(columns, "a", columnDroppableId("todo")))
      .toEqual({ columnId: "todo", index: 2 });
  });

  it("бросили в пустоту — переноса нет", () => {
    expect(resolveCardDrop(columns, "a", null)).toBeNull();
  });

  it("бросили на саму себя — переноса нет", () => {
    expect(resolveCardDrop(columns, "a", "a")).toBeNull();
  });

  it("неизвестная цель — переноса нет", () => {
    expect(resolveCardDrop(columns, "a", "чужой-id")).toBeNull();
  });
});

describe("findCardColumn", () => {
  it("находит колонку карточки", () => {
    expect(findCardColumn(columns, "x")?.id).toBe("doing");
  });

  it("карточки нет — null", () => {
    expect(findCardColumn(columns, "нет")).toBeNull();
  });
});
