import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type TaskT } from "../api/client";
import { AppIcon } from "../components/AppIcon";
import { errText } from "../lib/errText";

// Свой короткий список: в lib/dates.ts месяцы в родительном падеже и для другого формата.
const MONTHS_SHORT = ["янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"];

// Локальный день, а не toISOString(): UTC-сдвиг иначе даёт «завтра» вечером.
function localDay(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function dueLabel(due: string): string {
  const now = new Date();
  if (due === localDay(now)) return "сегодня";
  const tomorrow = new Date(now);
  tomorrow.setDate(tomorrow.getDate() + 1);
  if (due === localDay(tomorrow)) return "завтра";
  return `${Number(due.slice(8, 10))} ${MONTHS_SHORT[Number(due.slice(5, 7)) - 1] ?? ""}`;
}

const FIELD = "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60 disabled:opacity-50";

function TaskRow({ t, onToggle, onOpen }: { t: TaskT; onToggle: () => void; onOpen: () => void }) {
  return (
    <div className="flex items-center gap-1 rounded-xl border border-line bg-srf pr-3">
      <button onClick={onToggle} aria-label={t.done ? "Снять отметку" : "Выполнено"}
        className="flex h-11 w-11 shrink-0 items-center justify-center">
        <span className={`flex size-5 items-center justify-center rounded-md border ${t.done ? "border-accent/40 bg-accent-dim" : "border-line"}`}>
          {t.done && <AppIcon name="check" className="size-3.5 text-accent" />}
        </span>
      </button>
      <button onClick={onOpen} className="flex min-h-11 flex-1 items-center gap-2 py-2 text-left text-sm">
        <span className={`min-w-0 flex-1 ${t.done ? "line-through text-dim" : ""}`}>{t.title}</span>
        {t.due_date && (
          <span className={`shrink-0 text-xs ${t.overdue ? "text-neg" : "text-dim"}`}>
            {dueLabel(t.due_date)}
          </span>
        )}
      </button>
    </div>
  );
}

function TaskModal({ task, onClose }: { task: TaskT; onClose: () => void }) {
  const qc = useQueryClient();
  const [title, setTitle] = useState(task.title);
  const [dueDate, setDueDate] = useState(task.due_date ?? "");
  const [note, setNote] = useState(task.note);
  const [err, setErr] = useState("");

  const done = () => {
    qc.invalidateQueries({ queryKey: ["tasks"] });
    onClose();
  };
  const save = useMutation({
    mutationFn: () => api.patch(`/tasks/${task.id}`, { title, due_date: dueDate || null, note }),
    onSuccess: done, onError: (e: Error) => setErr(errText(e.message)),
  });
  const del = useMutation({
    mutationFn: () => api.del(`/tasks/${task.id}`),
    onSuccess: done, onError: (e: Error) => setErr(errText(e.message)),
  });

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 md:items-center" onClick={onClose}>
      <div className="w-full max-w-md rounded-t-2xl border border-line bg-srf-over p-4 pb-[max(1rem,env(safe-area-inset-bottom))] max-h-[90dvh] overflow-y-auto md:rounded-2xl" onClick={e => e.stopPropagation()}>
        <h2 className="mb-3 text-base font-semibold">Задача</h2>
        <div className="flex flex-col gap-2.5">
          <label className="text-xs text-dim">
            Название
            <input className={`${FIELD} mt-1 text-ink`} value={title} onChange={e => setTitle(e.target.value)} />
          </label>
          <label className="text-xs text-dim">
            Срок (пусто — бессрочно)
            <input className={`${FIELD} mt-1 text-ink`} type="date" value={dueDate} onChange={e => setDueDate(e.target.value)} />
          </label>
          <label className="text-xs text-dim">
            Заметка
            <textarea className={`${FIELD} mt-1 min-h-20 text-ink`} value={note} onChange={e => setNote(e.target.value)} />
          </label>
          {err && <div className="text-sm text-neg">{err}</div>}
          <div className="mt-1 flex gap-2">
            <button className="rounded-lg border border-neg/40 px-3 py-2 text-sm text-neg" disabled={del.isPending}
              onClick={() => { if (confirm("Удалить задачу?")) del.mutate(); }}>Удалить</button>
            <button className="ml-auto rounded-lg border border-line px-3 py-2 text-sm text-dim" onClick={onClose}>Отмена</button>
            <button className="rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
              disabled={!title.trim() || save.isPending} onClick={() => save.mutate()}>Сохранить</button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function Tasks() {
  const qc = useQueryClient();
  const tasks = useQuery({ queryKey: ["tasks"], queryFn: () => api.get<TaskT[]>("/tasks") });
  const [modal, setModal] = useState<TaskT | null>(null);
  const [title, setTitle] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [err, setErr] = useState("");

  const add = useMutation({
    mutationFn: () => api.post("/tasks", { title: title.trim(), due_date: dueDate || null, note: "" }),
    onSuccess: () => {
      setTitle(""); setDueDate(""); setErr("");
      qc.invalidateQueries({ queryKey: ["tasks"] });
    },
    onError: (e: Error) => setErr(errText(e.message)),
  });
  const toggle = useMutation({
    mutationFn: (t: TaskT) => api.patch(`/tasks/${t.id}`, { done: !t.done }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tasks"] }),
    onError: (e: Error) => setErr(errText(e.message)),
  });

  const canAdd = !!title.trim() && !add.isPending;
  const open = (tasks.data ?? []).filter(t => !t.done);
  const closed = (tasks.data ?? []).filter(t => t.done);

  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-4 text-lg font-semibold">Задачи</h1>

      <div className="mb-5 flex flex-wrap gap-2 md:max-w-xl">
        <input className={`${FIELD} min-w-36 flex-1`} placeholder="Новая задача" value={title}
          onChange={e => setTitle(e.target.value)}
          onKeyDown={e => { if (e.key === "Enter" && canAdd) add.mutate(); }} />
        {/* Класс литералом, без FIELD: его w-full перебивает w-36 и строка разъезжается. */}
        <input className="w-36 shrink-0 rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60"
          type="date" value={dueDate} onChange={e => setDueDate(e.target.value)} />
        <button onClick={() => add.mutate()} disabled={!canAdd} aria-label="Добавить задачу"
          className="h-11 w-11 shrink-0 rounded-lg bg-accent-dim text-lg font-semibold text-accent disabled:opacity-40">+</button>
      </div>
      {err && <div className="mb-3 text-sm text-neg">{err}</div>}

      <div className="flex flex-col gap-5 md:max-w-xl">
        <section>
          <h2 className="mb-2 text-xs uppercase tracking-wider text-dim">Открытые</h2>
          <div className="flex flex-col gap-2">
            {open.map(t => <TaskRow key={t.id} t={t} onToggle={() => toggle.mutate(t)} onOpen={() => setModal(t)} />)}
            {open.length === 0 && <p className="text-sm text-dim">пусто</p>}
          </div>
        </section>
        {closed.length > 0 && (
          <section>
            <h2 className="mb-2 text-xs uppercase tracking-wider text-dim">Выполненные</h2>
            <div className="flex flex-col gap-2">
              {closed.map(t => <TaskRow key={t.id} t={t} onToggle={() => toggle.mutate(t)} onOpen={() => setModal(t)} />)}
            </div>
          </section>
        )}
      </div>

      {modal && <TaskModal task={modal} onClose={() => setModal(null)} />}
    </div>
  );
}
