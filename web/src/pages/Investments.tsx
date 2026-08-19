import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Investment, type Summary } from "../api/client";
import { maskMoney } from "../lib/mask";
import { pnl } from "../lib/pnl";
import { needsRefresh } from "../lib/staleness";
import { alertTriggered } from "../lib/alert";
import { investmentIcon } from "../lib/investmentIcon";
import { useSettings } from "../settings/SettingsContext";
import InvestmentModal from "../components/InvestmentModal";
import { errText } from "../lib/errText";

const STALE_MS = 24 * 60 * 60 * 1000;
const TTL_MS = 12 * 60 * 60 * 1000;

function isStale(inv: Investment): boolean {
  if (inv.price_source !== "auto") return false;
  if (!inv.last_priced_at) return true;
  return Date.now() - new Date(inv.last_priced_at).getTime() > STALE_MS;
}

function PnlPct({ pct }: { pct: number }) {
  const cls = pct >= 0 ? "text-accent" : "text-neg";
  return <span className={`text-xs font-medium ${cls}`}>{pct >= 0 ? "+" : ""}{pct.toFixed(1)}%</span>;
}

function InvestmentRow({ inv, hideBalance, onClick }: { inv: Investment; hideBalance: boolean; onClick: () => void }) {
  const { pct } = pnl(inv.cost_minor, inv.value_minor);
  const stale = isStale(inv);
  const alerting = alertTriggered(inv);
  return (
    <button type="button" onClick={onClick}
      className="flex items-center justify-between rounded-xl border border-line bg-srf px-4 py-3 text-left hover:border-accent/40">
      <div className="flex flex-col">
        <span className="text-sm font-medium">
          <span className="mr-1">{investmentIcon(inv.kind)}</span>
          {inv.name}
          {inv.ticker && <span className="ml-1 text-xs text-dim">{inv.ticker}</span>}
          {stale && <span className="ml-1 text-xs text-neg" title="цена устарела">⚠</span>}
          {alerting && <span className="ml-1 text-xs" title="Цена достигла порога">🔔</span>}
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
    </button>
  );
}

export default function Investments() {
  const qc = useQueryClient();
  const investments = useQuery({ queryKey: ["investments"], queryFn: () => api.get<Investment[]>("/investments") });
  const summary = useQuery({ queryKey: ["summary"], queryFn: () => api.get<Summary>("/summary") });
  const { settings } = useSettings();
  const [modal, setModal] = useState<Investment | null | "new">(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const autoRefreshed = useRef(false);

  const flashStatus = (msg: string) => {
    setStatusMsg(msg);
    window.setTimeout(() => setStatusMsg(null), 4000);
  };

  const refresh = useMutation({
    mutationFn: () => api.post<{ updated: number; failed: string[] }>("/investments/refresh-prices"),
    onSuccess: res => {
      qc.invalidateQueries({ queryKey: ["investments"] });
      qc.invalidateQueries({ queryKey: ["summary"] });
      flashStatus(`обновлено ${res.updated}, ошибок ${res.failed.length}`);
    },
    onError: (e: Error) => flashStatus(errText(e.message)),
  });

  const importCases = useMutation({
    mutationFn: async (file: File) => {
      const text = await file.text();
      const parsed = JSON.parse(text);
      return api.post("/investments/import-cases", parsed);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["investments"] });
      qc.invalidateQueries({ queryKey: ["summary"] });
      flashStatus("импорт завершён");
    },
    onError: (e: Error) => flashStatus(`импорт: ${errText(e.message)}`),
  });

  useEffect(() => {
    if (!investments.data || autoRefreshed.current) return;
    if (needsRefresh(investments.data, TTL_MS, Date.now())) {
      autoRefreshed.current = true;
      api.post("/investments/refresh-prices")
        .then(() => {
          qc.invalidateQueries({ queryKey: ["investments"] });
          qc.invalidateQueries({ queryKey: ["summary"] });
        })
        .catch(() => {});
    }
  }, [investments.data, qc]);

  const kpi = summary.data?.investments;
  const kpiPnl = pnl(kpi?.cost_base_minor ?? 0, kpi?.value_base_minor ?? 0);
  const pnlCls = kpiPnl.abs >= 0 ? "text-accent" : "text-neg";

  return (
    <div>
      {/* Заголовок и паддинг общие для раздела «Финансы» — рисует Finance.tsx.
          Кнопки действий остаются, только заголовок «Инвестиции» убран.
          Выравнивание по левому краю — опора на левую границу колонки
          (как у карточек ниже), а не на правый край случайной ширины
          контейнера: в паре с активной вкладкой подменю справа-выровненная
          зелёная кнопка читалась как вторая полоса вкладок. */}
      <div className="mb-4 flex flex-wrap items-center justify-start gap-2 md:max-w-3xl">
        <div className="flex gap-2">
          <button onClick={() => refresh.mutate()} disabled={refresh.isPending}
            className="rounded-lg border border-line px-3 py-1.5 text-sm text-dim disabled:opacity-50">
            {refresh.isPending ? "…" : "Обновить цены"}
          </button>
          <button onClick={() => fileRef.current?.click()} disabled={importCases.isPending}
            className="rounded-lg border border-line px-3 py-1.5 text-sm text-dim disabled:opacity-50">
            {importCases.isPending ? "…" : "Импорт"}
          </button>
          <input ref={fileRef} type="file" accept="application/json,.json" className="hidden"
            onChange={e => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (f) importCases.mutate(f);
            }} />
          <button onClick={() => setModal("new")}
            className="rounded-lg bg-accent-dim px-3 py-1.5 text-sm font-semibold text-accent">+ Позиция</button>
        </div>
      </div>
      {statusMsg && <div className="mb-2 text-xs text-dim md:max-w-3xl">{statusMsg}</div>}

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
          <InvestmentRow key={inv.id} inv={inv} hideBalance={settings.hideBalance} onClick={() => setModal(inv)} />
        ))}
        {investments.data && investments.data.length === 0 && (
          <p className="text-sm text-dim">Пока нет позиций</p>
        )}
      </div>
      {modal && <InvestmentModal investment={modal === "new" ? null : modal} onClose={() => setModal(null)} />}
    </div>
  );
}
