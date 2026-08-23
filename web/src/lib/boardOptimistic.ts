// Оптимистичное перекладывание карточки в кэше react-query.
// Через Tailscale задержка заметна: ждать ответа сервера перед отрисовкой
// значит показывать карточку прилипшей к пальцу на полсекунды. Поэтому
// доска перерисовывается сразу, а ответ сервера потом просто заменяет
// колонки целиком.

import type { CardBriefT, ColumnT } from "../api/client";
import { moveAcross, moveWithin } from "./boardOrder";

function withCards(column: ColumnT, cards: CardBriefT[]): ColumnT {
  return {
    ...column,
    cards: cards.map((c, i) => ({ ...c, column_id: column.id, sort_order: i })),
    card_count: cards.length,
    over_limit: column.wip_limit !== null && cards.length > column.wip_limit,
  };
}

/**
 * Перенос карточки между колонками ровно по тем же правилам, что на сервере
 * (см. lib/boardOrder.ts и api/app/board_order.py).
 *
 * Признак «выполнено» переставляется так же, как в move_card: только когда
 * is_done колонок различается.
 */
export function applyCardMove(
  columns: ColumnT[], cardId: string, toColumnId: string, toIndex: number,
): ColumnT[] {
  const from = columns.find((c) => c.cards.some((x) => x.id === cardId));
  const to = columns.find((c) => c.id === toColumnId);
  if (!from || !to) return columns;

  const card = from.cards.find((x) => x.id === cardId)!;
  const moved = from.id === to.id ? card : {
    ...card,
    done: from.is_done === to.is_done ? card.done : to.is_done,
  };
  const pool = new Map<string, CardBriefT>(
    [...from.cards, ...to.cards].map((c) => [c.id, c.id === cardId ? moved : c]));
  const pick = (ids: string[]) => ids.map((id) => pool.get(id)!);

  if (from.id === to.id) {
    const order = moveWithin(from.cards.map((c) => c.id), cardId, toIndex);
    return columns.map((c) => (c.id === from.id ? withCards(c, pick(order)) : c));
  }

  const [srcIds, dstIds] = moveAcross(
    from.cards.map((c) => c.id), to.cards.map((c) => c.id), cardId, toIndex);
  return columns.map((c) => {
    if (c.id === from.id) return withCards(c, pick(srcIds));
    if (c.id === to.id) return withCards(c, pick(dstIds));
    return c;
  });
}

/** Заменить в кэше колонки, которые вернул сервер после переноса. */
export function mergeColumns(columns: ColumnT[], fresh: ColumnT[]): ColumnT[] {
  const byId = new Map(fresh.map((c) => [c.id, c]));
  return columns.map((c) => byId.get(c.id) ?? c);
}
