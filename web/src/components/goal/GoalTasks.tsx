import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type CardSearchT } from "../../api/client";
import CardModal from "../board/CardModal";
import CardRow from "../board/CardRow";
import { errText } from "../../lib/errText";

// Задачи цели прямо на её экране. Доска с колонками — способ посмотреть на
// них, а не то, о чём надо думать при добавлении: раньше, чтобы завести
// задачу под цель, требовалось сообразить, что у цели должна быть доска,
// найти её и нажать «+ Карточка».

export default function GoalTasks({ goalId }: { goalId: string }) {
  const qc = useQueryClient();
  const [title, setTitle] = useState("");
  const [openCard, setOpenCard] = useState<string | null>(null);
  const [err, setErr] = useState("");

  const query = `?goal_id=${goalId}`;
  const key = ["cards", query];
  const tasks = useQuery({
    queryKey: key, queryFn: () => api.get<CardSearchT[]>(`/cards${query}`),
  });

  const refresh = () => {
    qc.invalidateQueries({ queryKey: key });
    // Доска цели могла только что появиться — список досок на экране цели
    // должен об этом узнать.
    qc.invalidateQueries({ queryKey: ["boards", goalId] });
    qc.invalidateQueries({ queryKey: ["boards"] });
  };

  const add = useMutation({
    mutationFn: () => api.post(`/goals/${goalId}/tasks`, { title: title.trim() }),
    onSuccess: () => { setTitle(""); setErr(""); refresh(); },
    onError: (e: Error) => setErr(errText(e.message)),
  });

  const items = tasks.data ?? [];
  // Невыполненные сверху: сделанное держим на глазах как след, но первым
  // делом видно то, что ещё предстоит.
  const open = items.filter((c) => !c.done);
  const done = items.filter((c) => c.done);
  const boardKey = (cardId: string) =>
    ["board", items.find((c) => c.id === cardId)?.board_id ?? ""];

  return (
    <div className="mt-4">
      <h3 className="mb-1.5 flex items-baseline gap-2 text-[11px] uppercase tracking-wide text-dim">
        Задачи
        {items.length > 0 && (
          <span className="normal-case">{done.length} из {items.length} сделано</span>
        )}
      </h3>

      <div className="flex flex-col gap-1.5">
        {open.map((c) => (
          <CardRow key={c.id} card={c} showPath={false} onOpen={() => setOpenCard(c.id)} />
        ))}
      </div>

      <input value={title} onChange={(e) => setTitle(e.target.value)}
        placeholder="Новая задача, Enter — добавить"
        onKeyDown={(e) => { if (e.key === "Enter" && title.trim()) add.mutate(); }}
        className="mt-1.5 w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60" />
      {err && <div className="mt-1 text-sm text-neg">{err}</div>}

      {done.length > 0 && (
        <div className="mt-3 flex flex-col gap-1.5 opacity-50">
          {done.map((c) => (
            <CardRow key={c.id} card={c} showPath={false} onOpen={() => setOpenCard(c.id)} />
          ))}
        </div>
      )}

      {openCard && (
        <CardModal cardId={openCard} boardKey={boardKey(openCard)}
          onClose={() => { setOpenCard(null); refresh(); }} />
      )}
    </div>
  );
}
