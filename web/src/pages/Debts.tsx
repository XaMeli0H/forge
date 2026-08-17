import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type DebtT, type Tx } from "../api/client";
import { formatMinor } from "../lib/money";
import { loadPanel, savePanel } from "../lib/panels";
import DebtModal from "../components/DebtModal";

type Suggestion = { transaction: Tx; debt_id: string; counterparty: string };
const SUGG_PANEL = "debtSuggestions";

function DebtCard({ d, onClick }: { d: DebtT; onClick: () => void }) {
  const overdue = d.status === "open" && d.due_date && d.due_date < new Date().toISOString().slice(0, 10);
  const pct = Math.min(100, Math.round((d.repaid_minor / d.amount_minor) * 100));
  return (
    <button onClick={onClick} className={`flex w-full flex-col rounded-xl border bg-srf px-4 py-3 text-left hover:border-accent/40 ${overdue ? "border-neg/50" : "border-line"} ${d.status === "closed" ? "opacity-50" : ""}`}>
      <span className="flex justify-between text-sm">
        <span className="font-medium">{d.counterparty}</span>
        <span className="font-semibold">{formatMinor(d.repaid_minor, d.currency).replace("+", "")} <span className="font-normal text-dim">из {formatMinor(d.amount_minor, d.currency).replace("+", "")}</span></span>
      </span>
      <span className="mt-1.5 h-1 overflow-hidden rounded bg-srf2"><span className="block h-full bg-accent/70" style={{ width: `${pct}%` }} /></span>
      <span className="mt-1 text-xs text-dim">
        {d.account_name ? (d.direction === "lent" ? "дал с " : "взял на ") + d.account_name : "в воздухе"}
      </span>
      <span className={`mt-0.5 text-xs ${overdue ? "text-neg" : "text-dim"}`}>
        {d.status === "closed"
          ? (d.closed_manually ? "закрыт вручную" : "закрыт")
          : d.due_date ? (overdue ? `просрочен с ${d.due_date}` : `до ${d.due_date}`) : "без срока"}
      </span>
    </button>
  );
}

export default function Debts() {
  const qc = useQueryClient();
  const debts = useQuery({ queryKey: ["debts"], queryFn: () => api.get<DebtT[]>("/debts") });
  const sugg = useQuery({ queryKey: ["debt-suggestions"], queryFn: () => api.get<Suggestion[]>("/debts/suggestions") });
  const [modal, setModal] = useState<DebtT | null | "new">(null);
  const [suggCollapsed, setSuggCollapsed] = useState(() => loadPanel(SUGG_PANEL, true));
  const toggleSugg = () => setSuggCollapsed(v => {
    savePanel(SUGG_PANEL, !v);
    return !v;
  });
  const link = useMutation({
    mutationFn: (s: Suggestion) => api.post(`/transactions/${s.transaction.id}/link-debt`, { debt_id: s.debt_id }),
    onSuccess: () => ["debts", "debt-suggestions", "summary", "transactions"].forEach(k => qc.invalidateQueries({ queryKey: [k] })),
  });
  const lent = (debts.data ?? []).filter(d => d.direction === "lent");
  const borrowed = (debts.data ?? []).filter(d => d.direction === "borrowed");
  return (
    <div>
      {/* Заголовок и паддинг общие для раздела «Финансы» — рисует Finance.tsx.
          Кнопка «+ Долг» остаётся, только заголовок «Долги» убран.
          Выравнивание по левому краю — та же причина, что в Investments.tsx:
          справа-выровненная зелёная пилюля путалась с активной вкладкой. */}
      <div className="mb-4 flex items-center justify-start md:max-w-xl">
        <button onClick={() => setModal("new")} className="rounded-lg bg-accent-dim px-3 py-1.5 text-sm font-semibold text-accent">+ Долг</button>
      </div>
      {(sugg.data ?? []).length > 0 && (
        <div className="mb-5 max-w-xl rounded-xl border border-accent/30 bg-accent-dim/40 p-3">
          <button onClick={toggleSugg} aria-expanded={!suggCollapsed}
            className="flex w-full items-center gap-1.5 text-xs uppercase tracking-wider text-accent">
            <span className={`transition-transform ${suggCollapsed ? "" : "rotate-90"}`}>›</span>
            Возможные возвраты · {sugg.data!.length}
          </button>
          {!suggCollapsed && <div className="mt-2">
            {sugg.data!.map(s => (
              <div key={s.transaction.id} className="flex items-center justify-between py-1 text-sm">
                <span>{s.transaction.merchant} <span className="text-dim">· {formatMinor(s.transaction.amount_minor, s.transaction.currency)}</span></span>
                <button onClick={() => link.mutate(s)} disabled={link.isPending}
                  className="rounded-md border border-accent/40 px-2 py-0.5 text-xs text-accent">возврат от {s.counterparty}?</button>
              </div>
            ))}
          </div>}
        </div>
      )}
      <div className="grid gap-5 md:max-w-3xl md:grid-cols-2">
        <section><h2 className="mb-2 text-xs uppercase tracking-wider text-dim">Мне должны</h2>
          <div className="flex flex-col gap-2">{lent.map(d => <DebtCard key={d.id} d={d} onClick={() => setModal(d)} />)}
            {lent.length === 0 && <p className="text-sm text-dim">пусто</p>}</div></section>
        <section><h2 className="mb-2 text-xs uppercase tracking-wider text-dim">Я должен</h2>
          <div className="flex flex-col gap-2">{borrowed.map(d => <DebtCard key={d.id} d={d} onClick={() => setModal(d)} />)}
            {borrowed.length === 0 && <p className="text-sm text-dim">пусто</p>}</div></section>
      </div>
      {modal && <DebtModal debt={modal === "new" ? null : modal} onClose={() => setModal(null)} />}
    </div>
  );
}
