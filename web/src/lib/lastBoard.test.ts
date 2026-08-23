import { describe, expect, it } from "vitest";
import { pickBoard } from "./lastBoard";

describe("pickBoard", () => {
  const boards = [{ id: "a" }, { id: "b" }];

  it("открывает запомненную доску", () => {
    expect(pickBoard(boards, "b")).toEqual({ id: "b" });
  });

  it("забытая доска — открываем первую", () => {
    expect(pickBoard(boards, null)).toEqual({ id: "a" });
  });

  it("удалённая доска не оставляет раздел пустым", () => {
    expect(pickBoard(boards, "исчезнувшая")).toEqual({ id: "a" });
  });

  it("досок нет — открывать нечего", () => {
    expect(pickBoard([], "a")).toBeNull();
  });
});
