import { useDroppable } from "@dnd-kit/core";
import { SortableContext, useSortable, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import type { CardBriefT, ColumnT } from "../../api/client";
import { AppIcon } from "../AppIcon";
import CardTile from "./CardTile";
import { columnDroppableId } from "../../lib/boardDrop";

// Колонка на 390px занимает 85vw со snap-остановкой: так на телефоне видно
// край следующей колонки — иначе непонятно, что доска вообще прокручивается.
// На десктопе колонки делят ширину поровну, но не уже 288px: три колонки
// занимают экран целиком, а когда их станет много — упрутся в минимум, и
// доска поедет горизонтально, как и раньше.

/** Цели, чьи карточки лежат в этой же колонке: только их задачи имеет смысл
 *  отбивать отступом — задача, чья цель в соседней колонке, стоит сама по
 *  себе, и сдвиг вправо обещал бы группу, которой на экране нет. */
function goalsInColumn(column: ColumnT): Set<string> {
  const ids = new Set<string>();
  for (const card of column.cards) if (card.own_goal_id) ids.add(card.own_goal_id);
  return ids;
}

function isUnderItsGoal(card: CardBriefT, goalsHere: Set<string>): boolean {
  return !!card.goal_id && goalsHere.has(card.goal_id);
}

export default function Column({ column, onOpenCard, onMenu }: {
  column: ColumnT;
  onOpenCard: (cardId: string) => void;
  onMenu: (column: ColumnT) => void;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } =
    useSortable({ id: column.id, data: { type: "column" } });
  // Тело колонки — самостоятельная цель: без этого в пустую колонку
  // невозможно перетащить карточку, потому что ронять не на что.
  const { setNodeRef: setDropRef } = useDroppable({ id: columnDroppableId(column.id) });
  const goalsHere = goalsInColumn(column);

  return (
    <section ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      className={`flex w-[85vw] shrink-0 snap-start flex-col rounded-2xl border border-line bg-srf/60 md:w-auto md:min-w-72 md:shrink md:grow md:basis-0 ${
        isDragging ? "opacity-40" : ""}`}>
      <header className="sticky top-0 z-10 flex items-center gap-2 rounded-t-2xl bg-srf-over/95 px-3 py-2 backdrop-blur">
        {column.color && (
          <span className="size-2 shrink-0 rounded-full" style={{ background: column.color }} />
        )}
        <span className="min-w-0 flex-1 cursor-grab truncate text-sm font-medium active:cursor-grabbing"
          {...attributes} {...listeners}>
          {column.name}
        </span>
        <span className={`shrink-0 text-xs ${column.over_limit ? "text-neg" : "text-dim"}`}>
          {column.card_count}{column.wip_limit !== null && `/${column.wip_limit}`}
        </span>
        <button onClick={() => onMenu(column)} aria-label={`Меню колонки ${column.name}`}
          className="flex size-7 shrink-0 items-center justify-center rounded-lg text-dim">
          <AppIcon name="more" className="size-4" />
        </button>
      </header>

      <div ref={setDropRef} className="flex min-h-24 flex-1 flex-col gap-2 p-2">
        <SortableContext items={column.cards.map((c) => c.id)} strategy={verticalListSortingStrategy}>
          {column.cards.map((card) => (
            <CardTile key={card.id} card={card} nested={isUnderItsGoal(card, goalsHere)}
              onOpen={() => onOpenCard(card.id)} />
          ))}
        </SortableContext>
      </div>
    </section>
  );
}

/** Колонка под пальцем при перетаскивании самой колонки. */
export function ColumnGhost({ column }: { column: ColumnT }) {
  return (
    <div className="w-[85vw] rotate-1 rounded-2xl border border-accent/40 bg-srf-over p-3 shadow-lg md:w-72">
      <div className="text-sm font-medium">{column.name}</div>
      <div className="mt-1 text-xs text-dim">{column.card_count} карточек</div>
    </div>
  );
}
