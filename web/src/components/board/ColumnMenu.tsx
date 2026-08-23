import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type ColumnT } from "../../api/client";
import { errText } from "../../lib/errText";
import { useEscape } from "../../lib/useEscape";

// Настройки колонки. Флаг «карточки здесь выполнены» — это и есть признак
// готовности: отдельной галочки на карточке нет, иначе положение на доске и
// «сделано» разъехались бы.

const FIELD =
  "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60";

const COLORS = ["", "#58e0c8", "#7aa2f7", "#e0af68", "#f7768e", "#9ece6a"];

export default function ColumnMenu({ column, boardId, onClose }: {
  column: ColumnT; boardId: string; onClose: () => void;
}) {
  useEscape(onClose);
  const qc = useQueryClient();
  const [name, setName] = useState(column.name);
  const [color, setColor] = useState(column.color);
  const [isDone, setIsDone] = useState(column.is_done);
  const [limit, setLimit] = useState(column.wip_limit === null ? "" : String(column.wip_limit));
  const [err, setErr] = useState("");

  const refresh = () => qc.invalidateQueries({ queryKey: ["board", boardId] });
  const fail = (e: Error) => setErr(errText(e.message));

  const save = useMutation({
    mutationFn: () => api.patch(`/columns/${column.id}`, {
      name: name.trim(), color, is_done: isDone,
      wip_limit: limit.trim() ? Number(limit) : null,
    }),
    onSuccess: () => { refresh(); onClose(); }, onError: fail,
  });
  const archive = useMutation({
    mutationFn: () => api.patch(`/columns/${column.id}`, { archived: true }),
    onSuccess: () => { refresh(); onClose(); }, onError: fail,
  });
  const remove = useMutation({
    mutationFn: () => api.del(`/columns/${column.id}`),
    onSuccess: () => { refresh(); onClose(); }, onError: fail,
  });

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 md:items-center"
      onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}
        className="w-full max-w-md rounded-t-2xl border border-line bg-srf-over p-4 pb-[max(1rem,env(safe-area-inset-bottom))] md:rounded-2xl">
        <h2 className="mb-3 text-base font-semibold">Колонка</h2>
        <div className="flex flex-col gap-2.5">
          <input className={FIELD} value={name} onChange={(e) => setName(e.target.value)}
            placeholder="Название" />

          <div className="flex items-center gap-2">
            <span className="text-xs text-dim">Цвет</span>
            {COLORS.map((c) => (
              <button key={c || "none"} aria-label={c ? `Цвет ${c}` : "Без цвета"}
                onClick={() => setColor(c)}
                className={`size-6 rounded-full border ${color === c ? "border-accent" : "border-line"}`}
                style={{ background: c || "transparent" }} />
            ))}
          </div>

          <label className="flex items-center justify-between gap-2 text-sm">
            <span>Карточки здесь выполнены</span>
            <div className="flex shrink-0 overflow-hidden rounded-lg border border-line text-xs">
              <button className={`px-2 py-1 ${isDone ? "bg-accent-dim text-accent" : "text-dim"}`}
                onClick={() => setIsDone(true)}>да</button>
              <button className={`px-2 py-1 ${!isDone ? "bg-srf2 text-ink" : "text-dim"}`}
                onClick={() => setIsDone(false)}>нет</button>
            </div>
          </label>

          <label className="text-xs text-dim">
            Лимит карточек (пусто — без лимита)
            <input className={`${FIELD} mt-1`} value={limit} inputMode="numeric"
              onChange={(e) => setLimit(e.target.value.replace(/\D/g, ""))} placeholder="напр. 5" />
            <span className="mt-1 block">превышение только подсвечивается, переносить не мешает</span>
          </label>

          {err && <div className="text-sm text-neg">{err}</div>}
          <div className="mt-1 flex flex-wrap gap-2">
            <button className="rounded-lg border border-line px-3 py-2 text-sm text-dim"
              disabled={archive.isPending} onClick={() => archive.mutate()}>В архив</button>
            <button className="rounded-lg border border-neg/40 px-3 py-2 text-sm text-neg"
              disabled={remove.isPending}
              onClick={() => {
                if (confirm(`Удалить колонку «${column.name}» вместе с карточками?`)) remove.mutate();
              }}>Удалить</button>
            <button className="ml-auto rounded-lg border border-line px-3 py-2 text-sm text-dim"
              onClick={onClose}>Отмена</button>
            <button disabled={!name.trim() || save.isPending}
              className="rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
              onClick={() => save.mutate()}>Сохранить</button>
          </div>
        </div>
      </div>
    </div>
  );
}
