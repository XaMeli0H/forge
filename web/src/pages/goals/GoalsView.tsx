import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, type GoalT } from "../../api/client";
import { formatMinor } from "../../lib/money";
import Celebration from "../../components/Celebration";
import GoalModal from "../../components/GoalModal";
import ChecklistWizard from "../../components/goal/ChecklistWizard";
import { goalPath } from "../../lib/nav";

function plural(n: number): string {
  const t = n % 100;
  if (t >= 11 && t <= 14) return "дней";
  const o = n % 10;
  if (o === 1) return "день";
  if (o >= 2 && o <= 4) return "дня";
  return "дней";
}

function dueText(days: number | null): string {
  if (days === null) return "без срока";
  if (days < 0) return "просрочена";
  if (days === 0) return "сегодня";
  return `через ${days} ${plural(days)}`;
}

function GoalCard({ g, onWork }: { g: GoalT; onWork: () => void }) {
  const overdue = g.status !== "done" && g.days_left !== null && g.days_left < 0;
  const statusText = <span className={overdue ? "text-neg" : ""}>{g.status === "done" ? "выполнена" : dueText(g.days_left)}</span>;
  const left = g.checklist_total - g.checklist_done;
  // Карточка — не ссылка целиком: внутри живёт кнопка «Проработать», а
  // кнопка внутри ссылки читается экранным диктором как один непонятный
  // элемент и теряет тап в части браузеров.
  return (
    <div className={`flex w-full flex-col rounded-xl border bg-srf px-4 py-3 text-left ${overdue ? "border-neg/50" : "border-line"} ${g.status === "done" ? "opacity-50" : ""}`}>
    <Link to={goalPath(g.id)} className="flex flex-col text-left hover:text-accent">
      <span className="flex justify-between gap-2 text-sm">
        <span className="flex items-center gap-1.5 font-medium">
          {g.title}
          {/* Бейдж «вне фильтра» — факт о самих ответах на 4 вопроса §4.4, не
              блокировка: серый, а не красный, никакой оценки не выносит. */}
          {g.out_of_filter && (
            <span className="rounded-full border border-line bg-srf2 px-1.5 py-0.5 text-[10px] font-normal text-dim">
              вне фильтра
            </span>
          )}
        </span>
        {g.target_minor !== null && (
          <span className="shrink-0 font-semibold">{formatMinor(g.saved_minor, g.currency).replace("+", "")} <span className="font-normal text-dim">из {formatMinor(g.target_minor, g.currency).replace("+", "")}</span></span>
        )}
      </span>
      {g.pct !== null ? (
        <>
          <span className="mt-1.5 h-1 overflow-hidden rounded bg-srf2"><span className="block h-full bg-accent/70" style={{ width: `${g.pct}%` }} /></span>
          <span className="mt-1 text-xs text-dim">
            {g.pct}% · осталось {formatMinor(g.remaining_minor ?? 0, g.currency).replace("+", "")} · {statusText}
          </span>
        </>
      ) : (
        <span className="mt-1 text-xs text-dim">{statusText}</span>
      )}
      {/* Сфера + каскад §4.5 вертикально сверху вниз: год → квартал → неделя.
          Раньше сфера вводилась в форме, но нигде не показывалась — видна
          была только при повторном открытии формы редактирования. */}
      {(g.sphere || g.year_vision || g.quarter_milestone || g.week_target) && (
        <span className="mt-1.5 flex flex-col gap-0.5 text-xs text-dim">
          {g.sphere && <span>сфера: {g.sphere}</span>}
          {g.year_vision && <span>год: {g.year_vision}</span>}
          {g.quarter_milestone && <span>квартал: {g.quarter_milestone}</span>}
          {g.week_target && <span>неделя: {g.week_target}</span>}
        </span>
      )}
      {g.pocket_name && <span className="mt-0.5 text-xs text-dim">копилка {g.pocket_name}</span>}
      {g.stale && <span className="mt-0.5 text-xs text-neg">Цель без движения 3 недели — она ещё та?</span>}
    </Link>

    {/* Проработка запускается прямо отсюда: ходить ради неё на экран цели —
        лишний шаг, из-за которого её попросту не находили. */}
    <div className="mt-2 flex items-center gap-2 border-t border-line pt-2">
      <span className="text-xs text-dim">
        проработана {g.checklist_done} из {g.checklist_total}
      </span>
      {left > 0 && g.status !== "done" && (
        <button onClick={onWork}
          className="ml-auto rounded-lg bg-accent-dim px-3 py-1.5 text-xs font-semibold text-accent">
          Проработать — осталось {left}
        </button>
      )}
    </div>
    </div>
  );
}

export default function Goals() {
  const qc = useQueryClient();
  const goals = useQuery({ queryKey: ["goals"], queryFn: () => api.get<GoalT[]>("/goals") });
  const [modal, setModal] = useState<"new" | null>(null);
  const [workingId, setWorkingId] = useState<string | null>(null);
  const [celebrating, setCelebrating] = useState(false);
  const items = goals.data ?? [];
  // Мастер работает с целью из списка: список — единственный источник, и
  // отдельный запрос за той же целью только добавил бы второе состояние.
  const working = items.find((g) => g.id === workingId) ?? null;

  const applyGoal = (fresh: GoalT) => {
    qc.setQueryData<GoalT[]>(["goals"], (old) =>
      old?.map((g) => (g.id === fresh.id ? fresh : g)) ?? old);
    qc.setQueryData(["goal", fresh.id], fresh);
  };

  return (
    <div>
      <div className="mb-3 flex justify-end md:max-w-xl">
        <button onClick={() => setModal("new")} className="rounded-lg bg-accent-dim px-3 py-1.5 text-sm font-semibold text-accent">+ Цель</button>
      </div>
      <div className="flex flex-col gap-2 md:max-w-xl">
        {items.map(g => <GoalCard key={g.id} g={g} onWork={() => setWorkingId(g.id)} />)}
        {items.length === 0 && <p className="text-sm text-dim">пусто</p>}
      </div>
      {modal && <GoalModal goal={null} onClose={() => setModal(null)} />}
      {working && (
        <ChecklistWizard goal={working} onGoal={applyGoal}
          onCompleted={() => setCelebrating(true)}
          onClose={() => setWorkingId(null)} />
      )}
      {/* Плашка живёт вне мастера: «Готово» закрывает его, и вместе с ним
          исчезла бы плашка, которую никто не успел увидеть. */}
      {celebrating && (
        <Celebration text="Цель проработана: 17 из 17"
          onDone={() => setCelebrating(false)} />
      )}
    </div>
  );
}
