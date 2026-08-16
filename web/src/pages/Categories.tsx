import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import MonthYearPicker from "../components/MonthYearPicker";
import { rankCategories, type CategoryRow, type CategoryStatItem } from "../lib/categoryStats";
import { currentMonth } from "../lib/monthNav";
import { formatMinor } from "../lib/money";

type Stats = { month: string; items: CategoryStatItem[] };

function Row({ row }: { row: CategoryRow }) {
  const grew = row.delta_minor > 0;
  return (
    <div className="rounded-xl border border-line bg-srf px-4 py-3">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-sm font-medium">
          <span className="mr-1.5">{row.icon}</span>{row.name}
        </span>
        <span className="text-sm font-semibold">
          {formatMinor(row.spend_minor, "EUR").replace("+", "")}
        </span>
      </div>
      <div className="mt-1.5 h-1 overflow-hidden rounded bg-srf2">
        <span className="block h-full bg-accent/70" style={{ width: `${row.share_pct}%` }} />
      </div>
      <div className="mt-1 flex justify-between text-xs text-dim">
        <span>{row.share_pct}%</span>
        {row.delta_minor === 0
          ? <span>как в прошлом месяце</span>
          : <span className={grew ? "text-neg" : "text-accent"}>
              {grew ? "+" : "−"}{formatMinor(Math.abs(row.delta_minor), "EUR").replace("+", "")} к прошлому
            </span>}
      </div>
    </div>
  );
}

export default function Categories() {
  const [ym, setYm] = useState(() => currentMonth(new Date()));
  const stats = useQuery({
    queryKey: ["stats-categories", ym],
    queryFn: () => api.get<Stats>(`/stats/categories?month=${ym}`),
  });

  const { rows, total_minor, prev_total_minor } = rankCategories(stats.data?.items ?? []);
  const totalDelta = total_minor - prev_total_minor;

  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-3 text-lg font-semibold">По категориям</h1>

      <div className="mb-4 md:max-w-xl">
        <MonthYearPicker value={ym} onChange={setYm} />
      </div>

      <div className="flex max-w-xl flex-col gap-2">
        <div className="rounded-xl border border-line bg-srf px-4 py-3">
          <div className="text-[10px] uppercase tracking-widest text-dim">Потрачено за месяц</div>
          <div className="mt-1 text-xl font-semibold">
            {formatMinor(total_minor, "EUR").replace("+", "")}
          </div>
          {rows.length > 0 && (
            <div className={`mt-0.5 text-xs ${totalDelta > 0 ? "text-neg" : "text-accent"}`}>
              {totalDelta === 0 ? "как в прошлом месяце" : (
                <>{totalDelta > 0 ? "+" : "−"}
                {formatMinor(Math.abs(totalDelta), "EUR").replace("+", "")} к прошлому месяцу</>
              )}
            </div>
          )}
        </div>

        {stats.isLoading && <p className="text-sm text-dim">загрузка…</p>}
        {stats.isError && <p className="text-sm text-neg">ошибка загрузки статистики</p>}
        {!stats.isLoading && !stats.isError && rows.length === 0 && (
          <p className="text-sm text-dim">В этом месяце трат не было</p>
        )}
        {rows.map(r => <Row key={r.key} row={r} />)}
      </div>
    </div>
  );
}
