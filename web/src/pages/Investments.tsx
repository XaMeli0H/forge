import { useQuery } from "@tanstack/react-query";
import { api, type Investment, type Summary } from "../api/client";
import { maskMoney } from "../lib/mask";
import { pnl } from "../lib/pnl";
import { useSettings } from "../settings/SettingsContext";

const KIND_ICON: Record<string, string> = { stock: "⬖", cs_cases: "▣", other: "◇" };
const STALE_MS = 24 * 60 * 60 * 1000;

function isStale(inv: Investment): boolean {
  if (inv.price_source !== "auto") return false;
  if (!inv.last_priced_at) return true;
  return Date.now() - new Date(inv.last_priced_at).getTime() > STALE_MS;
}

function PnlPct({ pct }: { pct: number }) {
  const cls = pct >= 0 ? "text-accent" : "text-neg";
  return <span className={`text-xs font-medium ${cls}`}>{pct >= 0 ? "+" : ""}{pct.toFixed(1)}%</span>;
}

function InvestmentRow({ inv, hideBalance }: { inv: Investment; hideBalance: boolean }) {
  const { pct } = pnl(inv.cost_minor, inv.value_minor);
  const stale = isStale(inv);
  return (
    <div className="flex items-center justify-between rounded-xl border border-line bg-srf px-4 py-3">
      <div className="flex flex-col">
        <span className="text-sm font-medium">
          <span className="mr-1">{KIND_ICON[inv.kind] ?? "◇"}</span>
          {inv.name}
          {inv.ticker && <span className="ml-1 text-xs text-dim">{inv.ticker}</span>}
          {stale && <span className="ml-1 text-xs text-neg" title="цена устарела">⚠</span>}
        </span>
        <span className="text-xs text-dim">
          {inv.quantity != null && <>{inv.quantity} шт · </>}
          {inv.unit_price_minor != null ? maskMoney(inv.unit_price_minor, inv.currency, hideBalance).replace("+", "") : "—"}
        </span>
      </div>
      <div className="flex flex-col items-end">
        <span className="text-sm font-semibold">{maskMoney(inv.value_minor, inv.currency, hideBalance).replace("+", "")}</span>
        <span className="text-xs text-dim">из {maskMoney(inv.cost_minor, inv.currency, hideBalance).replace("+", "")}</span>
        <PnlPct pct={pct} />
      </div>
    </div>
  );
}

export default function Investments() {
  const investments = useQuery({ queryKey: ["investments"], queryFn: () => api.get<Investment[]>("/investments") });
  const summary = useQuery({ queryKey: ["summary"], queryFn: () => api.get<Summary>("/summary") });
  const { settings } = useSettings();

  const kpi = summary.data?.investments;
  const kpiPnl = pnl(kpi?.cost_base_minor ?? 0, kpi?.value_base_minor ?? 0);
  const pnlCls = kpiPnl.abs >= 0 ? "text-accent" : "text-neg";

  return (
    <div className="p-4 md:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 md:max-w-3xl">
        <h1 className="text-lg font-semibold">Инвестиции</h1>
        <div className="flex gap-2">
          <button disabled title="скоро" className="rounded-lg border border-line px-3 py-1.5 text-sm text-dim opacity-50">Обновить цены</button>
          <button disabled title="скоро" className="rounded-lg border border-line px-3 py-1.5 text-sm text-dim opacity-50">Импорт</button>
          <button disabled title="скоро" className="rounded-lg bg-accent-dim px-3 py-1.5 text-sm font-semibold text-accent opacity-50">+ Позиция</button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 md:max-w-2xl">
        <div className="rounded-xl border border-line bg-srf p-4">
          <div className="text-[10px] uppercase tracking-widest text-dim">Вложено</div>
          <div className="mt-1 text-xl font-semibold">
            {summary.data ? maskMoney(kpi!.cost_base_minor, "EUR", settings.hideBalance).replace("+", "") : "…"}
          </div>
        </div>
        <div className="rounded-xl border border-line bg-srf p-4">
          <div className="text-[10px] uppercase tracking-widest text-dim">Стоимость сейчас</div>
          <div className="mt-1 text-xl font-semibold">
            {summary.data ? maskMoney(kpi!.value_base_minor, "EUR", settings.hideBalance).replace("+", "") : "…"}
          </div>
        </div>
        <div className="rounded-xl border border-line bg-srf p-4">
          <div className="text-[10px] uppercase tracking-widest text-dim">P&L</div>
          <div className={`mt-1 text-xl font-semibold ${summary.data ? pnlCls : ""}`}>
            {summary.data ? maskMoney(kpiPnl.abs, "EUR", settings.hideBalance) : "…"}
          </div>
          {summary.data && (
            <div className={`mt-0.5 text-xs ${pnlCls}`}>{kpiPnl.pct >= 0 ? "+" : ""}{kpiPnl.pct.toFixed(1)}%</div>
          )}
        </div>
      </div>

      <div className="mt-5 flex max-w-xl flex-col gap-2">
        {(investments.data ?? []).map(inv => (
          <InvestmentRow key={inv.id} inv={inv} hideBalance={settings.hideBalance} />
        ))}
        {investments.data && investments.data.length === 0 && (
          <p className="text-sm text-dim">Пока нет позиций</p>
        )}
      </div>
    </div>
  );
}
