import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type GoalT, type PocketT } from "../api/client";
import { formatMinor, parseAmountInput } from "../lib/money";

function plural(n: number): string {
  const t = n % 100;
  if (t >= 11 && t <= 14) return "дней";
  const o = n % 10;
  if (o === 1) return "день";
  if (o >= 2 && o <= 4) return "дня";
  return "дней";
}

function dueText(days: number | null): string {
  if (days === null) return "без срока";
  if (days < 0) return "просрочена";
  if (days === 0) return "сегодня";
  return `через ${days} ${plural(days)}`;
}

function GoalCard({ g, onClick }: { g: GoalT; onClick: () => void }) {
  const overdue = g.status !== "done" && g.days_left !== null && g.days_left < 0;
  const statusText = <span className={overdue ? "text-neg" : ""}>{g.status === "done" ? "выполнена" : dueText(g.days_left)}</span>;
  return (
    <button onClick={onClick} className={`flex w-full flex-col rounded-xl border bg-srf px-4 py-3 text-left hover:border-accent/40 ${overdue ? "border-neg/50" : "border-line"} ${g.status === "done" ? "opacity-50" : ""}`}>
      <span className="flex justify-between gap-2 text-sm">
        <span className="font-medium">{g.title}</span>
        {g.target_minor !== null && (
          <span className="shrink-0 font-semibold">{formatMinor(g.saved_minor, g.currency).replace("+", "")} <span className="font-normal text-dim">из {formatMinor(g.target_minor, g.currency).replace("+", "")}</span></span>
        )}
      </span>
      {g.pct !== null ? (
        <>
          <span className="mt-1.5 h-1 overflow-hidden rounded bg-srf2"><span className="block h-full bg-accent/70" style={{ width: `${g.pct}%` }} /></span>
          <span className="mt-1 text-xs text-dim">
            {g.pct}% · осталось {formatMinor(g.remaining_minor ?? 0, g.currency).replace("+", "")} · {statusText}
          </span>
        </>
      ) : (
        // Цель без денежного таргета не меряется процентом — вместо полосы
        // показываем шаг недели (а если его ещё не завели, то видение года).
        <span className="mt-1 text-xs text-dim">{g.week_target || g.year_vision} · {statusText}</span>
      )}
      {g.pocket_name && <span className="mt-0.5 text-xs text-dim">копилка {g.pocket_name}</span>}
    </button>
  );
}

function GoalModal({ goal, onClose }: { goal: GoalT | null; onClose: () => void }) {
  const qc = useQueryClient();
  const pockets = useQuery({ queryKey: ["pockets"], queryFn: () => api.get<PocketT[]>("/pockets") });
  const [title, setTitle] = useState(goal?.title ?? "");
  const [yearVision, setYearVision] = useState(goal?.year_vision ?? "");
  const [amount, setAmount] = useState(
    goal && goal.target_minor !== null ? String(goal.target_minor / 100).replace(".", ",") : "");
  const [currency, setCurrency] = useState(goal?.currency ?? "EUR");
  const [pocketId, setPocketId] = useState(goal?.pocket_id ?? "");
  // Ручное «накоплено» имеет смысл только без копилки — с копилкой прогресс считает бэкенд.
  const [saved, setSaved] = useState(goal && !goal.pocket_id ? String(goal.saved_minor / 100).replace(".", ",") : "");
  const [dueDate, setDueDate] = useState(goal?.due_date ?? "");
  const [note, setNote] = useState(goal?.note ?? "");
  const [err, setErr] = useState("");

  const pocketOptions = (pockets.data ?? []).filter(p => p.name !== "Не распределено");

  const done = () => {
    qc.invalidateQueries({ queryKey: ["goals"] });
    qc.invalidateQueries({ queryKey: ["summary"] });
    onClose();
  };
  const save = useMutation({
    mutationFn: async () => {
      const base = {
        title, year_vision: yearVision.trim(), target_minor: parseAmountInput(amount),
        due_date: dueDate || null, pocket_id: pocketId || null, note,
      };
      // saved_minor шлём только без копилки: иначе перезатрём поле, которое всё равно не показывается
      // (и не станем парсить оставшийся в стейте текст скрытого поля).
      const body = pocketId ? base : { ...base, saved_minor: saved.trim() ? parseAmountInput(saved) : 0 };
      return goal ? api.patch(`/goals/${goal.id}`, body) : api.post("/goals", { ...body, currency });
    },
    onSuccess: done, onError: (e: Error) => setErr(e.message),
  });
  const finish = useMutation({
    mutationFn: () => api.post(`/goals/${goal!.id}/done`),
    onSuccess: done, onError: (e: Error) => setErr(e.message),
  });
  const del = useMutation({
    mutationFn: () => api.del(`/goals/${goal!.id}`),
    onSuccess: done, onError: (e: Error) => setErr(e.message),
  });

  const field = "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60 disabled:opacity-50";
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 md:items-center" onClick={onClose}>
      <div className="w-full max-w-md rounded-t-2xl border border-line bg-srf-over p-4 pb-[max(1rem,env(safe-area-inset-bottom))] max-h-[90dvh] overflow-y-auto md:rounded-2xl" onClick={e => e.stopPropagation()}>
        <h2 className="mb-3 text-base font-semibold">{goal ? "Цель" : "Новая цель"}</h2>
        <div className="flex flex-col gap-2.5">
          <input className={field} placeholder="Название" value={title} onChange={e => setTitle(e.target.value)} />
          {/* Каскад «год → квартал → неделя» целиком — задача следующего экрана;
              здесь только обязательное видение года, без которого API отклоняет создание. */}
          <input className={field} placeholder="Видение года, напр. полгода расходов на счету"
            value={yearVision} onChange={e => setYearVision(e.target.value)} />
          <div className="flex gap-2">
            <input className={`${field} flex-1 min-w-0`} placeholder="Сумма цели, напр. 1000,00" value={amount}
              onChange={e => setAmount(e.target.value)} inputMode="decimal" />
            <select className="w-24 shrink-0 rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60 disabled:opacity-50"
              value={currency} onChange={e => setCurrency(e.target.value)} disabled={!!goal}>
              <option value="EUR">EUR</option>
              <option value="UAH">UAH</option>
            </select>
          </div>
          <select className={field} value={pocketId} onChange={e => setPocketId(e.target.value)}>
            <option value="">— без копилки —</option>
            {pocketOptions.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
          {pocketId ? (
            <div className="-mt-1.5 text-xs text-dim">прогресс считается по балансу копилки</div>
          ) : (
            <input className={field} placeholder="Накоплено, напр. 250,00" value={saved}
              onChange={e => setSaved(e.target.value)} inputMode="decimal" />
          )}
          <label className="text-xs text-dim">
            Срок (пусто — бессрочно)
            <input className={`${field} mt-1`} type="date" value={dueDate} onChange={e => setDueDate(e.target.value)} />
          </label>
          <input className={field} placeholder="Заметка" value={note} onChange={e => setNote(e.target.value)} />
          {err && <div className="text-sm text-neg">{err}</div>}
          <div className="mt-1 flex flex-wrap gap-2">
            {goal && goal.status !== "done" && (
              <button className="rounded-lg border border-accent/40 px-3 py-2 text-sm text-accent" disabled={finish.isPending}
                onClick={() => finish.mutate()}>Выполнена</button>
            )}
            {goal && (
              <button className="rounded-lg border border-neg/40 px-3 py-2 text-sm text-neg" disabled={del.isPending}
                onClick={() => { if (confirm("Удалить цель? Копилка и её деньги останутся.")) del.mutate(); }}>Удалить</button>
            )}
            <button className="ml-auto rounded-lg border border-line px-3 py-2 text-sm text-dim" onClick={onClose}>Отмена</button>
            <button className="rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
              disabled={!title.trim() || !yearVision.trim() || !amount || save.isPending}
              onClick={() => save.mutate()}>Сохранить</button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function Goals() {
  const goals = useQuery({ queryKey: ["goals"], queryFn: () => api.get<GoalT[]>("/goals") });
  const [modal, setModal] = useState<GoalT | null | "new">(null);
  const items = goals.data ?? [];
  return (
    <div className="p-4 md:p-6">
      <div className="mb-4 flex items-center justify-between md:max-w-xl">
        <h1 className="text-lg font-semibold">Цели</h1>
        <button onClick={() => setModal("new")} className="rounded-lg bg-accent-dim px-3 py-1.5 text-sm font-semibold text-accent">+ Цель</button>
      </div>
      <div className="flex flex-col gap-2 md:max-w-xl">
        {items.map(g => <GoalCard key={g.id} g={g} onClick={() => setModal(g)} />)}
        {items.length === 0 && <p className="text-sm text-dim">пусто</p>}
      </div>
      {modal && <GoalModal goal={modal === "new" ? null : modal} onClose={() => setModal(null)} />}
    </div>
  );
}
