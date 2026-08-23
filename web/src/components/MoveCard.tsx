import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type CardSearchT, type GoalT, type MoveT } from "../api/client";
import { errText } from "../lib/errText";
import Celebration from "./Celebration";

// Пустое состояние: хода на сегодня ещё нет — выбор цели из /goals и
// одна строка ввода, дальше POST /moves заводит ход и кладёт его в кэш
// ["move-today"] напрямую (без повторного GET — POST уже возвращает
// цепочку целиком).
//
// Ход можно взять готовой карточкой с доски этой цели: чаще всего он там уже
// записан, и перепечатывать его руками значит заводить вторую запись об
// одном и том же деле.
function MoveEmptyState() {
  const qc = useQueryClient();
  const goals = useQuery({ queryKey: ["goals"], queryFn: () => api.get<GoalT[]>("/goals") });
  const [goalId, setGoalId] = useState("");
  const [title, setTitle] = useState("");
  const [cardId, setCardId] = useState("");
  const [err, setErr] = useState("");
  const cards = useQuery({
    queryKey: ["cards", `?goal_id=${goalId}&done=false`],
    queryFn: () => api.get<CardSearchT[]>(`/cards?goal_id=${goalId}&done=false`),
    enabled: Boolean(goalId),
  });
  const create = useMutation({
    mutationFn: () => cardId
      ? api.post<MoveT>("/moves", { card_id: cardId })
      : api.post<MoveT>("/moves", { goal_id: goalId, title: title.trim() }),
    onSuccess: m => { qc.setQueryData(["move-today"], m); setErr(""); },
    onError: (e: Error) => {
      setErr(errText(e.message));
      // 409 значит ход на сегодня уже существует (гонка вкладок, двойной
      // тап) — без инвалидации форма так и осталась бы пустой до ручной
      // перезагрузки, хотя ход по факту уже есть; после рефетча карточка
      // сама переключится на него.
      qc.invalidateQueries({ queryKey: ["move-today"] });
    },
  });

  const field = "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60";
  return (
    <div className="rounded-xl border border-line bg-srf p-3 md:max-w-xl">
      <div className="text-sm font-medium">Ход дня ещё не выбран</div>
      <div className="mt-2 flex flex-col gap-2">
        <select className={field} value={goalId}
          onChange={e => { setGoalId(e.target.value); setCardId(""); }}>
          <option value="">— выбери цель —</option>
          {(goals.data ?? []).map(g => <option key={g.id} value={g.id}>{g.title}</option>)}
        </select>
        {(cards.data ?? []).length > 0 && (
          <select className={field} value={cardId} onChange={e => setCardId(e.target.value)}>
            <option value="">— или впиши ход своими словами —</option>
            {(cards.data ?? []).map(c => (
              <option key={c.id} value={c.id}>{c.title} · {c.board_name}</option>
            ))}
          </select>
        )}
        {!cardId && (
          <input className={field} placeholder="Один ход на сегодня" value={title}
            onChange={e => setTitle(e.target.value)} />
        )}
        {err && <div className="text-xs text-neg">{err}</div>}
        <button
          className="self-start rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
          disabled={!goalId || (!cardId && !title.trim()) || create.isPending}
          onClick={() => create.mutate()}
        >
          Выбрать ход дня
        </button>
      </div>
    </div>
  );
}

// Стрик приходит пропсом с Пульта, а не отдельным useQuery(["visit"]) внутри
// карточки: запрос уже сделан в Pult.tsx (там же и POST /visits/today),
// значение лежит в react-query-кэше под тем же ключом — свой useQuery дал бы
// тот же результат, но пропс явнее показывает зависимость в сигнатуре
// компонента и не плодит вторую точку чтения того же кэша без необходимости.
export default function MoveCard({ move, streak }: { move: MoveT | null; streak: number }) {
  const qc = useQueryClient();
  const [err, setErr] = useState("");
  // Плашка — только реакция на успешный тап «Сделано» в этой сессии, а не
  // производная от move.done: иначе она всплывала бы и при обычном рендере
  // уже закрытого хода (после перезагрузки страницы, например).
  const [celebrating, setCelebrating] = useState(false);
  const finish = useMutation({
    // POST /moves/{id}/done идемпотентен: повторный тап после успеха ничего
    // не портит, поэтому кнопку не нужно прятать сразу — она уйдёт при
    // обновлении кэша через onSuccess.
    mutationFn: () => api.post<MoveT>(`/moves/${move!.id}/done`),
    onSuccess: m => { qc.setQueryData(["move-today"], m); setErr(""); setCelebrating(true); },
    onError: (e: Error) => {
      setErr(errText(e.message));
      // Ход мог исчезнуть (удалён из другой вкладки/API — 404): без
      // инвалидации кнопка осталась бы активной поверх несуществующего
      // хода и тап повторял бы ту же ошибку молча.
      qc.invalidateQueries({ queryKey: ["move-today"] });
    },
  });

  if (!move) return <MoveEmptyState />;

  return (
    <div className="rounded-xl border border-line bg-srf p-3 md:max-w-xl">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-[10px] uppercase tracking-widest text-dim">Ход дня</span>
        {move.done ? (
          <span className="text-xs text-accent">сделано</span>
        ) : (
          <button
            onClick={() => finish.mutate()}
            disabled={finish.isPending}
            className="rounded-lg bg-accent-dim px-3 py-1 text-xs font-semibold text-accent disabled:opacity-40"
          >
            Сделано
          </button>
        )}
      </div>
      <div className={`mt-1 text-sm ${move.done ? "opacity-60 line-through" : ""}`}>
        <span className="font-semibold">{move.title}</span>
        <span className="text-dim"> → {move.goal_week_target || "цель недели не задана"} → {move.goal_year_vision}</span>
      </div>
      {err && <div className="mt-1 text-xs text-neg">{err}</div>}
      {celebrating && (
        <Celebration text={`День закрыт. Стрик: ${streak}`} onDone={() => setCelebrating(false)} />
      )}
    </div>
  );
}
