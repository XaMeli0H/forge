import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, type GoalT, type PocketT } from "../../api/client";
import { errText } from "../../lib/errText";
import { formatMinor, parseAmountInput } from "../../lib/money";
import MetricModal from "../MetricModal";
import RepeatPicker from "../board/RepeatPicker";
import type { ChecklistDef } from "../../lib/goalChecklist";
import type { MetricT } from "../../lib/metrics";

// Содержимое одного пункта проработки: текст методологии, поле и отметка.
// Вынесено отдельно, потому что нужно двоим — раскрытому пункту в списке на
// экране цели и пошаговому мастеру. Держать две копии switch по полям значит
// получить два разных поведения.
//
// Авто-пункт правится своим настоящим контролом прямо здесь: «иди в настройки
// и вернись» разваливает проход на два экрана. Осознанный отмечается
// подтверждением — проверить его данными нельзя.

const FIELD =
  "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60";

/** Поле авто-пункта: тот самый контрол, которым он и отмечается. */
function AutoField({ def, goal, onGoal, onError }: {
  def: ChecklistDef; goal: GoalT;
  onGoal: (g: GoalT) => void; onError: (e: Error) => void;
}) {
  const patch = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api.patch<GoalT>(`/goals/${goal.id}`, body),
    onSuccess: onGoal, onError,
  });

  switch (def.field) {
    case "note":
      return (
        <DebouncedText value={goal.note} placeholder="Опиши цель своими словами"
          onSave={(note) => patch.mutate({ note })} rows={3} />
      );
    case "year_vision":
      return (
        <DebouncedText value={goal.year_vision} placeholder="Видение года"
          onSave={(year_vision) => patch.mutate({ year_vision })} rows={2} />
      );
    case "target":
      return <MeasurableField goal={goal} onGoal={onGoal} onError={onError} />;
    case "pinned":
      return (
        <button onClick={() => patch.mutate({ pinned: !goal.pinned })}
          className={`rounded-lg border px-3 py-2 text-sm ${goal.pinned
            ? "border-accent/40 text-accent" : "border-line text-dim"}`}>
          {goal.pinned ? "На виду на Пульте" : "Закрепить на Пульте"}
        </button>
      );
    case "start_date":
      return (
        <input type="date" className={FIELD} value={goal.start_date ?? ""}
          onChange={(e) => patch.mutate({ start_date: e.target.value || null })} />
      );
    case "due_date":
      return (
        <input type="date" className={FIELD} value={goal.due_date ?? ""}
          onChange={(e) => patch.mutate({ due_date: e.target.value || null })} />
      );
    case "review_rule":
      return (
        <RepeatPicker rule={goal.review_rule} until={goal.review_until ?? ""}
          onChange={(rule, until) =>
            patch.mutate({ review_rule: rule, review_until: until || null })} />
      );
    default:
      return null;
  }
}

/** Измеритель цели: привязанная метрика или денежная сумма.
 *
 *  Раньше здесь была подпись «привяжи метрику в настройках цели» — а в
 *  настройках такого поля не было вовсе. Теперь метрика заводится прямо
 *  отсюда и сразу привязывается: пункт отмечается в том же движении.
 */
function MeasurableField({ goal, onGoal, onError }: {
  goal: GoalT; onGoal: (g: GoalT) => void; onError: (e: Error) => void;
}) {
  const [creating, setCreating] = useState(false);
  const metrics = useQuery({
    queryKey: ["metrics"], queryFn: () => api.get<MetricT[]>("/metrics"),
  });
  const attach = useMutation({
    mutationFn: (metricId: string) =>
      api.patch<GoalT>(`/goals/${goal.id}`, { metric_id: metricId }),
    onSuccess: onGoal, onError,
  });
  const detach = useMutation({
    mutationFn: () => api.patch<GoalT>(`/goals/${goal.id}`, { metric_id: null }),
    onSuccess: onGoal, onError,
  });

  if (goal.metric_id) {
    return (
      <>
        <div className="flex items-center gap-2 text-sm">
          <span className="min-w-0 flex-1 truncate">
            измеритель: {goal.metric_title ?? "метрика"}
          </span>
          <button onClick={() => detach.mutate()} disabled={detach.isPending}
            className="shrink-0 rounded-lg border border-line px-2.5 py-1 text-xs text-dim">
            отвязать
          </button>
        </div>
        {/* Метрика и деньги не исключают друг друга: «накопить 3000 на камеру»
            может идти рядом с метрикой нормы сбережений. */}
        <MoneyTarget goal={goal} onGoal={onGoal} onError={onError} />
      </>
    );
  }

  return (
    <>
      <div className="text-sm text-dim">
        {goal.target_minor !== null
          ? "Сумма цели задана — измеритель есть. Можно добавить и метрику."
          : "Без измерителя момент достижения нечем зафиксировать: задай сумму "
            + "цели или заведи метрику."}
      </div>
      <MoneyTarget goal={goal} onGoal={onGoal} onError={onError} />
      {/* Выбор уже заведённой метрики, а не только создание новой: метрику
          могли завести раньше из настроек, и тогда «Завести метрику» была бы
          тупиком — пришлось бы плодить вторую такую же. */}
      {(metrics.data ?? []).length > 0 && (
        <select className={FIELD} value=""
          onChange={(e) => { if (e.target.value) attach.mutate(e.target.value); }}>
          <option value="">— выбрать метрику —</option>
          {(metrics.data ?? []).map((m) => (
            <option key={m.id} value={m.id}>{m.title}</option>
          ))}
        </select>
      )}
      <button onClick={() => setCreating(true)}
        className="self-start rounded-lg bg-accent-dim px-3 py-2 text-sm font-semibold text-accent">
        Завести метрику
      </button>
      {creating && (
        <MetricModal metric={null} onClose={() => setCreating(false)}
          onCreated={(id) => attach.mutate(id)} />
      )}
    </>
  );
}

/** Денежный измеритель: сколько накопить и на какой копилке.
 *
 *  Раньше это жило только в настройках цели, и пункт «Измеримая» отправлял
 *  туда — проход по проработке разваливался ровно на самом частом случае
 *  («нужна покупка, коплю сумму»). Привязанная копилка делает прогресс
 *  автоматическим: накопленное — её живой баланс, а дошедшая до суммы цель
 *  закрывается сама (api/app/goals_autoclose.py).
 */
function MoneyTarget({ goal, onGoal, onError }: {
  goal: GoalT; onGoal: (g: GoalT) => void; onError: (e: Error) => void;
}) {
  const [amount, setAmount] = useState(
    goal.target_minor !== null ? String(goal.target_minor / 100).replace(".", ",") : "");
  const [pocketId, setPocketId] = useState(goal.pocket_id ?? "");
  const pockets = useQuery({
    queryKey: ["pockets"], queryFn: () => api.get<PocketT[]>("/pockets"),
  });
  const save = useMutation({
    mutationFn: () => api.patch<GoalT>(`/goals/${goal.id}`, {
      target_minor: amount.trim() ? parseAmountInput(amount) : null,
      pocket_id: pocketId || null,
    }),
    onSuccess: onGoal, onError,
  });

  // «Не распределено» — служебная копилка очереди атрибуции, целью её не копят.
  const options = (pockets.data ?? []).filter((p) => p.name !== "Не распределено");
  const dirty = amount.trim() !== (goal.target_minor !== null
    ? String(goal.target_minor / 100).replace(".", ",") : "")
    || pocketId !== (goal.pocket_id ?? "");

  return (
    <div className="flex flex-col gap-2 rounded-lg border border-line p-3">
      <div className="text-xs font-medium text-dim">Накопить сумму</div>
      <input className={FIELD} inputMode="decimal" value={amount}
        placeholder="Сколько накопить, напр. 1500,00"
        onChange={(e) => setAmount(e.target.value)} />
      <select className={FIELD} value={pocketId}
        onChange={(e) => setPocketId(e.target.value)}>
        <option value="">— считать вручную, без копилки —</option>
        {options.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>
      <div className="text-xs text-dim">
        {pocketId
          ? "Накоплено считается по балансу копилки: заносишь операции в финансах — "
            + "прогресс идёт сам, а на нужной сумме цель закроется."
          : "Без копилки накопленное придётся вводить руками в настройках цели."}
      </div>
      {goal.pocket_id && goal.target_minor !== null && (
        <div className="text-xs text-dim">
          сейчас {formatMinor(goal.saved_minor, goal.currency)} из{" "}
          {formatMinor(goal.target_minor, goal.currency)}
        </div>
      )}
      <button onClick={() => save.mutate()} disabled={!dirty || save.isPending}
        className="self-start rounded-lg bg-accent-dim px-3 py-2 text-sm font-semibold text-accent disabled:opacity-40">
        Сохранить
      </button>
    </div>
  );
}


/** Текстовое поле, которое сохраняется по уходу фокуса, а не на каждый символ:
 *  через Tailscale запрос на нажатие превратился бы в лаг набора. */
function DebouncedText({ value, placeholder, rows, onSave }: {
  value: string; placeholder: string; rows: number; onSave: (v: string) => void;
}) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  return (
    <textarea className={`${FIELD} resize-y`} rows={rows} value={draft}
      placeholder={placeholder}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={() => { if (draft !== value) onSave(draft); }} />
  );
}

export default function ChecklistEditor({ def, goal, done, note, onGoal, autoFocus }: {
  def: ChecklistDef;
  goal: GoalT;
  done: boolean;
  note: string;
  onGoal: (g: GoalT) => void;
  autoFocus?: boolean;
}) {
  const [draft, setDraft] = useState(note);
  const [err, setErr] = useState("");
  useEffect(() => setDraft(note), [note, def.key]);

  const fail = (e: Error) => setErr(errText(e.message));
  const patchItem = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api.patch<GoalT>(`/goals/${goal.id}/checklist/${def.key}`, body),
    onSuccess: (g) => { setErr(""); onGoal(g); }, onError: fail,
  });
  const saveNote = () => { if (draft !== note) patchItem.mutate({ note: draft }); };

  return (
    <div className="flex flex-col gap-2.5">
      <p className="text-sm leading-relaxed text-dim">{def.text}</p>

      {def.kind === "auto" ? (
        <>
          <AutoField def={def} goal={goal} onGoal={onGoal} onError={fail} />
          {/* Заметку можно оставить и у авто-пункта, но отметку она не меняет:
              галочка там от данных. */}
          <textarea className={`${FIELD} resize-y`} rows={2} value={draft}
            placeholder="Заметка (не влияет на отметку)"
            onChange={(e) => setDraft(e.target.value)} onBlur={saveNote} />
        </>
      ) : (
        <>
          <textarea className={`${FIELD} resize-y`} rows={3} value={draft}
            autoFocus={autoFocus} placeholder={def.placeholder}
            onChange={(e) => setDraft(e.target.value)} onBlur={saveNote} />
          <button
            onClick={() => patchItem.mutate({ note: draft, acknowledged: !done })}
            disabled={patchItem.isPending}
            className={`self-start rounded-lg px-3 py-2 text-sm font-semibold disabled:opacity-40 ${
              done ? "border border-line text-dim" : "bg-accent-dim text-accent"}`}>
            {done ? "Снять отметку" : "Проработано"}
          </button>
        </>
      )}

      {err && <div className="text-sm text-neg">{err}</div>}
    </div>
  );
}
