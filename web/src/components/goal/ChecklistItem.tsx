import type { GoalT } from "../../api/client";
import { AppIcon } from "../AppIcon";
import ChecklistEditor from "./ChecklistEditor";
import type { ChecklistDef } from "../../lib/goalChecklist";

// Свёрнутая строка пункта на экране цели. Раскрывается тапом; всё содержимое
// рисует ChecklistEditor — тот же, что и в пошаговом мастере.
export default function ChecklistItem({ def, goal, done, note, onGoal, expanded, onToggle }: {
  def: ChecklistDef;
  goal: GoalT;
  done: boolean;
  note: string;
  onGoal: (g: GoalT) => void;
  expanded: boolean;
  onToggle: () => void;
}) {
  return (
    <div className={`rounded-xl border ${done ? "border-accent/30" : "border-line"} bg-srf`}>
      <button onClick={onToggle} className="flex w-full items-start gap-2.5 p-3 text-left">
        <span className={`mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border ${
          done ? "border-accent/40 bg-accent-dim" : "border-line"}`}>
          {done && <AppIcon name="check" className="size-3 text-accent" />}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-sm">{def.title}</span>
          {!expanded && note && (
            <span className="mt-0.5 block truncate text-xs text-dim">{note}</span>
          )}
        </span>
        <span className="shrink-0 text-xs text-dim">{expanded ? "−" : "+"}</span>
      </button>

      {expanded && (
        <div className="border-t border-line p-3">
          <ChecklistEditor def={def} goal={goal} done={done} note={note} onGoal={onGoal} />
        </div>
      )}
    </div>
  );
}
