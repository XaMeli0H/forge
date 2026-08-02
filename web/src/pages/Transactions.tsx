import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type AccountT, type CategoryT, type Tx } from "../api/client";
import { groupByDay } from "../lib/dates";
import { formatMinor } from "../lib/money";
import TransactionRow from "../components/TransactionRow";
import TxModal from "../components/TxModal";

function monthRange(offset: number) {
  const now = new Date();
  const first = new Date(now.getFullYear(), now.getMonth() - offset, 1);
  const y = first.getFullYear();
  const m = first.getMonth();
  const from = `${y}-${String(m + 1).padStart(2, "0")}-01`;
  const lastDay = new Date(y, m + 1, 0).getDate();
  const to = `${y}-${String(m + 1).padStart(2, "0")}-${String(lastDay).padStart(2, "0")}`;
  return { from, to, label: first.toLocaleString("ru", { month: "long" }) };
}

export default function Transactions() {
  const [offset, setOffset] = useState(0);
  const [modal, setModal] = useState<Tx | null | "new">(null);
  const { from, to } = monthRange(offset);

  const txs = useQuery({
    queryKey: ["transactions", from, to],
    queryFn: () => api.get<Tx[]>(`/transactions?from=${from}&to=${to}`),
  });
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api.get<AccountT[]>("/accounts") });
  const cats = useQuery({ queryKey: ["categories"], queryFn: () => api.get<CategoryT[]>("/categories") });
  const catMap = useMemo(() => new Map((cats.data ?? []).map(c => [c.id, c])), [cats.data]);
  const groups = useMemo(() => groupByDay(txs.data ?? []), [txs.data]);

  return (
    <div>
      <header className="flex items-center gap-3 border-b border-line px-4 py-3 md:px-6">
        <h1 className="text-base font-semibold">Операции</h1>
        <div className="flex rounded-lg border border-line bg-srf2 p-0.5 text-xs">
          {[0, 1, 2].map(o => (
            <button key={o} onClick={() => setOffset(o)}
              className={`rounded-md px-2.5 py-1 capitalize ${o === offset ? "bg-srf text-ink" : "text-dim"}`}>
              {monthRange(o).label}
            </button>
          ))}
        </div>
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
