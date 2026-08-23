import { useState } from "react";
import type { GoalT } from "../../api/client";
import ChecklistEditor from "./ChecklistEditor";
import { useEscape } from "../../lib/useEscape";
import { remainingSteps, type ChecklistDef } from "../../lib/goalChecklist";

// Пошаговый проход по непроработанным пунктам: один на экран, читается без
// скролла на телефоне. То, ради чего всё затевалось — в списке из семнадцати
// строк глаз всё равно теряется.

export default function ChecklistWizard({ goal, onGoal, onCompleted, onClose }: {
  goal: GoalT;
  onGoal: (g: GoalT) => void;
  /** Закрыт последний непроработанный пункт. Празднование показывает экран
   *  цели, а не мастер: иначе «Готово» закрывает мастер вместе с плашкой, и
   *  увидеть её невозможно. */
  onCompleted: () => void;
  onClose: () => void;
}) {
  useEscape(onClose);
  // Список фиксируется на момент открытия: если пересчитывать его на каждую
  // отметку, проработанный пункт исчезнет из-под пальца и следующий подпрыгнет
  // на его место.
  const [steps] = useState<ChecklistDef[]>(() => remainingSteps(goal.checklist));
  const [at, setAt] = useState(0);

  const def = steps[at];
  const item = goal.checklist.find((i) => i.key === def?.key);
  const done = item?.done ?? false;
  const last = at === steps.length - 1;

  const next = () => {
    if (last) onClose();
    else setAt(at + 1);
  };

  // Празднование — реакция на закрытие последнего пункта именно сейчас, а не
  // производная от «17 из 17»: иначе плашка всплывала бы при каждом заходе в
  // мастер на уже проработанной цели.
  const handleGoal = (fresh: GoalT) => {
    const wasIncomplete = goal.checklist_done < goal.checklist_total;
    onGoal(fresh);
    if (wasIncomplete && fresh.checklist_done === fresh.checklist_total) {
      onCompleted();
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
        <span className="text-xs text-dim">
          {at + 1} из {steps.length} оставшихся
        </span>
        <button onClick={onClose} className="ml-auto text-sm text-dim">Выйти</button>
      </div>

      <div className="mx-auto min-h-0 w-full max-w-xl flex-1 overflow-y-auto p-4">
        <h2 className="mb-3 text-base font-semibold">{def.title}</h2>
        <ChecklistEditor def={def} goal={goal} done={done}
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
    </div>
  );
}
