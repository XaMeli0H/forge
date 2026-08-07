import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type Investment, type PocketT } from "../api/client";
import { maskMoney } from "../lib/mask";
import { buildEntityOptions } from "../lib/overviewOptions";
import { useSettings } from "../settings/SettingsContext";

type SeriesPoint = { at: string; value_base_minor: number };

const PERIODS: { value: string; label: string }[] = [
  { value: "1m", label: "1М" },
  { value: "3m", label: "3М" },
  { value: "6m", label: "6М" },
  { value: "1y", label: "1Г" },
  { value: "all", label: "Всё" },
];

export default function Overview() {
  const investments = useQuery({ queryKey: ["investments"], queryFn: () => api.get<Investment[]>("/investments") });
  const pockets = useQuery({ queryKey: ["pockets"], queryFn: () => api.get<PocketT[]>("/pockets") });
  const { settings } = useSettings();

  const [entity, setEntity] = useState("capital");
  const [period, setPeriod] = useState("6m");

  const options = useMemo(
    () => buildEntityOptions(investments.data, pockets.data),
    [investments.data, pockets.data],
  );
  const grouped = useMemo(() => {
    const groups = new Map<string, typeof options>();
    for (const o of options) {
      if (!groups.has(o.group)) groups.set(o.group, []);
      groups.get(o.group)!.push(o);
    }
    return [...groups.entries()];
  }, [options]);

  const series = useQuery({
    queryKey: ["series", entity, period],
    queryFn: () => api.get<SeriesPoint[]>(`/series?entity=${entity}&period=${period}`),
  });

  const points = series.data ?? [];
  const last = points.length > 0 ? points[points.length - 1] : null;

  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-4 text-lg font-semibold">Обзор</h1>

      <div className="mb-3 md:max-w-3xl">
        <label className="mb-1 block text-[10px] uppercase tracking-widest text-dim">Что показать</label>
        <select
          value={entity}
          onChange={e => setEntity(e.target.value)}
          className="w-full max-w-xs rounded-lg border border-line bg-srf px-3 py-2 text-sm text-ink"
        >
          {grouped.map(([group, opts]) => (
            <optgroup key={group} label={group}>
              {opts.map(o => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </optgroup>
          ))}
        </select>
      </div>

      <div className="mb-4 flex flex-wrap gap-1.5 md:max-w-3xl">
        {PERIODS.map(p => (
          <button
            key={p.value}
            type="button"
            onClick={() => setPeriod(p.value)}
            className={`rounded-lg px-3 py-1.5 text-sm ${
              period === p.value
                ? "bg-accent-dim font-semibold text-accent"
                : "border border-line text-dim hover:text-ink"
            }`}
          >
            {p.label}
          </button>
        ))}
      </div>

      <div className="flex min-h-[220px] max-w-3xl flex-col items-center justify-center gap-2 rounded-xl border border-line bg-srf p-4 text-center">
        <span className="text-sm text-dim">график — след. шаг</span>
        {series.isLoading && <span className="text-xs text-dim">загрузка…</span>}
        {series.isError && <span className="text-xs text-neg">ошибка загрузки серии</span>}
        {!series.isLoading && !series.isError && (
          <span className="text-xs text-dim">
            {points.length} точек
            {last && <> · последняя: {maskMoney(last.value_base_minor, "EUR", settings.hideBalance).replace("+", "")}</>}
          </span>
        )}
      </div>
    </div>
  );
}
