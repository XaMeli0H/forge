import { describe, expect, it } from "vitest";
import { parseOverloadConflict } from "./obligationConflict";

const BODY = JSON.stringify({
  detail: {
    message: "перегруз — что снимешь?",
    active: [{ id: "a1", title: "Первое" }, { id: "a2", title: "Второе" }],
    limit: 5,
  },
});

describe("parseOverloadConflict", () => {
  it("разбирает тело 409 с активными обязательствами", () => {
    expect(parseOverloadConflict(BODY)).toEqual({
      message: "перегруз — что снимешь?",
      active: [{ id: "a1", title: "Первое" }, { id: "a2", title: "Второе" }],
      limit: 5,
    });
  });

  it("не JSON — null", () => {
    expect(parseOverloadConflict("название обязательства не может быть пустым")).toBeNull();
  });

  it("detail — строка (обычная 400-ошибка) — null", () => {
    expect(parseOverloadConflict(JSON.stringify({ detail: "обычная ошибка" }))).toBeNull();
  });

  it("detail.active отсутствует — null", () => {
    expect(parseOverloadConflict(JSON.stringify({ detail: { message: "x" } }))).toBeNull();
  });

  it("элемент active без title — null", () => {
    expect(parseOverloadConflict(JSON.stringify({
      detail: { message: "x", active: [{ id: "a1" }], limit: 5 },
    }))).toBeNull();
  });
});
