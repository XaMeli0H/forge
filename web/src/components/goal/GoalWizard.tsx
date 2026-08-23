import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, type GoalT } from "../../api/client";
import Celebration from "../Celebration";
import ChecklistEditor from "./ChecklistEditor";
import { errText } from "../../lib/errText";
import { useEscape } from "../../lib/useEscape";
import { remainingSteps, type ChecklistDef } from "../../lib/goalChecklist";

// Проход по 17 пунктам: один на экран, читается без скролла на телефоне.
// Он же и есть создание цели — с экрана названия, после которого карточка
// появляется на доске сразу, а эффективность растёт по ходу.

const FIELD =
  "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60";

/** Экран названия: среди семнадцати пунктов названия нет, там «Письменная
 *  фиксация», то есть описание. Без названия карточку не создать. */
function NameStep({ columnId, onCreated, onClose }: {
  columnId?: string; onCreated: (g: GoalT) => void; onClose: () => void;
}) {
  const [title, setTitle] = useState("");
  const [vision, setVision] = useState("");
  const [err, setErr] = useState("");
  const create = useMutation({
    mutationFn: () => api.post<GoalT>("/goals", {
      title: title.trim(), year_vision: vision.trim(), column_id: columnId ?? null,
    }),
    onSuccess: onCreated,
    onError: (e: Error) => setErr(errText(e.message)),
  });

  return (
    <div className="mx-auto flex w-full max-w-xl flex-1 flex-col p-4">
      <h2 className="mb-1 text-base font-semibold">Новая цель</h2>
      <p className="mb-3 text-sm text-dim">
        Дальше — семнадцать пунктов проработки. Карточка появится на доске сразу,
        и её эффективность будет расти по ходу; выйти можно на любом шаге.
      </p>
      <div className="flex flex-col gap-2.5">
        <input autoFocus className={FIELD} value={title} placeholder="Название цели"
          onChange={(e) => setTitle(e.target.value)} />
        <input className={FIELD} value={vision}
          placeholder="Видение года, напр. свободно говорить по-немецки"
          onChange={(e) => setVision(e.target.value)} />
        {err && <div className="text-sm text-neg">{err}</div>}
        <div className="flex gap-2">
          <button className="rounded-lg border border-line px-3 py-2 text-sm text-dim"
            onClick={onClose}>Отмена</button>
          <button disabled={!title.trim() || !vision.trim() || create.isPending}
            className="ml-auto rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
            onClick={() => create.mutate()}>Начать проработку</button>
        </div>
      </div>
    </div>
  );
}

export default function GoalWizard({ goal, columnId, onGoal, onCreated, onClose }: {
  /** Существующая цель — тогда мастер продолжает проработку. */
  goal?: GoalT;
  /** Колонка для новой цели — тогда мастер начинается с названия. */
  columnId?: string;
  onGoal: (g: GoalT) => void;
  onCreated?: (g: GoalT) => void;
  onClose: () => void;
}) {
  useEscape(onClose);
  const [current, setCurrent] = useState<GoalT | undefined>(goal);
  // Список фиксируется на момент открытия: если пересчитывать его на каждую
  // отметку, проработанный пункт исчезнет из-под пальца.
  const [steps, setSteps] = useState<ChecklistDef[]>(
    () => (goal ? remainingSteps(goal.effectiveness) : []));
  const [at, setAt] = useState(0);
  const [celebrating, setCelebrating] = useState(false);

  if (!current) {
    return (
      <div className="fixed inset-0 z-50 flex flex-col bg-bg">
        <NameStep columnId={columnId} onClose={onClose}
          onCreated={(fresh) => {
            setCurrent(fresh);
            setSteps(remainingSteps(fresh.effectiveness));
            onCreated?.(fresh);
            onGoal(fresh);
          }} />
      </div>
    );
  }

  const def = steps[at];
  const item = current.effectiveness.find((i) => i.key === def?.key);
  const done = item?.done ?? false;
  const last = at === steps.length - 1;

  const next = () => (last ? onClose() : setAt(at + 1));

  const handleGoal = (fresh: GoalT) => {
    const wasIncomplete = current.effectiveness_done < current.effectiveness_total;
    setCurrent(fresh);
    onGoal(fresh);
    if (wasIncomplete && fresh.effectiveness_done === fresh.effectiveness_total) {
      setCelebrating(true);
    }
  };

  if (!def) {
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-bg p-6">
        <div className="text-center">
          <p className="text-sm">Все пункты проработаны.</p>
          <button onClick={onClose}
            className="mt-3 rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent">
            Закрыть
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-bg">
      {/* Колонка ограничена по ширине: на десктопе абзац методологии иначе
          растягивается на всю ширину окна и читается кусками. */}
      <div className="mx-auto flex w-full max-w-xl items-center gap-2 border-b border-line px-4 py-3">
        <span className="text-xs text-dim">{at + 1} из {steps.length} оставшихся</span>
        <button onClick={onClose} className="ml-auto text-sm text-dim">Выйти</button>
      </div>

      <div className="mx-auto min-h-0 w-full max-w-xl flex-1 overflow-y-auto p-4">
        <h2 className="mb-3 text-base font-semibold">{def.title}</h2>
        <ChecklistEditor def={def} goal={current} done={done}
          note={item?.note ?? ""} onGoal={handleGoal} autoFocus />
      </div>

      <div className="mx-auto flex w-full max-w-xl gap-2 border-t border-line px-4 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        {at > 0 && (
          <button onClick={() => setAt(at - 1)}
            className="rounded-lg border border-line px-3 py-2 text-sm text-dim">Назад</button>
        )}
        <button onClick={next}
          className="ml-auto rounded-lg border border-line px-3 py-2 text-sm text-dim">
          Пропустить
        </button>
        <button onClick={next}
          className="rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent">
          {last ? "Готово" : "Дальше"}
        </button>
      </div>

      {celebrating && (
        <Celebration text={`Цель проработана: ${current.effectiveness_total} из ${current.effectiveness_total}`}
          onDone={() => setCelebrating(false)} />
      )}
    </div>
  );
}
