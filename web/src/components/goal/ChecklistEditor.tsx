import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, type GoalT } from "../../api/client";
import { errText } from "../../lib/errText";
import RepeatPicker from "../board/RepeatPicker";
import type { ChecklistDef } from "../../lib/goalChecklist";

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
      return (
        <div className="text-sm text-dim">
          {goal.target_minor !== null
            ? "Сумма цели задана — измеритель есть."
            : "Задай сумму цели или привяжи метрику в настройках цели: без "
              + "измерителя момент достижения нечем зафиксировать."}
        </div>
      );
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
        <RepeatPicker rule={goal.review_rule} until=""
          onChange={(rule) => patch.mutate({ review_rule: rule })} />
      );
    default:
      return null;
  }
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
