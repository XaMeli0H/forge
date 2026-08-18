import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type GoalT, type PocketT } from "../api/client";
import { parseAmountInput } from "../lib/money";
import { errText } from "../lib/errText";
import { QUESTIONS, verdict, type FilterAnswers } from "../lib/goalFilter";
import GoalFilterDialog from "./GoalFilterDialog";

const ALL_YES: FilterAnswers = {
  has_score: true, long_horizon: true, matches_values: true, uses_top_talents: true,
};

/** Ответы фильтра на момент открытия формы: новая цель стартует с дефолтных
 * «да», существующая — с реально сохранённых (GoalOut отдаёт их поштучно). */
function loadFilterAnswers(goal: GoalT | null): FilterAnswers {
  return goal ? {
    has_score: goal.filter_has_score, long_horizon: goal.filter_long_horizon,
    matches_values: goal.filter_matches_values, uses_top_talents: goal.filter_uses_top_talents,
  } : ALL_YES;
}

export default function GoalModal({ goal, onClose }: { goal: GoalT | null; onClose: () => void }) {
  const qc = useQueryClient();
  const pockets = useQuery({ queryKey: ["pockets"], queryFn: () => api.get<PocketT[]>("/pockets") });
  const [title, setTitle] = useState(goal?.title ?? "");
  const [sphere, setSphere] = useState(goal?.sphere ?? "");
  const [yearVision, setYearVision] = useState(goal?.year_vision ?? "");
  const [quarterMilestone, setQuarterMilestone] = useState(goal?.quarter_milestone ?? "");
  const [weekTarget, setWeekTarget] = useState(goal?.week_target ?? "");
  const [altPaths, setAltPaths] = useState<string[]>(goal?.alt_paths ?? []);
  const [amount, setAmount] = useState(
    goal && goal.target_minor !== null ? String(goal.target_minor / 100).replace(".", ",") : "");
  const [currency, setCurrency] = useState(goal?.currency ?? "EUR");
  const [pocketId, setPocketId] = useState(goal?.pocket_id ?? "");
  // Ручное «накоплено» имеет смысл только без копилки — с копилкой прогресс считает бэкенд.
  const [saved, setSaved] = useState(goal && !goal.pocket_id ? String(goal.saved_minor / 100).replace(".", ",") : "");
  const [dueDate, setDueDate] = useState(goal?.due_date ?? "");
  const [note, setNote] = useState(goal?.note ?? "");
  const [err, setErr] = useState("");
  // Фильтр 4 вопросов (§4.4 — «создание/редактирование цели»): тумблеры
  // пересматриваемы и при правке существующей цели, не только при создании.
  const [filterAnswers, setFilterAnswers] = useState<FilterAnswers>(() => loadFilterAnswers(goal));
  // Снимок ответов на момент открытия формы — отдельно от filterAnswers и
  // никогда не меняется после монтирования (см. attemptSave). Нужен, чтобы
  // отличить «правлю опечатку в заметке, тумблеры не трогал» от «пересмотрел
  // ответ»: у уже принятой «вне фильтра» цели правка любого другого поля не
  // должна каждый раз требовать нового «Беру осознанно» — гейт пересраба-
  // тывает только когда решение действительно меняется.
  const [initialFilterAnswers] = useState<FilterAnswers>(() => loadFilterAnswers(goal));
  const [showFilterDialog, setShowFilterDialog] = useState(false);

  const pocketOptions = (pockets.data ?? []).filter(p => p.name !== "Не распределено");

  const done = () => {
    qc.invalidateQueries({ queryKey: ["goals"] });
    qc.invalidateQueries({ queryKey: ["summary"] });
    onClose();
  };
  const buildBody = (overrideConscious: boolean) => {
    const base = {
      title, sphere: sphere.trim(), year_vision: yearVision.trim(),
      quarter_milestone: quarterMilestone.trim(), week_target: weekTarget.trim(),
      alt_paths: altPaths.map(p => p.trim()).filter(Boolean),
      // Цель не обязана быть денежной — пустая сумма означает target_minor: null.
      target_minor: amount.trim() ? parseAmountInput(amount) : null,
      due_date: dueDate || null, pocket_id: pocketId || null, note,
      // Фильтр шлём и при создании, и при редактировании — PATCH умеет
      // сливать частичный filter с сохранённым, но раз тумблеры уже
      // подгружены целиком (см. filterAnswers выше), шлём полный набор.
      filter: { ...filterAnswers, override_conscious: overrideConscious },
    };
    // saved_minor шлём только без копилки: иначе перезатрём поле, которое всё равно не показывается
    // (и не станем парсить оставшийся в стейте текст скрытого поля).
    const body = pocketId ? base : { ...base, saved_minor: saved.trim() ? parseAmountInput(saved) : 0 };
    return goal ? body : { ...body, currency };
  };
  const save = useMutation({
    mutationFn: (overrideConscious: boolean) =>
      goal ? api.patch(`/goals/${goal.id}`, buildBody(overrideConscious)) : api.post("/goals", buildBody(overrideConscious)),
    onSuccess: done,
    onError: (e: Error) => setErr(errText(e.message)),
  });
  const finish = useMutation({
    mutationFn: () => api.post(`/goals/${goal!.id}/done`),
    onSuccess: done, onError: (e: Error) => setErr(errText(e.message)),
  });
  const del = useMutation({
    mutationFn: () => api.del(`/goals/${goal!.id}`),
    onSuccess: done, onError: (e: Error) => setErr(errText(e.message)),
  });

  // Диалог приговора — только когда ответы реально пересмотрены в этом
  // открытии формы (изменились относительно initialFilterAnswers) и итог
  // проваленный. Не трогал тумблеры — сохраняем как есть, даже если цель уже
  // была «вне фильтра»: это не новое решение, а обычная правка другого поля,
  // и пере-спрашивать «Беру осознанно» на каждый чих незачем (было найдено
  // ревью: правка заметки у давно принятой цели требовала подтверждения
  // заново — то же самое до бесконечности при любой мелкой правке).
  const attemptSave = () => {
    setErr("");
    const changed = QUESTIONS.some(q => filterAnswers[q.key] !== initialFilterAnswers[q.key]);
    if (changed && verdict(filterAnswers).failed.length > 0) { setShowFilterDialog(true); return; }
    // overrideConscious не трогаем задним числом: раз ответы не пересматривались
    // в этом сеансе, шлём то, что уже было сохранено (для новой цели — false,
    // но ALL_YES и так не проваливает фильтр, так что это не используется).
    save.mutate(goal?.filter_override_conscious ?? false);
  };

  const field = "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60 disabled:opacity-50";
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 md:items-center" onClick={onClose}>
      <div className="w-full max-w-md rounded-t-2xl border border-line bg-srf-over p-4 pb-[max(1rem,env(safe-area-inset-bottom))] max-h-[90dvh] overflow-y-auto md:rounded-2xl" onClick={e => e.stopPropagation()}>
        <h2 className="mb-3 text-base font-semibold">{goal ? "Цель" : "Новая цель"}</h2>
        <div className="flex flex-col gap-2.5">
          <input className={field} placeholder="Название" value={title} onChange={e => setTitle(e.target.value)} />
          {/* Каскад §4.5: сфера → видение года → веха квартала → цель недели
              → альтернативные пути. Экран цели показывает его же вертикально,
              сверху вниз (см. GoalCard в Goals.tsx). */}
          <input className={field} placeholder="Сфера, напр. Финансы, Тело, Бизнес"
            value={sphere} onChange={e => setSphere(e.target.value)} />
          <input className={field} placeholder="Видение года, напр. полгода расходов на счету"
            value={yearVision} onChange={e => setYearVision(e.target.value)} />
          <input className={field} placeholder="Веха квартала"
            value={quarterMilestone} onChange={e => setQuarterMilestone(e.target.value)} />
          <input className={field} placeholder="Цель недели"
            value={weekTarget} onChange={e => setWeekTarget(e.target.value)} />
          <div className="flex flex-col gap-1.5">
            <span className="text-xs text-dim">Альтернативные пути</span>
            {altPaths.map((p, i) => (
              <div key={i} className="flex gap-2">
                <input className={`${field} flex-1 min-w-0`} value={p}
                  placeholder={`Путь ${i + 1}`} aria-label={`Альтернативный путь ${i + 1}`}
                  onChange={e => setAltPaths(a => a.map((x, j) => j === i ? e.target.value : x))} />
                <button type="button" className="shrink-0 rounded-lg border border-line px-2.5 text-sm text-dim"
                  onClick={() => setAltPaths(a => a.filter((_, j) => j !== i))}>×</button>
              </div>
            ))}
            <button type="button" className="self-start rounded-lg border border-line px-3 py-1.5 text-xs text-dim"
              onClick={() => setAltPaths(a => [...a, ""])}>+ путь</button>
            <span className="text-xs text-dim">минимум два альтернативных пути — какой эффективнее?</span>
          </div>
          <div className="flex gap-2">
            <input className={`${field} flex-1 min-w-0`} placeholder="Сумма цели (необязательно), напр. 1000,00" value={amount}
              onChange={e => setAmount(e.target.value)} inputMode="decimal" />
            <select className="w-24 shrink-0 rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60 disabled:opacity-50"
              value={currency} onChange={e => setCurrency(e.target.value)} disabled={!!goal}>
              <option value="EUR">EUR</option>
              <option value="UAH">UAH</option>
            </select>
          </div>
          <select className={field} value={pocketId} onChange={e => setPocketId(e.target.value)}>
            <option value="">— без копилки —</option>
            {pocketOptions.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
          {pocketId ? (
            <div className="-mt-1.5 text-xs text-dim">прогресс считается по балансу копилки</div>
          ) : (
            <input className={field} placeholder="Накоплено, напр. 250,00" value={saved}
              onChange={e => setSaved(e.target.value)} inputMode="decimal" />
          )}
          <label className="text-xs text-dim">
            Срок (пусто — бессрочно)
            <input className={`${field} mt-1`} type="date" value={dueDate} onChange={e => setDueDate(e.target.value)} />
          </label>
          <input className={field} placeholder="Заметка" value={note} onChange={e => setNote(e.target.value)} />
          {/* §4.4 — «создание/редактирование цели»: тумблеры доступны и при
              правке, с подгруженными сохранёнными ответами (см. filterAnswers). */}
          <div className="rounded-lg border border-line p-3">
            <div className="mb-2 text-xs font-medium text-dim">Фильтр цели (§4.4)</div>
            <div className="flex flex-col gap-2">
              {QUESTIONS.map(q => (
                <div key={q.key} className="flex items-center justify-between gap-2 text-sm">
                  <span className="flex-1">{q.text}</span>
                  <div className="flex shrink-0 overflow-hidden rounded-lg border border-line text-xs">
                    <button type="button"
                      className={`px-2 py-1 ${filterAnswers[q.key] ? "bg-accent-dim text-accent" : "text-dim"}`}
                      onClick={() => setFilterAnswers(a => ({ ...a, [q.key]: true }))}>да</button>
                    <button type="button"
                      className={`px-2 py-1 ${!filterAnswers[q.key] ? "bg-neg/20 text-neg" : "text-dim"}`}
                      onClick={() => setFilterAnswers(a => ({ ...a, [q.key]: false }))}>нет</button>
                  </div>
                </div>
              ))}
            </div>
          </div>
          {/* Пока открыт диалог приговора, форма скрыта под затемнением —
              ошибку показываем внутри самого диалога (см. ниже), а не тут,
              иначе текст физически невидим за оверлеем. */}
          {err && !showFilterDialog && <div className="text-sm text-neg">{err}</div>}
          <div className="mt-1 flex flex-wrap gap-2">
            {goal && goal.status !== "done" && (
              <button className="rounded-lg border border-accent/40 px-3 py-2 text-sm text-accent" disabled={finish.isPending}
                onClick={() => finish.mutate()}>Выполнена</button>
            )}
            {goal && (
              <button className="rounded-lg border border-neg/40 px-3 py-2 text-sm text-neg" disabled={del.isPending}
                onClick={() => { if (confirm("Удалить цель? Копилка и её деньги останутся.")) del.mutate(); }}>Удалить</button>
            )}
            <button className="ml-auto rounded-lg border border-line px-3 py-2 text-sm text-dim" onClick={onClose}>Отмена</button>
            <button className="rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
              disabled={!title.trim() || !yearVision.trim() || save.isPending}
              onClick={attemptSave}>Сохранить</button>
          </div>
        </div>
      </div>
      {showFilterDialog && (
        <GoalFilterDialog answers={filterAnswers} pending={save.isPending} error={err}
          onCancel={() => { setShowFilterDialog(false); setErr(""); }}
          onOverride={() => save.mutate(true)} />
      )}
    </div>
  );
}
