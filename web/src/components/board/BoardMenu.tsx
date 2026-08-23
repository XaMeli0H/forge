import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api, type BoardFullT } from "../../api/client";
import { errText } from "../../lib/errText";
import { useEscape } from "../../lib/useEscape";

// Меню доски: переименовать, добавить колонку, архивировать, удалить.
// Архив — основной путь: доска с историей карточек не должна исчезать по
// случайному тапу, а вернуть её из архива можно в любой момент.

const FIELD =
  "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60";

export default function BoardMenu({ board, onClose }: { board: BoardFullT; onClose: () => void }) {
  useEscape(onClose);
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [name, setName] = useState(board.name);
  const [columnName, setColumnName] = useState("");
  const [err, setErr] = useState("");

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["board", board.id] });
    qc.invalidateQueries({ queryKey: ["boards"] });
  };
  const fail = (e: Error) => setErr(errText(e.message));

  const rename = useMutation({
    mutationFn: () => api.patch(`/boards/${board.id}`, { name: name.trim() }),
    onSuccess: () => { refresh(); onClose(); }, onError: fail,
  });
  const addColumn = useMutation({
    mutationFn: () => api.post(`/boards/${board.id}/columns`, { name: columnName.trim() }),
    onSuccess: () => { refresh(); setColumnName(""); onClose(); }, onError: fail,
  });
  const archive = useMutation({
    mutationFn: () => api.patch(`/boards/${board.id}`, { archived: true }),
    onSuccess: () => { refresh(); onClose(); navigate("/goals"); }, onError: fail,
  });
  const remove = useMutation({
    mutationFn: () => api.del(`/boards/${board.id}`),
    onSuccess: () => { refresh(); onClose(); navigate("/goals"); }, onError: fail,
  });

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 md:items-center"
      onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}
        className="w-full max-w-md rounded-t-2xl border border-line bg-srf-over p-4 pb-[max(1rem,env(safe-area-inset-bottom))] md:rounded-2xl">
        <h2 className="mb-3 text-base font-semibold">Доска</h2>
        <div className="flex flex-col gap-2.5">
          <label className="text-xs text-dim">
            Название
            <input className={`${FIELD} mt-1`} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label className="text-xs text-dim">
            Новая колонка
            <div className="mt-1 flex gap-2">
              <input className={`${FIELD} flex-1 min-w-0`} placeholder="напр. Ревью" value={columnName}
                onChange={(e) => setColumnName(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && columnName.trim()) addColumn.mutate(); }} />
              <button disabled={!columnName.trim() || addColumn.isPending}
                className="shrink-0 rounded-lg border border-accent/40 px-3 text-sm text-accent disabled:opacity-40"
                onClick={() => addColumn.mutate()}>Добавить</button>
            </div>
          </label>
          {err && <div className="text-sm text-neg">{err}</div>}
          <div className="mt-1 flex flex-wrap gap-2">
            <button className="rounded-lg border border-line px-3 py-2 text-sm text-dim"
              disabled={archive.isPending} onClick={() => archive.mutate()}>В архив</button>
            <button className="rounded-lg border border-neg/40 px-3 py-2 text-sm text-neg"
              disabled={remove.isPending}
              onClick={() => {
                if (confirm("Удалить доску вместе со всеми карточками? Отменить нельзя.")) remove.mutate();
              }}>Удалить</button>
            <button className="ml-auto rounded-lg border border-line px-3 py-2 text-sm text-dim"
              onClick={onClose}>Отмена</button>
            <button disabled={!name.trim() || rename.isPending}
              className="rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
              onClick={() => rename.mutate()}>Сохранить</button>
          </div>
        </div>
      </div>
    </div>
  );
}
