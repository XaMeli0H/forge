import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type AccountT, type CategoryT, type Tx } from "../api/client";
import { groupByDay } from "../lib/dates";
import { formatMinor } from "../lib/money";
import { currentMonth } from "../lib/monthNav";
import TransactionRow from "../components/TransactionRow";
import TxModal from "../components/TxModal";
import MonthYearPicker from "../components/MonthYearPicker";

export default function Transactions() {
  const [ym, setYm] = useState(() => currentMonth(new Date()));
  const [modal, setModal] = useState<Tx | null | "new">(null);

  const txs = useQuery({
    queryKey: ["transactions", ym],
    queryFn: () => api.get<Tx[]>(`/transactions?month=${ym}`),
  });
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api.get<AccountT[]>("/accounts") });
  const cats = useQuery({ queryKey: ["categories"], queryFn: () => api.get<CategoryT[]>("/categories") });
  const catMap = useMemo(() => new Map((cats.data ?? []).map(c => [c.id, c])), [cats.data]);
  const groups = useMemo(() => groupByDay(txs.data ?? []), [txs.data]);

  return (
    <div>
      <header className="flex items-center gap-3 border-b border-line px-4 py-3 md:px-6">
        <h1 className="text-base font-semibold">Операции</h1>
        <MonthYearPicker value={ym} onChange={setYm} />
        <button onClick={() => setModal("new")}
          className="ml-auto rounded-lg bg-accent-dim px-3 py-1.5 text-sm font-semibold text-accent">+ Добавить</button>
      </header>

      {groups.map(g => (
        <section key={g.day}>
          <div className="flex justify-between px-4 pt-3 pb-1 text-[11px] uppercase tracking-wider text-dim md:px-6">
            <span>{g.label}</span>
            <span>{formatMinor(g.items.filter(t => t.kind === "regular").reduce((s, t) => s + t.amount_base_minor, 0), "EUR")}</span>
          </div>
          {g.items.map(t => (
            <TransactionRow key={t.id} tx={t} cats={catMap} onClick={() => setModal(t)} />
          ))}
        </section>
      ))}
      {txs.data?.length === 0 && (
        <p className="p-6 text-sm text-dim">Пока пусто. Добавь операцию или импортируй выписку C24.</p>
      )}

      {modal && (
        <TxModal tx={modal === "new" ? null : modal} accounts={accounts.data ?? []}
          cats={cats.data ?? []} onClose={() => setModal(null)}
          restricted={modal !== "new" && modal.kind !== "regular"} />
      )}
    </div>
  );
}
