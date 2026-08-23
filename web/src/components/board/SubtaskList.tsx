import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, type CardT } from "../../api/client";
import { AppIcon } from "../AppIcon";

// Подзадача — это та же карточка с parent_card_id, просто без колонки.
// Поэтому у неё честные срок и приоритет, а «сделано» ставится напрямую:
// колонки, которая задавала бы признак, у неё нет.

export default function SubtaskList({ card, onChanged }: {
  card: CardT; onChanged: (card: CardT) => void;
}) {
  const [title, setTitle] = useState("");

  const reload = async () => onChanged(await api.get<CardT>(`/cards/${card.id}`));

  const add = useMutation({
    mutationFn: () => api.post("/cards", { parent_card_id: card.id, title: title.trim() }),
    onSuccess: async () => { setTitle(""); await reload(); },
  });
  const toggle = useMutation({
    mutationFn: (s: { id: string; done: boolean }) =>
      api.post(`/cards/${s.id}/${s.done ? "undone" : "done"}`),
    onSuccess: reload,
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.del(`/cards/${id}`),
    onSuccess: reload,
  });

  const done = card.subtasks.filter((s) => s.done).length;

  return (
    <div className="rounded-lg border border-line p-3">
      <div className="mb-2 flex items-center justify-between text-xs font-medium text-dim">
        <span>Подзадачи</span>
        {card.subtasks.length > 0 && <span>{done}/{card.subtasks.length}</span>}
      </div>

      {card.subtasks.length > 0 && (
        <div className="mb-2 h-1 overflow-hidden rounded bg-srf2">
          <div className="h-full bg-accent/70"
            style={{ width: `${Math.round((done / card.subtasks.length) * 100)}%` }} />
        </div>
      )}

      <div className="flex flex-col gap-1">
        {card.subtasks.map((s) => (
          <div key={s.id} className="flex items-center gap-1">
            <button onClick={() => toggle.mutate(s)}
              aria-label={s.done ? "Снять отметку" : "Выполнено"}
              className="flex size-9 shrink-0 items-center justify-center">
              <span className={`flex size-5 items-center justify-center rounded-md border ${
                s.done ? "border-accent/40 bg-accent-dim" : "border-line"}`}>
                {s.done && <AppIcon name="check" className="size-3.5 text-accent" />}
              </span>
            </button>
            <span className={`min-w-0 flex-1 text-sm ${s.done ? "text-dim line-through" : ""}`}>
              {s.title}
            </span>
            <button onClick={() => remove.mutate(s.id)} aria-label={`Удалить «${s.title}»`}
              className="shrink-0 px-2 text-sm text-dim hover:text-neg">×</button>
          </div>
        ))}
      </div>

      <input value={title} onChange={(e) => setTitle(e.target.value)}
        placeholder="Новая подзадача, Enter — добавить"
        onKeyDown={(e) => { if (e.key === "Enter" && title.trim()) add.mutate(); }}
        className="mt-2 w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60" />
    </div>
  );
}
