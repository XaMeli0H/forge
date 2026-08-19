import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type NoteT } from "../api/client";
import { errText } from "../lib/errText";

const MONTHS = ["янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"];

// Сравниваем по локальной календарной дате, а не по разнице в миллисекундах:
// заметка в 23:59 вчера отличается от 00:01 сегодня меньше чем на сутки.
function formatNoteDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const now = new Date();
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diffDays = Math.round((day(now) - day(d)) / 864e5);
  if (diffDays === 0) return "сегодня";
  if (diffDays === 1) return "вчера";
  const base = `${d.getDate()} ${MONTHS[d.getMonth()]}`;
  return d.getFullYear() === now.getFullYear() ? base : `${base} ${d.getFullYear()}`;
}

function NoteCard({ n, onClick }: { n: NoteT; onClick: () => void }) {
  return (
    <button onClick={onClick} className="flex w-full flex-col rounded-xl border border-line bg-srf px-4 py-3 text-left hover:border-accent/40">
      {n.title && <span className="text-sm font-semibold">{n.title}</span>}
      {n.body && <span className={`line-clamp-5 whitespace-pre-wrap text-sm text-ink ${n.title ? "mt-1" : ""}`}>{n.body}</span>}
      <span className="mt-2 text-xs text-dim">{formatNoteDate(n.updated_at)}</span>
    </button>
  );
}

function NoteModal({ note, onClose }: { note: NoteT | null; onClose: () => void }) {
  const qc = useQueryClient();
  const [title, setTitle] = useState(note?.title ?? "");
  const [body, setBody] = useState(note?.body ?? "");
  const [err, setErr] = useState("");

  const done = () => {
    qc.invalidateQueries({ queryKey: ["notes"] });
    onClose();
  };
  const save = useMutation({
    mutationFn: () => note
      ? api.patch(`/notes/${note.id}`, { title, body })
      : api.post("/notes", { title, body }),
    onSuccess: done, onError: (e: Error) => setErr(errText(e.message)),
  });
  const del = useMutation({
    mutationFn: () => api.del(`/notes/${note!.id}`),
    onSuccess: done, onError: (e: Error) => setErr(errText(e.message)),
  });

  const field = "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60 disabled:opacity-50";
  const empty = !title.trim() && !body.trim();
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 md:items-center" onClick={onClose}>
      <div className="w-full max-w-md rounded-t-2xl border border-line bg-srf-over p-4 pb-[max(1rem,env(safe-area-inset-bottom))] max-h-[90dvh] overflow-y-auto md:rounded-2xl" onClick={e => e.stopPropagation()}>
        <h2 className="mb-3 text-base font-semibold">{note ? "Заметка" : "Новая заметка"}</h2>
        <div className="flex flex-col gap-2.5">
          <input className={field} placeholder="Заголовок" value={title} onChange={e => setTitle(e.target.value)} />
          <textarea className={`${field} resize-y`} rows={8} placeholder="Текст" value={body} onChange={e => setBody(e.target.value)} />
          {err && <div className="text-sm text-neg">{err}</div>}
          <div className="mt-1 flex gap-2">
            {note && (
              <button className="rounded-lg border border-neg/40 px-3 py-2 text-sm text-neg" disabled={del.isPending}
                onClick={() => { if (confirm("Удалить заметку?")) del.mutate(); }}>Удалить</button>
            )}
            <button className="ml-auto rounded-lg border border-line px-3 py-2 text-sm text-dim" onClick={onClose}>Отмена</button>
            <button className="rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
              disabled={empty || save.isPending} onClick={() => save.mutate()}>Сохранить</button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function Notes() {
  const notes = useQuery({ queryKey: ["notes"], queryFn: () => api.get<NoteT[]>("/notes") });
  const [modal, setModal] = useState<NoteT | null | "new">(null);
  const items = notes.data ?? [];
  return (
    <div className="p-4 md:p-6">
      <div className="mb-4 flex items-center justify-between md:max-w-xl">
        <h1 className="text-lg font-semibold">Заметки</h1>
        <button onClick={() => setModal("new")} className="rounded-lg bg-accent-dim px-3 py-1.5 text-sm font-semibold text-accent">+ Заметка</button>
      </div>
      <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
        {items.map(n => <NoteCard key={n.id} n={n} onClick={() => setModal(n)} />)}
      </div>
      {items.length === 0 && <p className="text-sm text-dim">пусто</p>}
      {modal && <NoteModal note={modal === "new" ? null : modal} onClose={() => setModal(null)} />}
    </div>
  );
}
