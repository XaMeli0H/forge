import { rivalMarkPct, standing, type MetricT } from "../lib/metrics";

// Карточка формата §4.2.3 — «счёт», а не «состояние»: сравнение со
// соперником всегда на виду, а не только итоговый статус.
export default function MetricCard({ m }: { m: MetricT }) {
  const mark = rivalMarkPct(m.my_value, m.rival_value, m.direction);
  const state = standing(m);
  return (
    <div className={`rounded-xl border bg-srf p-3 ${m.is_green ? "border-accent/40" : "border-line"}`}>
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-sm font-medium">{m.title}</span>
        <span className={`text-xs ${m.is_green ? "text-accent" : state === "—" ? "text-dim" : "text-neg"}`}>
          {state}
        </span>
      </div>
      <div className="mt-1 flex items-baseline justify-between text-sm">
        <span className="font-semibold">
          ты {m.my_value === null ? "—" : `${m.my_value} ${m.unit}`}
        </span>
        <span className="text-dim">
          соперник {m.rival_value === null ? "—" : `${m.rival_value} ${m.unit}`}
          {m.rival_label && ` (${m.rival_label})`}
        </span>
      </div>
      <div className="relative mt-2 h-1.5 rounded bg-srf2">
        {/* Без значения (state === "—") заливка красится нейтрально, а не
            bg-neg/70: у m.is_green по умолчанию false для метрик без данных,
            и полоса выглядела как «проигрыш», хотя карточка ничего не
            измеряет — самый крупный цветовой элемент врал сильнее подписи. */}
        <span className={`block h-full rounded ${
          state === "—" ? "bg-srf2" : m.is_green ? "bg-accent/70" : "bg-neg/70"}`}
          style={{ width: "50%" }} />
        {state !== "—" && (
          <span className="absolute top-[-3px] h-3 w-0.5 bg-ink"
            style={{ left: `${mark}%`, transform: "translateX(-50%)" }} />
        )}
      </div>
      {m.hint && <div className="mt-1 text-xs text-dim">{m.hint}</div>}
    </div>
  );
}
