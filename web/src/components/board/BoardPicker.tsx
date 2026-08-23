import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api, type BoardT, type GoalT } from "../../api/client";
import { AppIcon } from "../AppIcon";
import GoalModal from "../GoalModal";
import { errText } from "../../lib/errText";
import { useEscape } from "../../lib/useEscape";
import { boardPath, cardPath } from "../../lib/nav";

// Выбор доски: снизу лист на телефоне, окно по центру на десктопе — тот же
// приём, что у GoalModal. Доски сгруппированы по целям, потому что цель здесь
// и есть проект; доски без цели («Входящие», быт) идут отдельной группой.

const FIELD =
  "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60";

function Row({ label, hint, active, onClick }: {
  label: string; hint?: string; active?: boolean; onClick: () => void;
}) {
  return (
    <button onClick={onClick}
      className={`flex min-h-11 w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm ${
        active ? "bg-accent-dim text-accent" : "text-ink hover:bg-srf2"}`}>
      <span className="min-w-0 flex-1 truncate">{label}</span>
      {hint && <span className="shrink-0 text-xs text-dim">{hint}</span>}
    </button>
  );
}

export default function BoardPicker({ currentId, onClose }: {
  currentId?: string; onClose: () => void;
}) {
  useEscape(onClose);
  const qc = useQueryClient();
  const navigate = useNavigate();
  const boards = useQuery({ queryKey: ["boards"], queryFn: () => api.get<BoardT[]>("/boards") });
  const goals = useQuery({ queryKey: ["goals"], queryFn: () => api.get<GoalT[]>("/goals") });
  const [adding, setAdding] = useState(false);
  const [newGoal, setNewGoal] = useState(false);
  const [name, setName] = useState("");
  const [goalId, setGoalId] = useState("");
  const [err, setErr] = useState("");

  const create = useMutation({
    mutationFn: () => api.post<BoardT>("/boards",
      { name: name.trim(), goal_id: goalId || null }),
    onSuccess: (b) => {
      qc.invalidateQueries({ queryKey: ["boards"] });
      onClose();
      navigate(boardPath(b.id));
    },
    onError: (e: Error) => setErr(errText(e.message)),
  });

  const items = boards.data ?? [];
  const goalList = goals.data ?? [];
  const byGoal = (goalId: string) => items.filter((b) => b.goal_id === goalId);
  const loose = items.filter((b) => b.goal_id === null);

  const go = (to: string) => { onClose(); navigate(to); };

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 md:items-center"
      onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}
        className="max-h-[85dvh] w-full max-w-md overflow-y-auto rounded-t-2xl border border-line bg-srf-over p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] md:rounded-2xl">
        <div className="flex flex-col gap-0.5">
          <Row label="Цели" onClick={() => go("/goals/goals")} />
          <Row label="Все задачи" onClick={() => go("/goals/all")} />
        </div>

        {/* Показываем все цели, а не только те, у которых есть доски: цель без
            досок иначе была бы недостижима отсюда вовсе. Заголовок ведёт на
            экран цели — там проработка по 17 пунктам. */}
        {goalList.map((g) => (
          <div key={g.id} className="mt-3">
            <button onClick={() => go(cardPath(g.card_id ?? ""))}
              className="flex w-full items-center gap-2 px-3 pb-1 text-left text-[11px] uppercase tracking-wide text-dim hover:text-accent">
              <span className="min-w-0 flex-1 truncate">{g.title}</span>
              <span className="shrink-0 normal-case">{g.effectiveness_done}/{g.effectiveness_total} ›</span>
            </button>
            {byGoal(g.id).map((b) => (
              <Row key={b.id} label={b.name} active={b.id === currentId}
                onClick={() => go(boardPath(b.id))} />
            ))}
          </div>
        ))}

        {loose.length > 0 && (
          <div className="mt-3">
            <div className="px-3 pb-1 text-[11px] uppercase tracking-wide text-dim">Без цели</div>
            {loose.map((b) => (
              <Row key={b.id} label={b.name} active={b.id === currentId}
                onClick={() => go(boardPath(b.id))} />
            ))}
          </div>
        )}

        <div className="mt-3 border-t border-line pt-3">
          {adding ? (
            <div className="flex flex-col gap-2">
              <input autoFocus className={FIELD} placeholder="Название доски" value={name}
                onChange={(e) => setName(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && name.trim()) create.mutate(); }} />
              <select className={FIELD} value={goalId} onChange={(e) => setGoalId(e.target.value)}>
                <option value="">— без цели —</option>
                {goalList.map((g) => <option key={g.id} value={g.id}>{g.title}</option>)}
              </select>
              {err && <div className="text-sm text-neg">{err}</div>}
              <div className="flex gap-2">
                <button className="rounded-lg border border-line px-3 py-2 text-sm text-dim"
                  onClick={() => setAdding(false)}>Отмена</button>
                <button disabled={!name.trim() || create.isPending}
                  className="ml-auto rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
                  onClick={() => create.mutate()}>Создать</button>
              </div>
            </div>
          ) : (
            <>
              {/* Цель заводится отсюда же, а не только из вида «Цели»: лист
                  выглядит как переключатель досок, и найти в нём создание цели
                  никто не догадывался — вместо цели заводили карточку. */}
              <button onClick={() => setNewGoal(true)}
                className="flex min-h-11 w-full items-center gap-2 rounded-lg px-3 text-sm text-accent">
                <AppIcon name="target" className="size-4" /> Новая цель
              </button>
              <button onClick={() => setAdding(true)}
                className="flex min-h-11 w-full items-center gap-2 rounded-lg px-3 text-sm text-accent">
                <AppIcon name="plus" className="size-4" /> Новая доска
              </button>
            </>
          )}
        </div>
      </div>

      {newGoal && (
        <GoalModal goal={null} onClose={() => {
          setNewGoal(false);
          qc.invalidateQueries({ queryKey: ["goals"] });
        }} />
      )}
    </div>
  );
}
