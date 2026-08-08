import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api, type Summary } from "../api/client";
import { maskMoney } from "../lib/mask";
import { netTotal } from "../lib/total";
import { pnl } from "../lib/pnl";
import { useSettings } from "../settings/SettingsContext";

export default function Pult() {
  const { data } = useQuery({ queryKey: ["summary"], queryFn: () => api.get<Summary>("/summary") });
  const { settings, toggleHideBalance } = useSettings();
  const nav = useNavigate();
  const spent = data?.month.spent_base_minor ?? 0;
  const topPockets = [...(data?.pockets.items ?? [])].sort((a, b) => b.balance_minor - a.balance_minor).slice(0, 2);
  const nextDue = data?.debts.next_due;
  const inv = data?.investments;
  const invPnl = pnl(inv?.cost_base_minor ?? 0, inv?.value_base_minor ?? 0);
  const invPnlCls = invPnl.abs >= 0 ? "text-accent" : "text-neg";
  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-4 text-lg font-semibold">Пульт</h1>
      <div className="grid grid-cols-2 gap-3 md:max-w-2xl md:grid-cols-3">
        <div className="col-span-2 rounded-xl border border-line border-t-2 border-t-accent bg-srf p-4">
          <div className="text-[10px] uppercase tracking-widest text-dim">Финансы</div>
          <div onClick={toggleHideBalance} className="mt-1 cursor-pointer text-2xl font-semibold">
            {data ? maskMoney(netTotal(data), "EUR", settings.hideBalance).replace("+", "") : "…"}
          </div>
          <div className="mt-1 text-sm text-dim">за месяц: <span className="text-neg">{maskMoney(spent, "EUR", settings.hideBalance)}</span></div>
        </div>

        <div className="rounded-xl border border-line bg-srf p-4">
          <div className="text-[10px] uppercase tracking-widest text-dim">Копилки</div>
          <div className="mt-1 text-xl font-semibold">{data ? maskMoney(data.pockets.total_minor, "EUR", settings.hideBalance).replace("+", "") : "…"}</div>
          <div className="mt-1 flex flex-col gap-0.5 text-xs text-dim">
            {topPockets.length === 0 && <span>пусто</span>}
            {topPockets.map(p => (
              <span key={p.id} className="flex justify-between"><span>{p.name}</span>
                <span>{maskMoney(p.balance_minor, "EUR", settings.hideBalance).replace("+", "")}</span></span>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-line bg-srf p-4">
          <div className="text-[10px] uppercase tracking-widest text-dim">Долги</div>
          <div className="mt-1 flex flex-col gap-0.5 text-sm">
            <span className="flex justify-between"><span className="text-dim">тебе</span>
              <span>{data ? maskMoney(data.debts.lent_open_minor, "EUR", settings.hideBalance).replace("+", "") : "…"}</span></span>
            <span className="flex justify-between"><span className="text-dim">ты</span>
              <span>{data ? maskMoney(data.debts.borrowed_open_minor, "EUR", settings.hideBalance).replace("+", "") : "…"}</span></span>
          </div>
          <div className={`mt-1 text-xs ${data && data.debts.overdue_count > 0 ? "text-neg" : "text-dim"}`}>
            {nextDue ? `${nextDue.counterparty} · до ${nextDue.due_date}` : "нет сроков"}
          </div>
        </div>

        <button type="button" onClick={() => nav("/investments")}
          className="rounded-xl border border-line bg-srf p-4 text-left hover:border-accent/40">
          <div className="text-[10px] uppercase tracking-widest text-dim">Инвестиции</div>
          <div className="mt-1 text-xl font-semibold">{data ? maskMoney(inv?.value_base_minor ?? 0, "EUR", settings.hideBalance).replace("+", "") : "…"}</div>
          {data && (
            <div className={`mt-1 text-xs font-medium ${invPnlCls}`}>
              {invPnl.pct >= 0 ? "+" : ""}{invPnl.pct.toFixed(1)}%
            </div>
          )}
        </button>

        {["Задачи", "Заметки"].map(t => (
          <div key={t} className="rounded-xl border border-line bg-srf p-4 text-dim/50">
            <div className="text-[10px] uppercase tracking-widest">{t}</div>
            <div className="mt-1 text-sm">скоро</div>
          </div>
        ))}
      </div>
    </div>
  );
}
