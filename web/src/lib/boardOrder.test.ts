import { describe, expect, it } from "vitest";
import { moveAcross, moveWithin } from "./boardOrder";

// Те же случаи, что в api/tests/test_board_order.py — расхождение реализаций
// означало бы, что оптимистичный UI показывает не тот порядок, что в базе.
describe("moveWithin", () => {
  it("двигает вниз", () => {
    expect(moveWithin(["a", "b", "c", "d"], "a", 2)).toEqual(["b", "c", "a", "d"]);
  });

  it("двигает вверх", () => {
    expect(moveWithin(["a", "b", "c", "d"], "d", 1)).toEqual(["a", "d", "b", "c"]);
  });

  it("перенос на то же место ничего не меняет", () => {
    expect(moveWithin(["a", "b", "c"], "b", 1)).toEqual(["a", "b", "c"]);
  });

  it("индекс за концом зажимается в конец", () => {
    expect(moveWithin(["a", "b", "c"], "a", 99)).toEqual(["b", "c", "a"]);
  });

  it("отрицательный индекс зажимается в начало", () => {
    expect(moveWithin(["a", "b", "c"], "c", -5)).toEqual(["c", "a", "b"]);
  });

  it("незнакомый элемент оставляет список как был", () => {
    expect(moveWithin(["a", "b"], "z", 0)).toEqual(["a", "b"]);
  });
});

describe("moveAcross", () => {
  it("переносит в пустую колонку", () => {
    expect(moveAcross(["a", "b"], [], "a", 0)).toEqual([["b"], ["a"]]);
  });

  it("переносит в середину", () => {
    expect(moveAcross(["a"], ["x", "y", "z"], "a", 2)).toEqual([[], ["x", "y", "a", "z"]]);
  });

  it("зажимает индекс", () => {
    expect(moveAcross(["a"], ["x"], "a", 99)).toEqual([[], ["x", "a"]]);
  });

  it("незнакомый элемент оставляет оба списка как были", () => {
    expect(moveAcross(["a"], ["x"], "z", 0)).toEqual([["a"], ["x"]]);
  });

  it("не мутирует входные массивы", () => {
    const src = ["a", "b"];
    const dst = ["x"];
    moveAcross(src, dst, "a", 0);
    expect(src).toEqual(["a", "b"]);
    expect(dst).toEqual(["x"]);
  });
});
