import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type AccountT, type CategoryT, type Tx } from "../api/client";
import { parseAmountInput } from "../lib/money";

export default function TxModal({ tx, accounts, cats, onClose, restricted }: {
  tx: Tx | null; accounts: AccountT[]; cats: CategoryT[]; onClose: () => void; restricted?: boolean;
}) {
  const qc = useQueryClient();
  const [accountId, setAccountId] = useState(tx?.account_id ?? accounts[0]?.id ?? "");
  const [amount, setAmount] = useState(tx ? String(Math.abs(tx.amount_minor) / 100).replace(".", ",") : "");
  const [isExpense, setExpense] = useState(tx ? tx.amount_minor < 0 : true);
  const [date, setDate] = useState((tx?.occurred_at ?? new Date().toISOString()).slice(0, 10));
  const [merchant, setMerchant] = useState(tx?.merchant ?? "");
  const [categoryId, setCategoryId] = useState(tx?.category_id ?? "");
  const [err, setErr] = useState("");

  const done = () => {
    qc.invalidateQueries({ queryKey: ["transactions"] });
    qc.invalidateQueries({ queryKey: ["summary"] });
    onClose();
  };
  const save = useMutation({
    mutationFn: async () => {
      if (restricted) {
        // Переводы и долговые операции правятся только своим сценарием — бэкенд
        // разрешает менять лишь category_id/note, остальное отклонит 400.
        return api.patch(`/transactions/${tx!.id}`, { category_id: categoryId || null });
      }
      const minor = parseAmountInput(amount) * (isExpense ? -1 : 1);
      const body = {
        account_id: accountId, amount_minor: minor,
        occurred_at: `${date}T12:00:00Z`, merchant, category_id: categoryId || null,
      };
      return tx ? api.patch(`/transactions/${tx.id}`, body) : api.post("/transactions", body);
    },
    onSuccess: done,
    onError: (e: Error) => setErr(e.message),
  });
  const del = useMutation({
    mutationFn: () => api.del(`/transactions/${tx!.id}`),
    onSuccess: done,
    onError: (e: Error) => setErr(e.message),
  });

  const field = "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60 disabled:opacity-50";
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 md:items-center" onClick={onClose}>
      <div className="w-full max-w-md rounded-t-2xl border border-line bg-srf-over p-4 pb-[max(1rem,env(safe-area-inset-bottom))] max-h-[90dvh] overflow-y-auto md:rounded-2xl" onClick={e => e.stopPropagation()}>
        <h2 className="mb-3 text-base font-semibold">{tx ? "Операция" : "Новая операция"}</h2>
        {restricted && <p className="mb-2 text-xs text-dim">Перевод/долговая операция — доступна только категория.</p>}
        <div className="flex flex-col gap-2.5">
          <div className="flex gap-2">
            <button disabled={restricted} className={`flex-1 rounded-lg border px-3 py-1.5 text-sm disabled:opacity-50 ${isExpense ? "border-neg/50 text-neg" : "border-line text-dim"}`} onClick={() => setExpense(true)}>Расход</button>
            <button disabled={restricted} className={`flex-1 rounded-lg border px-3 py-1.5 text-sm disabled:opacity-50 ${!isExpense ? "border-accent/60 text-accent" : "border-line text-dim"}`} onClick={() => setExpense(false)}>Доход</button>
          </div>
          <input className={field} placeholder="Сумма, напр. 34,90" value={amount} onChange={e => setAmount(e.target.value)} inputMode="decimal" disabled={restricted} />
          <select className={field} value={accountId} onChange={e => setAccountId(e.target.value)} disabled={restricted}>
            {accounts.map(a => <option key={a.id} value={a.id}>{a.name} · {a.currency}</option>)}
          </select>
          <input className={field} type="date" value={date} onChange={e => setDate(e.target.value)} disabled={restricted} />
          <input className={field} placeholder="Контрагент" value={merchant} onChange={e => setMerchant(e.target.value)} disabled={restricted} />
          <select className={field} value={categoryId} onChange={e => setCategoryId(e.target.value)}>
            <option value="">Без категории</option>
            {cats.map(c => <option key={c.id} value={c.id}>{c.icon} {c.name}</option>)}
          </select>
          {err && <div className="text-sm text-neg">{err}</div>}
          <div className="mt-1 flex gap-2">
            {tx && <button className="rounded-lg border border-neg/40 px-3 py-2 text-sm text-neg" onClick={() => del.mutate()}>Удалить</button>}
            <button className="ml-auto rounded-lg border border-line px-3 py-2 text-sm text-dim" onClick={onClose}>Отмена</button>
            <button className="rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent" onClick={() => save.mutate()}>Сохранить</button>
          </div>
        </div>
      </div>
    </div>
  );
}
