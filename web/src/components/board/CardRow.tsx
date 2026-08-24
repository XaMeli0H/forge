import type { CardSearchT } from "../../api/client";
import { AppIcon } from "../AppIcon";
import { dueLabel, isOverdue } from "../../lib/dueDate";

// Строка карточки в плоских видах: «Список», «Все задачи», день календаря.
// В отличие от плитки на доске показывает ещё и путь — доску, цель, колонку.

const PRIORITY_BAR: Record<string, string> = {
  low: "bg-dim/50",
  med: "bg-accent/70",
  high: "bg-neg",
};

export default function CardRow({ card, showPath = true, onOpen }: {
  card: CardSearchT; showPath?: boolean; onOpen: () => void;
}) {
  const overdue = isOverdue(card.due_date, card.done);
  const bar = PRIORITY_BAR[card.priority];
  return (
    <button onClick={onOpen}
      className={`flex w-full items-start gap-2 rounded-xl border bg-srf px-3 py-2.5 text-left hover:border-accent/40 ${
        card.is_goal ? "border-accent/50" : "border-line"}`}>
      {bar && <span className={`mt-0.5 w-0.5 shrink-0 self-stretch rounded-full ${bar}`} aria-hidden />}
      <div className="min-w-0 flex-1">
        {card.is_goal && (
          <div className="mb-1 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wide text-accent">
            <AppIcon name="target" className="size-3" />
            цель
          </div>
        )}
        <div className="flex items-start gap-2">
          <span className={`min-w-0 flex-1 text-sm ${card.is_goal ? "font-semibold" : ""} ${
            card.done ? "text-dim line-through" : ""}`}>
            {card.title}
          </span>
          {card.is_goal && card.effectiveness_pct !== null && (
            <span className="shrink-0 text-xs text-accent">{card.effectiveness_pct}%</span>
          )}
          {card.due_date && (
            <span className={`shrink-0 text-xs ${overdue ? "text-neg" : "text-dim"}`}>
              {dueLabel(card.due_date)}
            </span>
          )}
        </div>
        <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-dim">
          {card.labels.map((l) => (
            <span key={l.id} className="flex items-center gap-1">
              <span className="size-1.5 rounded-full" style={{ background: l.color || "var(--dim)" }} />
              {l.name}
            </span>
          ))}
          {!card.is_goal && card.goal_title && <span>→ {card.goal_title}</span>}
          {showPath && (
            <span className="truncate">{card.board_name} · {card.column_name}</span>
          )}
          {card.checklist_total > 0 && <span>{card.checklist_done}/{card.checklist_total}</span>}
          {card.comment_count > 0 && <span>💬 {card.comment_count}</span>}
          {card.attachment_count > 0 && <span>📎 {card.attachment_count}</span>}
          {card.repeats && <span title="повторяется">↻</span>}
        </div>
      </div>
    </button>
  );
}
