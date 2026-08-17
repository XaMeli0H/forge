import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type AccountT, type CategoryT, type DebtT, type Tx } from "../api/client";
import { groupByDay } from "../lib/dates";
import { formatMinor } from "../lib/money";
import { currentMonth } from "../lib/monthNav";
import TransactionRow from "../components/TransactionRow";
import TxModal from "../components/TxModal";
import MonthYearPicker from "../components/MonthYearPicker";
import { AppIcon } from "../components/AppIcon";

export default function Transactions() {
  const [ym, setYm] = useState(() => currentMonth(new Date()));
  const [modal, setModal] = useState<Tx | null | "new">(null);

  const txs = useQuery({
    queryKey: ["transactions", ym],
    queryFn: () => api.get<Tx[]>(`/transactions?month=${ym}`),
  });
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api.get<AccountT[]>("/accounts") });
  const cats = useQuery({ queryKey: ["categories"], queryFn: () => api.get<CategoryT[]>("/categories") });
  const debts = useQuery({ queryKey: ["debts"], queryFn: () => api.get<DebtT[]>("/debts") });
  const catMap = useMemo(() => new Map((cats.data ?? []).map(c => [c.id, c])), [cats.data]);
  const groups = useMemo(() => groupByDay(txs.data ?? []), [txs.data]);

  return (
    // Компенсируем только горизонтальный и нижний паддинг обёртки Finance.tsx
    // (-mx-4 -mb-4 / md:-mx-6 md:-mb-6), чтобы шапка и разделители операций
    // остались во всю ширину, как было задумано — заголовок «Операции» здесь
    // больше не нужен, он есть в Finance.tsx. Верхний отступ НЕ трогаем:
    // всесторонний -m-4/-m-6 схлопывался с mb-4 у <nav> вкладок и оставлял
    // всего 4px зазора вместо 24px, как на остальных вкладках.
    <div className="-mx-4 -mb-4 md:-mx-6 md:-mb-6">
      <header className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3 md:px-6">
        <button onClick={() => setModal("new")}
          className="order-2 ml-auto rounded-lg bg-accent-dim px-3 py-1.5 text-sm font-semibold text-accent md:order-3">+ Добавить</button>
        <div className="order-3 w-full md:order-2 md:w-auto"><MonthYearPicker value={ym} onChange={setYm} /></div>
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
      {txs.data && txs.data.length === 0 && (
        <div className="flex flex-col items-center gap-2 px-6 py-16 text-center text-dim">
          <AppIcon name="transfer" className="size-8 opacity-40" />
          <p className="text-sm">Нет операций за этот период.</p>
          <p className="text-xs opacity-70">Добавь операцию или импортируй выписку C24.</p>
        </div>
      )}

      {modal && (
        <TxModal tx={modal === "new" ? null : modal} accounts={accounts.data ?? []}
          cats={cats.data ?? []} recent={txs.data ?? []}
          debts={(debts.data ?? []).filter(d => d.status === "open")}
          onClose={() => setModal(null)}
          restricted={modal !== "new" && modal.kind !== "regular"} />
      )}
    </div>
  );
}
