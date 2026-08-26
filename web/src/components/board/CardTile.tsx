import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import type { CardBriefT } from "../../api/client";
import { AppIcon } from "../AppIcon";
import { dueLabel, isOverdue } from "../../lib/dueDate";

// Полоска приоритета слева от заголовка. «none» — без полоски: у большинства
// карточек приоритета нет, и рисовать серую линию на каждой значит превратить
// её в шум.
const PRIORITY_BAR: Record<string, string> = {
  low: "bg-dim/50",
  med: "bg-accent/70",
  high: "bg-neg",
};

export function CardBody({ card, nested = false }: { card: CardBriefT; nested?: boolean }) {
  const overdue = isOverdue(card.due_date, card.done);
  const bar = PRIORITY_BAR[card.priority];
  const badges = (
    <>
      {card.due_date && (
        <span className={overdue ? "text-neg" : "text-dim"}>{dueLabel(card.due_date)}</span>
      )}
      {card.checklist_total > 0 && (
        <span className={card.checklist_done === card.checklist_total ? "text-accent" : "text-dim"}>
          {card.checklist_done}/{card.checklist_total}
        </span>
      )}
      {card.comment_count > 0 && <span className="text-dim">💬 {card.comment_count}</span>}
      {card.attachment_count > 0 && <span className="text-dim">📎 {card.attachment_count}</span>}
      {card.repeats && <span className="text-dim" title="повторяется">↻</span>}
    </>
  );
  const hasBadges = card.due_date || card.checklist_total > 0
    || card.comment_count > 0 || card.attachment_count > 0 || card.repeats;

  return (
    <div className="flex gap-2">
      {bar && <span className={`w-0.5 shrink-0 rounded-full ${bar}`} aria-hidden />}
      <div className="min-w-0 flex-1">
        {card.labels.length > 0 && (
          <div className="mb-1 flex flex-wrap gap-1">
            {card.labels.map((l) => (
              <span key={l.id} title={l.name}
                className="h-1.5 w-6 rounded-full"
                style={{ background: l.color || "var(--dim)" }} />
            ))}
          </div>
        )}
        {/* Шапка цели: мишень, слово «цель» и процент. Одного процента в углу
            было мало — на бегу он читался как случайное число. */}
        {card.is_goal && (
          <div className="mb-1 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wide text-accent">
            <AppIcon name="target" className="size-3" />
            цель
            {card.effectiveness_pct !== null && (
              <span className="ml-auto font-normal normal-case">
                {card.effectiveness_pct}%
              </span>
            )}
          </div>
        )}
        <div className={`text-sm ${card.is_goal ? "font-semibold" : ""} ${
          card.done ? "text-dim line-through" : ""}`}>
          {card.title}
        </div>
        {/* У задачи видно, ради чего она: связь есть в данных, но без имени
            цели на доске её не разглядеть. Под самой целью строка не нужна —
            цель стоит прямо над задачей, и повторять её имя значит писать
            одно и то же дважды подряд. */}
        {!card.is_goal && !nested && card.goal_title && (
          <div className="mt-0.5 truncate text-[11px] text-dim">→ {card.goal_title}</div>
        )}
        {hasBadges && <div className="mt-1 flex flex-wrap gap-2 text-xs">{badges}</div>}
      </div>
    </div>
  );
}

export default function CardTile({ card, nested = false, onOpen }: {
  /** Задача стоит под своей целью в этой же колонке — отбиваем отступом. */
  card: CardBriefT; nested?: boolean; onOpen: () => void;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } =
    useSortable({ id: card.id, data: { type: "card", columnId: card.column_id } });

  return (
    <div ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      // Оригинал прячем, пока карточка «в руке»: сама она едет в DragOverlay,
      // иначе на экране было бы две одинаковые карточки.
      className={`rounded-xl border bg-srf p-2.5 ${
        card.is_goal ? "border-accent/50" : "border-line"} ${
        nested ? "ml-4 border-l-2 border-l-accent/40" : ""} ${
        isDragging ? "opacity-0" : ""}`}>
      {/* Атрибуты перетаскивания висят на самой кнопке, а не на обёртке:
          dnd-kit ставит role="button", и на <div> вокруг <button> это давало
          кнопку внутри кнопки — экранный диктор читает такое как один
          непонятный элемент, а часть браузеров теряет на нём тап. */}
      <button onClick={onOpen} className="w-full text-left" {...attributes} {...listeners}>
        <CardBody card={card} nested={nested} />
      </button>
    </div>
  );
}

/** Карточка под пальцем: та же вёрстка, но без сортировки и обработчиков. */
export function CardGhost({ card }: { card: CardBriefT }) {
  return (
    <div className="rotate-2 rounded-xl border border-accent/40 bg-srf-over p-2.5 shadow-lg">
      <CardBody card={card} />
    </div>
  );
}
