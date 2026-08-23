import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { errText } from "../lib/errText";
import { useEscape } from "../lib/useEscape";
import type { MetricT } from "../lib/metrics";

// Форма метрики. Заводится либо из пункта «Measurable» в проработке цели —
// тогда сразу привязывается к ней, — либо со списка метрик в настройках.
//
// Метрика хранит одно текущее значение, без истории: по §4.2 это табло
// «ты против соперника», а не график.

const FIELD =
  "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60 disabled:opacity-50";

export default function MetricModal({ metric, onClose, onCreated }: {
  metric: MetricT | null;
  onClose: () => void;
  /** Вызывается после создания — так цель узнаёт, к чему привязываться. */
  onCreated?: (metricId: string) => void;
}) {
  useEscape(onClose);
  const qc = useQueryClient();
  const auto = metric?.source === "finance_auto";

  const [title, setTitle] = useState(metric?.title ?? "");
  const [unit, setUnit] = useState(metric?.unit ?? "");
  const [direction, setDirection] =
    useState<MetricT["direction"]>(metric?.direction ?? "higher_wins");
  const [rivalLabel, setRivalLabel] = useState(metric?.rival_label ?? "таргет");
  const [rivalValue, setRivalValue] = useState(metric?.rival_value ?? "");
  const [myValue, setMyValue] = useState(metric?.my_value ?? "");
  const [err, setErr] = useState("");

  const done = () => {
    qc.invalidateQueries({ queryKey: ["metrics"] });
    qc.invalidateQueries({ queryKey: ["goals"] });
    onClose();
  };
  const fail = (e: Error) => setErr(errText(e.message));

  const save = useMutation({
    mutationFn: async () => {
      const body = {
        title: title.trim(), unit: unit.trim(), direction,
        rival_label: rivalLabel.trim(),
        rival_value: rivalValue.trim() || null,
        my_value: myValue.trim() || null,
      };
      if (metric) {
        // У авто-метрики значение и часть полей считает расчёт — шлём только
        // то, что ей вообще можно править, иначе получим 400.
        return api.patch<MetricT>(`/metrics/${metric.id}`, auto
          ? { title: body.title, rival_label: body.rival_label }
          : body);
      }
      const created = await api.post<MetricT>("/metrics", body);
      onCreated?.(created.id);
      return created;
    },
    onSuccess: done, onError: fail,
  });

  const remove = useMutation({
    mutationFn: () => api.del(`/metrics/${metric!.id}`),
    onSuccess: done, onError: fail,
  });
  const hide = useMutation({
    mutationFn: () => api.patch(`/metrics/${metric!.id}`, { is_active: false }),
    onSuccess: done, onError: fail,
  });

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 md:items-center"
      onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}
        className="max-h-[90dvh] w-full max-w-md overflow-y-auto rounded-t-2xl border border-line bg-srf-over p-4 pb-[max(1rem,env(safe-area-inset-bottom))] md:rounded-2xl">
        <h2 className="mb-3 text-base font-semibold">
          {metric ? "Метрика" : "Новая метрика"}
        </h2>

        <div className="flex flex-col gap-2.5">
          <input className={FIELD} value={title} onChange={(e) => setTitle(e.target.value)}
            placeholder="Название, напр. Минуты в Busuu за неделю" />

          <div className="flex gap-2">
            <label className="min-w-0 flex-1 text-xs text-dim">
              Единица
              <input className={`${FIELD} mt-1`} value={unit} disabled={auto}
                onChange={(e) => setUnit(e.target.value)} placeholder="мин" />
            </label>
            <label className="min-w-0 flex-1 text-xs text-dim">
              Сейчас
              <input className={`${FIELD} mt-1`} value={myValue} inputMode="decimal"
                disabled={auto} onChange={(e) => setMyValue(e.target.value)}
                placeholder="70" />
            </label>
          </div>

          <div className="flex items-center justify-between gap-2">
            <span className="text-xs text-dim">Что считается победой</span>
            <div className="flex shrink-0 overflow-hidden rounded-lg border border-line text-xs">
              <button type="button" disabled={auto}
                className={`px-2 py-1 ${direction === "higher_wins" ? "bg-accent-dim text-accent" : "text-dim"} disabled:opacity-50`}
                onClick={() => setDirection("higher_wins")}>больше</button>
              <button type="button" disabled={auto}
                className={`px-2 py-1 ${direction === "lower_wins" ? "bg-accent-dim text-accent" : "text-dim"} disabled:opacity-50`}
                onClick={() => setDirection("lower_wins")}>меньше</button>
            </div>
          </div>

          <div className="rounded-lg border border-line p-3">
            <div className="mb-2 text-xs font-medium text-dim">Соперник</div>
            <div className="flex gap-2">
              <input className={`${FIELD} flex-1 min-w-0`} value={rivalValue}
                inputMode="decimal" disabled={auto}
                onChange={(e) => setRivalValue(e.target.value)} placeholder="105" />
              <input className={`${FIELD} flex-1 min-w-0`} value={rivalLabel}
                onChange={(e) => setRivalLabel(e.target.value)} placeholder="таргет" />
            </div>
            <div className="mt-1 text-xs text-dim">
              число и подпись — «соперник 105 мин (таргет)»
            </div>
          </div>

          {auto && (
            <div className="text-xs text-dim">
              Значение и единица этой метрики считаются из операций — правится
              только название и подпись соперника.
            </div>
          )}
          {err && <div className="text-sm text-neg">{err}</div>}

          <div className="mt-1 flex flex-wrap gap-2">
            {metric && !auto && (
              <button className="rounded-lg border border-neg/40 px-3 py-2 text-sm text-neg"
                disabled={remove.isPending}
                onClick={() => { if (confirm("Удалить метрику?")) remove.mutate(); }}>
                Удалить
              </button>
            )}
            {metric && auto && (
              <button className="rounded-lg border border-line px-3 py-2 text-sm text-dim"
                disabled={hide.isPending} onClick={() => hide.mutate()}>Скрыть</button>
            )}
            <button className="ml-auto rounded-lg border border-line px-3 py-2 text-sm text-dim"
              onClick={onClose}>Отмена</button>
            <button disabled={!title.trim() || save.isPending}
              className="rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
              onClick={() => save.mutate()}>Сохранить</button>
          </div>
        </div>
      </div>
    </div>
  );
}
