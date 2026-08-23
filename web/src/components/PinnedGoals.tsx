import { Link } from "react-router-dom";
import type { GoalT } from "../api/client";
import { dueLabel } from "../lib/dueDate";
import { cardPath } from "../lib/nav";

// «Visible — видимая» (пункт 11 проработки): закреплённая цель постоянно на
// виду. Строкой на цель, а не карточками: §4.2 требует, чтобы Пульт влезал на
// 390px без скролла, а пять карточек целей его сломают.

const CROWD = 3;

export default function PinnedGoals({ goals }: { goals: GoalT[] }) {
  const pinned = goals.filter((g) => g.pinned && g.status !== "done");
  if (pinned.length === 0) return null;

  return (
    <div className="mt-3 rounded-xl border border-line bg-srf px-4 py-3 md:max-w-xl">
      <div className="text-[10px] uppercase tracking-widest text-dim">На виду</div>
      <div className="mt-1 flex flex-col gap-1">
        {pinned.map((g) => (
          <Link key={g.id} to={cardPath(g.card_id ?? "")}
            className="flex items-baseline gap-2 text-sm hover:text-accent">
            <span className="min-w-0 flex-1 truncate">{g.title}</span>
            <span className="shrink-0 text-xs text-dim">
              {g.effectiveness_done}/{g.effectiveness_total}
              {g.due_date && ` · до ${dueLabel(g.due_date)}`}
            </span>
          </Link>
        ))}
      </div>
      {/* Не запрет, а замечание — в духе «обязательства X/5» и превышения
          лимита колонки. */}
      {pinned.length > CROWD && (
        <div className="mt-1 text-xs text-dim">
          на виду {pinned.length} целей — на виду ли они на самом деле?
        </div>
      )}
    </div>
  );
}
