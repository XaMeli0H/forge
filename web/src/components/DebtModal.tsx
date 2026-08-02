import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type DebtT } from "../api/client";
import { parseAmountInput } from "../lib/money";

function todayLocal(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export default function DebtModal({ debt, onClose }: {
  debt: DebtT | null; onClose: () => void;
}) {
  const qc = useQueryClient();
  const [direction, setDirection] = useState(debt?.direction ?? "lent");
  const [counterparty, setCounterparty] = useState(debt?.counterparty ?? "");
  const [amount, setAmount] = useState(debt ? String(debt.amount_minor / 100).replace(".", ",") : "");
  const [currency, setCurrency] = useState(debt?.currency ?? "EUR");
  const [issuedAt, setIssuedAt] = useState(debt?.issued_at ?? todayLocal());
  const [dueDate, setDueDate] = useState(debt?.due_date ?? "");
  const [note, setNote] = useState(debt?.note ?? "");
  const [err, setErr] = useState("");

  const done = () => {
    qc.invalidateQueries({ queryKey: ["debts"] });
    qc.invalidateQueries({ queryKey: ["summary"] });
    onClose();
  };
  const save = useMutation({
    mutationFn: async () => {
      if (debt) {
        return api.patch(`/debts/${debt.id}`, {
          counterparty, due_date: dueDate || null, note,
        });
      }
      return api.post("/debts", {
        direction, counterparty, amount_minor: parseAmountInput(amount), currency,
        issued_at: issuedAt, due_date: dueDate || null, note,
      });
    },
    onSuccess: done, onError: (e: Error) => setErr(e.message),
  });
  const close = useMutation({
    mutationFn: () => api.post(`/debts/${debt!.id}/close`),
    onSuccess: done, onError: (e: Error) => setErr(e.message),
  });
  const reopen = useMutation({
    mutationFn: () => api.post(`/debts/${debt!.id}/reopen`),
    onSuccess: done, onError: (e: Error) => setErr(e.message),
  });

  const field = "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60 disabled:opacity-50";
  return (
    <div className="fixed inset-0 z-20 flex items-end justify-center bg-black/50 md:items-center" onClick={onClose}>
      <div className="w-full max-w-md rounded-t-2xl border border-line bg-srf p-4 md:rounded-2xl" onClick={e => e.stopPropagation()}>
        <h2 className="mb-3 text-base font-semibold">{debt ? "Долг" : "Новый долг"}</h2>
        <div className="flex flex-col gap-2.5">
          <div className="flex gap-2">
            <button disabled={!!debt}
              className={`flex-1 rounded-lg border px-3 py-1.5 text-sm disabled:opacity-50 ${direction === "lent" ? "border-accent/60 text-accent" : "border-line text-dim"}`}
              onClick={() => setDirection("lent")}>Мне должны</button>
            <button disabled={!!debt}
              className={`flex-1 rounded-lg border px-3 py-1.5 text-sm disabled:opacity-50 ${direction === "borrowed" ? "border-neg/50 text-neg" : "border-line text-dim"}`}
              onClick={() => setDirection("borrowed")}>Я должен</button>
          </div>
          <input className={field} placeholder="Имя" value={counterparty} onChange={e => setCounterparty(e.target.value)} />
          <div className="flex gap-2">
            <input className={`${field} flex-1 min-w-0`} placeholder="Сумма, напр. 100,00" value={amount} onChange={e => setAmount(e.target.value)}
              inputMode="decimal" disabled={!!debt} />
            <select className="w-24 shrink-0 rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60 disabled:opacity-50" value={currency} onChange={e => setCurrency(e.target.value)} disabled={!!debt}>
              <option value="EUR">EUR</option>
              <option value="UAH">UAH</option>
            </select>
          </div>
          <label className="text-xs text-dim">
            Выдан
            <input className={`${field} mt-1`} type="date" value={issuedAt} onChange={e => setIssuedAt(e.target.value)} disabled={!!debt} />
          </label>
          <label className="text-xs text-dim">
            Срок (пусто — бессрочно)
            <input className={`${field} mt-1`} type="date" value={dueDate} onChange={e => setDueDate(e.target.value)} />
          </label>
          <input className={field} placeholder="Заметка" value={note} onChange={e => setNote(e.target.value)} />
          {err && <div className="text-sm text-neg">{err}</div>}
          <div className="mt-1 flex gap-2">
            {debt && debt.status === "open" && (
              <button className="rounded-lg border border-neg/40 px-3 py-2 text-sm text-neg" disabled={close.isPending}
                onClick={() => close.mutate()}>Закрыть долг</button>
            )}
            {debt && debt.status === "closed" && (
              <button className="rounded-lg border border-line px-3 py-2 text-sm text-dim" disabled={reopen.isPending}
                onClick={() => reopen.mutate()}>Переоткрыть</button>
            )}
            <button className="ml-auto rounded-lg border border-line px-3 py-2 text-sm text-dim" onClick={onClose}>Отмена</button>
            <button className="rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
              disabled={!counterparty.trim() || (!debt && !amount) || save.isPending} onClick={() => save.mutate()}>Сохранить</button>
          </div>
        </div>
      </div>
    </div>
  );
}
