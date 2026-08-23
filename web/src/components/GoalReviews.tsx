import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, type GoalT } from "../api/client";
import { errText } from "../lib/errText";
import { cardPath } from "../lib/nav";
import { localDay } from "../lib/dueDate";
import { useState } from "react";

// Промежуточный контроль (пункт 15 проработки): в срок цель сама просится на
// сверку. Блок показывается, только когда есть что сверять — пустой блок на
// главном экране это шум, который приучает не смотреть.
export default function GoalReviews({ goals }: { goals: GoalT[] }) {
  const qc = useQueryClient();
  const [err, setErr] = useState("");
  const today = localDay(new Date());

  const review = useMutation({
    mutationFn: (id: string) => api.post(`/goals/${id}/review`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["goals"] }),
    onError: (e: Error) => setErr(errText(e.message)),
  });

  const due = goals.filter((g) => g.review_due && g.status !== "done");
  if (due.length === 0) return null;

  return (
    <div className="mt-3 flex flex-col gap-2 md:max-w-xl">
      {due.map((g) => {
        const overdue = g.review_next_on !== null && g.review_next_on < today;
        return (
          <div key={g.id}
            className={`flex items-center gap-2 rounded-xl border bg-srf px-4 py-3 ${
              overdue ? "border-neg/50" : "border-line"}`}>
            <Link to={cardPath(g.card_id ?? "")} className="min-w-0 flex-1">
              <span className="block truncate text-sm font-medium">
                Пора свериться по цели «{g.title}»
              </span>
              <span className={`text-xs ${overdue ? "text-neg" : "text-dim"}`}>
                {overdue ? "сверка просрочена" : "сверка сегодня"}
              </span>
            </Link>
            <button onClick={() => review.mutate(g.id)} disabled={review.isPending}
              className="shrink-0 rounded-lg bg-accent-dim px-3 py-1.5 text-xs font-semibold text-accent disabled:opacity-40">
              Свериться
            </button>
          </div>
        );
      })}
      {err && <div className="text-xs text-neg">{err}</div>}
    </div>
  );
}
