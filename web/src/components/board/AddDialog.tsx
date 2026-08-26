import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import { errText } from "../../lib/errText";
import { useEscape } from "../../lib/useEscape";

// Одна кнопка «плюс» в шапке раздела вместо двух разных на разных экранах:
// что заводим — задачу или цель — выбирается уже внутри. Разница между ними
// не в том, куда нажать, а в том, нужна ли проработка: задача ложится на
// доску одной строкой, цель уходит в мастер семнадцати пунктов.

const FIELD =
  "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60";

export default function AddDialog({ boardId, columnId, columnName, onGoal, onClose }: {
  boardId: string;
  /** Первая колонка доски — туда падает задача. Колонок нет — задачу не завести. */
  columnId?: string;
  columnName?: string;
  onGoal: () => void;
  onClose: () => void;
}) {
  useEscape(onClose);
  const qc = useQueryClient();
  const [task, setTask] = useState(false);
  const [title, setTitle] = useState("");
  const [err, setErr] = useState("");

  const add = useMutation({
    mutationFn: () => api.post("/cards", { column_id: columnId, title: title.trim() }),
    onSuccess: () => {
      // Доска и виды «Список»/«Календарь» читают разные ручки: обновляем оба,
      // иначе добавленная задача не появится на том экране, где её завели.
      qc.invalidateQueries({ queryKey: ["board", boardId] });
      qc.invalidateQueries({ queryKey: ["cards"] });
      onClose();
    },
    onError: (e: Error) => setErr(errText(e.message)),
  });

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 md:items-center"
      onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}
        className="w-full max-w-md rounded-t-2xl border border-line bg-srf-over p-4 pb-[max(1rem,env(safe-area-inset-bottom))] md:rounded-2xl">
        <h2 className="mb-3 text-base font-semibold">Добавить</h2>

        {task ? (
          <div className="flex flex-col gap-2.5">
            <input autoFocus className={FIELD} value={title} placeholder="Что сделать"
              onChange={(e) => setTitle(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && title.trim()) add.mutate(); }} />
            {columnName && <p className="text-xs text-dim">Попадёт в колонку «{columnName}».</p>}
            {err && <div className="text-sm text-neg">{err}</div>}
            <div className="mt-1 flex gap-2">
              <button className="rounded-lg border border-line px-3 py-2 text-sm text-dim"
                onClick={() => { setTask(false); setErr(""); }}>Назад</button>
              <button disabled={!title.trim() || add.isPending}
                className="ml-auto rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
                onClick={() => add.mutate()}>Добавить</button>
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-2">
            <button disabled={!columnId}
              className="rounded-xl border border-line px-3 py-3 text-left disabled:opacity-40"
              onClick={() => setTask(true)}>
              <div className="text-sm font-medium">Задача</div>
              <div className="text-xs text-dim">
                {columnId
                  ? "Одно дело. Ляжет на доску сразу, без вопросов."
                  : "На доске нет колонок — сначала добавь колонку в меню доски."}
              </div>
            </button>
            <button className="rounded-xl border border-accent/40 px-3 py-3 text-left"
              onClick={onGoal}>
              <div className="text-sm font-medium text-accent">Цель</div>
              <div className="text-xs text-dim">
                Проработка по семнадцати пунктам. Карточка появится на доске сразу.
              </div>
            </button>
            <button className="mt-1 self-end rounded-lg border border-line px-3 py-2 text-sm text-dim"
              onClick={onClose}>Отмена</button>
          </div>
        )}
      </div>
    </div>
  );
}
