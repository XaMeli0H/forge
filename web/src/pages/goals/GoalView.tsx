import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, type BoardT, type GoalT } from "../../api/client";
import Celebration from "../../components/Celebration";
import GoalModal from "../../components/GoalModal";
import ChecklistItem from "../../components/goal/ChecklistItem";
import ChecklistWizard from "../../components/goal/ChecklistWizard";
import GoalTasks from "../../components/goal/GoalTasks";
import { GROUP_TITLES, checklistGroups } from "../../lib/goalChecklist";
import { boardPath } from "../../lib/nav";
import { errText } from "../../lib/errText";
import { formatMinor } from "../../lib/money";

// Экран цели: проработка по 17 пунктам, каскад и доски этой цели.
// Форма цели (GoalModal) осталась, но стала «Настройками» — она про поля,
// а этот экран про то, продумана ли цель.

export default function GoalView() {
  const { goalId = "" } = useParams();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [expanded, setExpanded] = useState<string | null>(null);
  const [settings, setSettings] = useState(false);
  const [wizard, setWizard] = useState(false);
  const [celebrating, setCelebrating] = useState(false);
  const [err, setErr] = useState("");

  const key = ["goal", goalId];
  const goal = useQuery({ queryKey: key, queryFn: () => api.get<GoalT>(`/goals/${goalId}`) });
  const boards = useQuery({
    queryKey: ["boards", goalId],
    queryFn: () => api.get<BoardT[]>(`/boards?goal_id=${goalId}`),
  });

  const applyGoal = (fresh: GoalT) => {
    qc.setQueryData(key, fresh);
    qc.invalidateQueries({ queryKey: ["goals"] });
  };
  const finish = useMutation({
    mutationFn: () => api.post<GoalT>(`/goals/${goalId}/done`),
    onSuccess: applyGoal,
    onError: (e: Error) => setErr(errText(e.message)),
  });

  const g = goal.data;
  if (goal.isPending) return <p className="text-sm text-dim">…</p>;
  if (!g) return <p className="text-sm text-neg">Цель не найдена</p>;

  const notes = new Map(g.checklist.map((i) => [i.key, i]));
  const pct = Math.round((g.checklist_done / g.checklist_total) * 100);

  return (
    <div className="md:max-w-2xl">
      <div className="mb-1 flex items-start justify-between gap-2">
        <h2 className="text-base font-semibold">{g.title}</h2>
        {g.out_of_filter && (
          <span className="shrink-0 rounded-full border border-line bg-srf2 px-1.5 py-0.5 text-[10px] text-dim">
            вне фильтра
          </span>
        )}
      </div>

      <div className="text-xs text-dim">
        проработана {g.checklist_done} из {g.checklist_total}
        {g.target_minor !== null && (
          <> · {formatMinor(g.saved_minor, g.currency).replace("+", "")} из{" "}
            {formatMinor(g.target_minor, g.currency).replace("+", "")}</>
        )}
      </div>
      <div className="mt-1.5 h-1 overflow-hidden rounded bg-srf2">
        <div className="h-full bg-accent/70" style={{ width: `${pct}%` }} />
      </div>

      {(g.sphere || g.year_vision || g.quarter_milestone || g.week_target) && (
        <div className="mt-3 flex flex-col gap-0.5 text-xs text-dim">
          {g.sphere && <span>сфера: {g.sphere}</span>}
          {g.year_vision && <span>год: {g.year_vision}</span>}
          {g.quarter_milestone && <span>квартал: {g.quarter_milestone}</span>}
          {g.week_target && <span>неделя: {g.week_target}</span>}
        </div>
      )}

      {g.checklist_done < g.checklist_total && (
        <button onClick={() => setWizard(true)}
          className="mt-3 w-full rounded-lg bg-accent-dim px-4 py-2.5 text-sm font-semibold text-accent">
          Проработать — осталось {g.checklist_total - g.checklist_done}
        </button>
      )}

      <div className="mt-4 flex flex-col gap-4">
        {checklistGroups().map(({ group, items }) => (
          <section key={group}>
            <h3 className="mb-1.5 text-[11px] uppercase tracking-wide text-dim">
              {GROUP_TITLES[group]}
            </h3>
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

      <GoalTasks goalId={g.id} />

      {/* Доски показываем, только когда их больше одной: одна доска — деталь,
          о которой думать незачем, задачи и так на этом экране. */}
      {(boards.data ?? []).length > 1 && (
        <div className="mt-4">
          <h3 className="mb-1.5 text-[11px] uppercase tracking-wide text-dim">Доски</h3>
          <div className="flex flex-col gap-1.5">
            {(boards.data ?? []).map((b) => (
              <Link key={b.id} to={boardPath(b.id)}
                className="rounded-lg border border-line bg-srf px-3 py-2 text-sm hover:border-accent/40">
                {b.name}
              </Link>
            ))}
          </div>
        </div>
      )}

      {err && <div className="mt-3 text-sm text-neg">{err}</div>}

      <div className="mt-4 flex flex-wrap gap-2">
        {g.status !== "done" && (
          <button className="rounded-lg border border-accent/40 px-3 py-2 text-sm text-accent"
            disabled={finish.isPending} onClick={() => finish.mutate()}>Выполнена</button>
        )}
        <button className="rounded-lg border border-line px-3 py-2 text-sm text-dim"
          onClick={() => setSettings(true)}>Настройки цели</button>
        <button className="ml-auto rounded-lg border border-line px-3 py-2 text-sm text-dim"
          onClick={() => navigate("/goals/goals")}>К списку</button>
      </div>

      {settings && (
        <GoalModal goal={g} onClose={() => {
          setSettings(false);
          qc.invalidateQueries({ queryKey: key });
        }} />
      )}
      {wizard && (
        <ChecklistWizard goal={g} onGoal={applyGoal}
          onCompleted={() => setCelebrating(true)}
          onClose={() => setWizard(false)} />
      )}
      {/* Плашка живёт здесь, а не в мастере: «Готово» закрывает мастер, и
          вместе с ним исчезла бы плашка, которую никто не успел увидеть. */}
      {celebrating && (
        <Celebration text={`Цель проработана: ${g.checklist_total} из ${g.checklist_total}`}
          onDone={() => setCelebrating(false)} />
      )}
    </div>
  );
}
