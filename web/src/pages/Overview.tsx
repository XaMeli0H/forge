import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type Investment, type PocketT, type Summary } from "../api/client";
import CapitalChart from "../components/CapitalChart";
import MonthYearPicker from "../components/MonthYearPicker";
import { buildEntityOptions } from "../lib/overviewOptions";
import { kpiForEntity, type KpiTile } from "../lib/overviewKpi";
import { maskMoney } from "../lib/mask";
import { pnl } from "../lib/pnl";
import { investmentIcon } from "../lib/investmentIcon";
import { currentMonth } from "../lib/monthNav";
import { useSettings } from "../settings/SettingsContext";

type SeriesPoint = { at: string; value_base_minor: number };

function KpiTileCard({ tile, hideBalance }: { tile: KpiTile; hideBalance: boolean }) {
  const pnlCls = tile.pnl ? (tile.pnl.abs >= 0 ? "text-accent" : "text-neg") : "";
  const value = tile.pnl
    ? maskMoney(tile.minor, tile.currency, hideBalance)
    : maskMoney(tile.minor, tile.currency, hideBalance).replace("+", "");
  return (
    <div className="min-w-[140px] flex-1 rounded-xl border border-line bg-srf p-4">
      <div className="text-[10px] uppercase tracking-widest text-dim">{tile.label}</div>
      <div className={`mt-1 text-xl font-semibold ${pnlCls}`}>{value}</div>
      {tile.pnl && (
        <div className={`mt-0.5 text-xs ${pnlCls}`}>
          {tile.pnl.pct >= 0 ? "+" : ""}{tile.pnl.pct.toFixed(1)}%
        </div>
      )}
    </div>
  );
}

const PERIODS: { value: string; label: string }[] = [
  { value: "1m", label: "1М" },
  { value: "3m", label: "3М" },
  { value: "6m", label: "6М" },
  { value: "1y", label: "1Г" },
  { value: "all", label: "Всё" },
  { value: "month", label: "Месяц" },
];

export default function Overview() {
  const investments = useQuery({ queryKey: ["investments"], queryFn: () => api.get<Investment[]>("/investments") });
  const pockets = useQuery({ queryKey: ["pockets"], queryFn: () => api.get<PocketT[]>("/pockets") });
  const summary = useQuery({ queryKey: ["summary"], queryFn: () => api.get<Summary>("/summary") });
  const { settings } = useSettings();

  const [entity, setEntity] = useState("capital");
  const [period, setPeriod] = useState("6m");
  const [ym, setYm] = useState(() => currentMonth(new Date()));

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

  const seriesPeriod = period === "month" ? `month:${ym}` : period;
  const series = useQuery({
    queryKey: ["series", entity, seriesPeriod],
    queryFn: () => api.get<SeriesPoint[]>(`/series?entity=${entity}&period=${seriesPeriod}`),
  });

  const points = useMemo(() => series.data ?? [], [series.data]);

  const kpi = useMemo(
    () => kpiForEntity(entity, { summary: summary.data, investments: investments.data, pockets: pockets.data, series: points }),
    [entity, summary.data, investments.data, pockets.data, points],
  );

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

      <div className="mb-4 flex flex-wrap items-center gap-1.5 md:max-w-3xl">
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
        {period === "month" && <MonthYearPicker value={ym} onChange={setYm} />}
      </div>

      {kpi.tiles.length > 0 && (
        <div className="mb-4 flex flex-wrap items-stretch gap-3 md:max-w-3xl">
          {kpi.tiles.map(t => (
            <KpiTileCard key={t.label} tile={t} hideBalance={settings.hideBalance} />
          ))}
          {kpi.kind === "capital" && kpi.debts && (kpi.debts.lentMinor > 0 || kpi.debts.borrowedMinor > 0) && (
            <div className="flex items-center gap-2 self-center text-xs text-dim">
              <span className="text-accent">{maskMoney(kpi.debts.lentMinor, "EUR", settings.hideBalance)}</span>
              <span className="text-neg">{maskMoney(-kpi.debts.borrowedMinor, "EUR", settings.hideBalance)}</span>
            </div>
          )}
        </div>
      )}

      {series.isLoading && (
        <div className="flex min-h-[220px] max-w-3xl items-center justify-center rounded-xl border border-line bg-srf p-4">
          <span className="text-xs text-dim">загрузка…</span>
        </div>
      )}
      {series.isError && (
        <div className="flex min-h-[220px] max-w-3xl items-center justify-center rounded-xl border border-line bg-srf p-4">
          <span className="text-xs text-neg">ошибка загрузки серии</span>
        </div>
      )}
      {!series.isLoading && !series.isError && (
        <CapitalChart points={points} hideBalance={settings.hideBalance} />
      )}

      {kpi.kind === "investments" && (
        <div className="mt-4 flex max-w-xl flex-col gap-2">
          {(investments.data ?? []).map(inv => {
            const { pct } = pnl(inv.cost_minor, inv.value_minor);
            const pctCls = pct >= 0 ? "text-accent" : "text-neg";
            return (
              <div
                key={inv.id}
                className="flex items-center justify-between rounded-xl border border-line bg-srf px-4 py-3"
              >
                <span className="text-sm font-medium">
                  <span className="mr-1">{investmentIcon(inv.kind)}</span>
                  {inv.name}
                </span>
                <span className="flex items-center gap-2">
                  <span className="text-sm font-semibold">
                    {maskMoney(inv.value_minor, inv.currency, settings.hideBalance).replace("+", "")}
                  </span>
                  <span className={`text-xs font-medium ${pctCls}`}>
                    {pct >= 0 ? "+" : ""}{pct.toFixed(1)}%
                  </span>
                </span>
              </div>
            );
          })}
          {investments.data && investments.data.length === 0 && (
            <p className="text-sm text-dim">Пока нет позиций</p>
          )}
        </div>
      )}

      {kpi.kind === "capital" && summary.data && (
        <div className="mt-4 flex max-w-xl flex-col gap-2">
          <div className="flex items-center justify-between rounded-xl border border-line bg-srf px-4 py-3">
            <span className="text-sm text-dim">Счета + копилки</span>
            <span className="text-sm font-semibold">
              {maskMoney(summary.data.balance_base_minor, "EUR", settings.hideBalance).replace("+", "")}
            </span>
          </div>
          <div className="flex items-center justify-between rounded-xl border border-line bg-srf px-4 py-3">
            <span className="text-sm text-dim">Инвестиции</span>
            <span className="text-sm font-semibold">
              {maskMoney(summary.data.investments.value_base_minor, "EUR", settings.hideBalance).replace("+", "")}
            </span>
          </div>
        </div>
      )}

      {kpi.kind === "pocket" && kpi.pocket && (
        <div className="mt-4 max-w-xl rounded-xl border border-line bg-srf px-4 py-3">
          <div className="text-sm font-medium">{kpi.pocket.name}</div>
          <div className="text-sm text-dim">
            {maskMoney(kpi.pocket.balance_minor, "EUR", settings.hideBalance).replace("+", "")}
          </div>
        </div>
      )}

      {kpi.kind === "investment" && kpi.investment && (
        <div className="mt-4 max-w-xl rounded-xl border border-line bg-srf px-4 py-3">
          <div className="text-sm font-medium">
            <span className="mr-1">{investmentIcon(kpi.investment.kind)}</span>
            {kpi.investment.name}
          </div>
          <div className="text-sm text-dim">
            {maskMoney(kpi.investment.value_minor, kpi.investment.currency, settings.hideBalance).replace("+", "")}
          </div>
        </div>
      )}
    </div>
  );
}
