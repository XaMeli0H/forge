import { describe, expect, it } from "vitest";
import type { CardBriefT, ColumnT } from "../api/client";
import { applyCardMove, mergeColumns } from "./boardOptimistic";

function card(id: string, done = false): CardBriefT {
  return {
    id, column_id: "", title: id, due_date: null, start_date: null, priority: "none",
    done, sort_order: 0, repeats: false, labels: [],
    checklist_done: 0, checklist_total: 0,
    comment_count: 0, attachment_count: 0,
    goal_id: null, goal_title: null, is_goal: false, own_goal_id: null,
    effectiveness_pct: null,
  };
}

function column(id: string, cards: CardBriefT[], extra: Partial<ColumnT> = {}): ColumnT {
  return {
    id, board_id: "b", name: id, color: "", sort_order: 0, wip_limit: null,
    is_done: false, archived: false, card_count: cards.length, over_limit: false,
    cards, ...extra,
  };
}

const columns = (): ColumnT[] => [
  column("todo", [card("a"), card("b"), card("c")]),
  column("doing", [card("x")]),
  column("done", [], { is_done: true }),
];

describe("applyCardMove", () => {
  it("переставляет внутри колонки", () => {
    const out = applyCardMove(columns(), "a", "todo", 2);
    expect(out[0].cards.map((c) => c.id)).toEqual(["b", "c", "a"]);
  });

  it("переносит в другую колонку и правит счётчики", () => {
    const out = applyCardMove(columns(), "a", "doing", 0);
    expect(out[0].cards.map((c) => c.id)).toEqual(["b", "c"]);
    expect(out[0].card_count).toBe(2);
    expect(out[1].cards.map((c) => c.id)).toEqual(["a", "x"]);
    expect(out[1].card_count).toBe(2);
  });

  it("перенумеровывает sort_order подряд с нуля", () => {
    const out = applyCardMove(columns(), "c", "todo", 0);
    expect(out[0].cards.map((c) => c.sort_order)).toEqual([0, 1, 2]);
  });

  it("проставляет column_id перенесённой карточке", () => {
    const out = applyCardMove(columns(), "a", "doing", 0);
    expect(out[1].cards[0].column_id).toBe("doing");
  });

  it("перенос в is_done-колонку помечает выполненной", () => {
    const out = applyCardMove(columns(), "a", "done", 0);
    expect(out[2].cards[0].done).toBe(true);
  });

  it("перенос из is_done-колонки снимает отметку", () => {
    const start = [
      column("todo", []),
      column("done", [card("z", true)], { is_done: true }),
    ];
    const out = applyCardMove(start, "z", "todo", 0);
    expect(out[0].cards[0].done).toBe(false);
  });

  it("перенос между рабочими колонками не трогает отметку", () => {
    const start = [column("todo", [card("z", true)]), column("doing", [])];
    const out = applyCardMove(start, "z", "doing", 0);
    expect(out[1].cards[0].done).toBe(true);
  });

  it("превышение лимита пересчитывается сразу", () => {
    const start = [
      column("todo", [card("a")]),
      column("doing", [card("x")], { wip_limit: 1 }),
    ];
    const out = applyCardMove(start, "a", "doing", 0);
    expect(out[1].over_limit).toBe(true);
  });

  it("неизвестная карточка или колонка ничего не ломает", () => {
    const start = columns();
    expect(applyCardMove(start, "нет", "todo", 0)).toBe(start);
    expect(applyCardMove(start, "a", "нет", 0)).toBe(start);
  });
});

describe("mergeColumns", () => {
  it("заменяет только пришедшие колонки", () => {
    const fresh = [column("doing", [card("x"), card("a")])];
    const out = mergeColumns(columns(), fresh);
    expect(out[1].cards.map((c) => c.id)).toEqual(["x", "a"]);
    expect(out[0].cards.map((c) => c.id)).toEqual(["a", "b", "c"]);
  });
});
