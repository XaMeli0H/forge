import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type GoalT } from "../../api/client";
import GoalModal from "../GoalModal";
import ChecklistItem from "../goal/ChecklistItem";
import GoalWizard from "../goal/GoalWizard";
import { GROUP_TITLES, checklistGroups } from "../../lib/goalChecklist";

// Целевая часть карточки: эффективность по 17 пунктам, каскад и настройки.
// Показывается только у карточки-цели — у задачи этого блока нет вовсе.
//
// Эффективность — качество заполнения: семь пунктов отмечаются по полям
// карточки и вручную не ставятся, поэтому процент остаётся измерением.
export default function CardGoalSection({ goalId }: { goalId: string }) {
  const qc = useQueryClient();
  const [expanded, setExpanded] = useState<string | null>(null);
  const [settings, setSettings] = useState(false);
  const [wizard, setWizard] = useState(false);
  const [open, setOpen] = useState(false);

  const key = ["goal", goalId];
  const goal = useQuery({ queryKey: key, queryFn: () => api.get<GoalT>(`/goals/${goalId}`) });
  const g = goal.data;
  if (!g) return null;

  const applyGoal = (fresh: GoalT) => {
    qc.setQueryData(key, fresh);
    qc.invalidateQueries({ queryKey: ["board"] });
    qc.invalidateQueries({ queryKey: ["goals"] });
  };
  const notes = new Map(g.effectiveness.map((i) => [i.key, i]));
  const left = g.effectiveness_total - g.effectiveness_done;

  return (
    <div className="rounded-lg border border-accent/30 p-3">
      <div className="flex items-center gap-3">
        <span className="flex size-12 shrink-0 items-center justify-center rounded-full"
          style={{ background: `conic-gradient(var(--acc) 0 ${g.effectiveness_pct}%, var(--srf2) ${g.effectiveness_pct}% 100%)` }}>
          <span className="flex size-9 items-center justify-center rounded-full bg-srf-over text-[11px] font-semibold text-accent">
            {g.effectiveness_pct}%
          </span>
        </span>
        <div className="min-w-0 flex-1">
          <div className="text-sm font-medium">Эффективность цели</div>
          <div className="text-xs text-dim">
            проработана {g.effectiveness_done} из {g.effectiveness_total}
          </div>
        </div>
        <button onClick={() => setOpen(!open)} className="shrink-0 text-xs text-dim">
          {open ? "свернуть" : "пункты"}
        </button>
      </div>

      {left > 0 && (
        <button onClick={() => setWizard(true)}
          className="mt-2.5 w-full rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent">
          Проработать — осталось {left}
        </button>
      )}

      {open && (
        <div className="mt-3 flex flex-col gap-3">
          {checklistGroups().map(({ group, items }) => (
            <section key={group}>
              <h4 className="mb-1.5 text-[11px] uppercase tracking-wide text-dim">
                {GROUP_TITLES[group]}
              </h4>
              <div className="flex flex-col gap-1.5">
                {items.map((def) => (
                  <ChecklistItem key={def.key} def={def} goal={g}
                    done={notes.get(def.key)?.done ?? false}
                    note={notes.get(def.key)?.note ?? ""}
                    onGoal={applyGoal}
                    expanded={expanded === def.key}
                    onToggle={() => setExpanded(expanded === def.key ? null : def.key)} />
                ))}
              </div>
            </section>
          ))}
        </div>
      )}

      {(g.sphere || g.year_vision || g.quarter_milestone || g.week_target) && (
        <div className="mt-3 flex flex-col gap-0.5 border-t border-line pt-2 text-xs text-dim">
          {g.sphere && <span>сфера: {g.sphere}</span>}
          {g.year_vision && <span>год: {g.year_vision}</span>}
          {g.quarter_milestone && <span>квартал: {g.quarter_milestone}</span>}
          {g.week_target && <span>неделя: {g.week_target}</span>}
        </div>
      )}

      <button onClick={() => setSettings(true)}
        className="mt-2 text-xs text-dim hover:text-ink">Настройки цели</button>

      {settings && (
        <GoalModal goal={g} onClose={() => {
          setSettings(false);
          qc.invalidateQueries({ queryKey: key });
        }} />
      )}
      {wizard && (
        <GoalWizard goal={g} onGoal={applyGoal} onClose={() => setWizard(false)} />
      )}
    </div>
  );
}
