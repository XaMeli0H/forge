import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient, type QueryKey } from "@tanstack/react-query";
import { api, type BoardFullT, type CardT } from "../../api/client";
import { errText } from "../../lib/errText";
import { useEscape } from "../../lib/useEscape";
import CardActivity from "./CardActivity";
import CardAttachments from "./CardAttachments";
import LabelPicker from "./LabelPicker";
import RepeatPicker from "./RepeatPicker";
import CardChecklists from "./CardChecklists";
import CardGoalSection from "./CardGoalSection";

// Карточка целиком. Правки уходят по «Сохранить», а не по каждому нажатию
// клавиши: через Tailscale запрос на символ превратился бы в лаг набора.
// Метки, подзадачи и перенос применяются сразу — там нечего накапливать.

const FIELD =
  "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60";

const PRIORITIES: { value: string; label: string }[] = [
  { value: "none", label: "нет" },
  { value: "low", label: "низкий" },
  { value: "med", label: "средний" },
  { value: "high", label: "высокий" },
];

export default function CardModal({ cardId, boardKey, onClose }: {
  cardId: string; boardKey: QueryKey; onClose: () => void;
}) {
  useEscape(onClose);
  const qc = useQueryClient();
  const key = ["card", cardId];
  const card = useQuery({ queryKey: key, queryFn: () => api.get<CardT>(`/cards/${cardId}`) });
  // Доску подтягиваем, только если её ещё нет в кэше. С доски карточку
  // открывают поверх уже загруженной доски — лишний запрос там не нужен; из
  // «Всех задач» кэша нет, и без этого запроса список колонок для кнопки
  // «Переместить» оказался бы пустым.
  const cachedBoard = qc.getQueryData<BoardFullT>(boardKey);
  const board = useQuery({
    queryKey: boardKey,
    queryFn: () => api.get<BoardFullT>(`/boards/${card.data!.board_id}/full`),
    enabled: !cachedBoard && Boolean(card.data?.board_id),
  });

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState("none");
  const [dueDate, setDueDate] = useState("");
  const [startDate, setStartDate] = useState("");
  const [repeatRule, setRepeatRule] = useState<string | null>(null);
  const [repeatUntil, setRepeatUntil] = useState("");
  const [err, setErr] = useState("");
  const [loaded, setLoaded] = useState(false);

  // Заполняем форму один раз при загрузке: перезаливать её на каждый ответ
  // сервера значит затирать то, что пользователь печатает прямо сейчас.
  useEffect(() => {
    if (card.data && !loaded) {
      setTitle(card.data.title);
      setDescription(card.data.description);
      setPriority(card.data.priority);
      setDueDate(card.data.due_date ?? "");
      setStartDate(card.data.start_date ?? "");
      setRepeatRule(card.data.repeat_rule);
      setRepeatUntil(card.data.repeat_until ?? "");
      setLoaded(true);
    }
  }, [card.data, loaded]);

  const refreshBoard = () => qc.invalidateQueries({ queryKey: boardKey });
  const applyCard = (fresh: CardT) => { qc.setQueryData(key, fresh); refreshBoard(); };
  const fail = (e: Error) => setErr(errText(e.message));

  const save = useMutation({
    mutationFn: () => api.patch<CardT>(`/cards/${cardId}`, {
      title: title.trim(), description, priority,
      due_date: dueDate || null, start_date: startDate || null,
      repeat_rule: repeatRule, repeat_until: repeatUntil || null,
    }),
    onSuccess: (fresh) => { applyCard(fresh); onClose(); }, onError: fail,
  });
  const toggleDone = useMutation({
    mutationFn: () => api.post<CardT>(`/cards/${cardId}/${card.data?.done ? "undone" : "done"}`),
    onSuccess: applyCard, onError: fail,
  });
  const moveTo = useMutation({
    mutationFn: (columnId: string) =>
      api.post(`/cards/${cardId}/move`, { to_column_id: columnId, to_index: 0 }),
    onSuccess: async () => { applyCard(await api.get<CardT>(`/cards/${cardId}`)); }, onError: fail,
  });
  const archive = useMutation({
    mutationFn: () => api.patch(`/cards/${cardId}`, { archived: true }),
    onSuccess: () => { refreshBoard(); onClose(); }, onError: fail,
  });
  const remove = useMutation({
    mutationFn: () => api.del(`/cards/${cardId}`),
    onSuccess: () => { refreshBoard(); onClose(); }, onError: fail,
  });
  // Ход дня (§4.2) привязывается к цели, поэтому кнопка есть только у
  // карточек с доски, у которой цель задана.
  const asMove = useMutation({
    mutationFn: () => api.post("/moves", { card_id: cardId }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["move-today"] }); onClose(); },
    onError: fail,
  });

  const data = card.data;
  const columns = (cachedBoard ?? board.data)?.columns ?? [];

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 md:items-center"
      onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}
        className="max-h-[90dvh] w-full max-w-md overflow-y-auto rounded-t-2xl border border-line bg-srf-over p-4 pb-[max(1rem,env(safe-area-inset-bottom))] md:rounded-2xl">
        {!data ? (
          <p className="text-sm text-dim">…</p>
        ) : (
          <>
            <div className="mb-3 flex items-start gap-2">
              <div className="min-w-0 flex-1">
                <div className="text-xs text-dim">
                  {data.board_name}
                  {data.goal_title && <> · цель: {data.goal_title}</>}
                </div>
              </div>
              <button onClick={onClose} aria-label="Закрыть"
                className="shrink-0 text-lg text-dim">×</button>
            </div>

            <div className="flex flex-col gap-2.5">
              <input className={FIELD} value={title} onChange={(e) => setTitle(e.target.value)}
                placeholder="Название" />
              <textarea className={`${FIELD} min-h-24 resize-y`} value={description}
                onChange={(e) => setDescription(e.target.value)} placeholder="Описание" />

              <div className="flex gap-2">
                <label className="min-w-0 flex-1 text-xs text-dim">
                  Начать
                  <input className={`${FIELD} mt-1`} type="date" value={startDate}
                    onChange={(e) => setStartDate(e.target.value)} />
                </label>
                <label className="min-w-0 flex-1 text-xs text-dim">
                  Срок
                  <input className={`${FIELD} mt-1`} type="date" value={dueDate}
                    onChange={(e) => setDueDate(e.target.value)} />
                </label>
              </div>

              <div className="flex items-center justify-between gap-2 text-sm">
                <span className="text-xs text-dim">Приоритет</span>
                <div className="flex shrink-0 overflow-hidden rounded-lg border border-line text-xs">
                  {PRIORITIES.map((p) => (
                    <button key={p.value} onClick={() => setPriority(p.value)}
                      className={`px-2 py-1 ${priority === p.value
                        ? "bg-accent-dim text-accent" : "text-dim"}`}>{p.label}</button>
                  ))}
                </div>
              </div>

              {(
                <RepeatPicker rule={repeatRule} until={repeatUntil}
                  onChange={(r, u) => { setRepeatRule(r); setRepeatUntil(u); }} />
              )}
              <LabelPicker card={data} onChanged={applyCard} />
              {/* Целевая часть — только у карточки-цели: у задачи её нет вовсе. */}
              {data.own_goal_id && <CardGoalSection goalId={data.own_goal_id} />}
              <CardChecklists card={data}
                onChanged={async () => applyCard(await api.get<CardT>(`/cards/${cardId}`))} />
              <CardAttachments cardId={cardId} onChanged={() => {
                qc.invalidateQueries({ queryKey: key });
                refreshBoard();
              }} />
              <CardActivity cardId={cardId} onCommented={() => {
                qc.invalidateQueries({ queryKey: key });
                refreshBoard();
              }} />

              {/* Запасной путь без перетаскивания: для клавиатуры, длинных
                  досок и случаев, когда жест не пошёл. */}
              {data.column_id && columns.length > 0 && (
                <label className="text-xs text-dim">
                  Переместить в колонку
                  <select className={`${FIELD} mt-1`} value={data.column_id}
                    onChange={(e) => moveTo.mutate(e.target.value)}>
                    {columns.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </select>
                </label>
              )}

              {err && <div className="text-sm text-neg">{err}</div>}

              <div className="mt-1 flex flex-wrap gap-2">
                <button className="rounded-lg border border-accent/40 px-3 py-2 text-sm text-accent"
                  disabled={toggleDone.isPending} onClick={() => toggleDone.mutate()}>
                  {data.done ? "Вернуть в работу" : "Сделано"}
                </button>
                {data.goal_id && !data.done && (
                  <button className="rounded-lg border border-line px-3 py-2 text-sm text-dim"
                    disabled={asMove.isPending} onClick={() => asMove.mutate()}>Ход дня</button>
                )}
                <button className="rounded-lg border border-line px-3 py-2 text-sm text-dim"
                  disabled={archive.isPending} onClick={() => archive.mutate()}>В архив</button>
                <button className="rounded-lg border border-neg/40 px-3 py-2 text-sm text-neg"
                  disabled={remove.isPending}
                  onClick={() => { if (confirm("Удалить карточку?")) remove.mutate(); }}>Удалить</button>
                <button disabled={!title.trim() || save.isPending}
                  className="ml-auto rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
                  onClick={() => save.mutate()}>Сохранить</button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
