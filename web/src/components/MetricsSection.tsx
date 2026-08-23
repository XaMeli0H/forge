import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { AppIcon } from "./AppIcon";
import MetricModal from "./MetricModal";
import { standing, type MetricT } from "../lib/metrics";

// Список метрик в настройках. Нужен, чтобы метрику, не привязанную ни к одной
// цели, вообще можно было найти и поправить: с Пульта карточка только
// показывается, а из цели видна лишь её собственная.
export default function MetricsSection() {
  const metrics = useQuery({ queryKey: ["metrics"], queryFn: () => api.get<MetricT[]>("/metrics") });
  const [editing, setEditing] = useState<MetricT | null | "new">(null);
  const items = metrics.data ?? [];

  return (
    <section className="rounded-xl border border-line bg-srf p-4">
      <div className="mb-2 flex items-center justify-between">
        <div className="text-sm font-medium">Метрики</div>
        <button onClick={() => setEditing("new")}
          className="flex items-center gap-1 text-sm text-accent">
          <AppIcon name="plus" className="size-4" /> Метрика
        </button>
      </div>

      <div className="flex flex-col gap-1.5">
        {items.map((m) => (
          <button key={m.id} onClick={() => setEditing(m)}
            className="flex items-baseline gap-2 rounded-lg border border-line px-3 py-2 text-left text-sm hover:border-accent/40">
            <span className="min-w-0 flex-1 truncate">{m.title}</span>
            <span className={`shrink-0 text-xs ${m.is_green ? "text-accent" : "text-dim"}`}>
              {m.my_value ?? "—"} / {m.rival_value ?? "—"} {m.unit}
            </span>
            <span className="shrink-0 text-xs text-dim">{standing(m)}</span>
          </button>
        ))}
        {metrics.isSuccess && items.length === 0 && (
          <p className="text-sm text-dim">
            Метрик нет. Метрика — это счёт «ты против соперника»: что меряешь и
            какой таргет считаешь победой.
          </p>
        )}
      </div>

      {editing && (
        <MetricModal metric={editing === "new" ? null : editing}
          onClose={() => setEditing(null)} />
      )}
    </section>
  );
}
