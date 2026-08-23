import { WEEKDAYS, formatRule, ruleKind, ruleWeekdays } from "../../lib/repeatRule";

// Настройка повтора. Правило собирается кнопками, а не вводится строкой:
// формат «weekly:mo,we,fr» человеку помнить незачем, а опечатка в нём молча
// отключила бы повтор.

const FIELD =
  "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60";

const KINDS: { kind: string; label: string; sample: string }[] = [
  { kind: "none", label: "не повторять", sample: "" },
  { kind: "daily", label: "каждый день", sample: "daily" },
  { kind: "every", label: "через N дней", sample: "every:3d" },
  { kind: "weekly", label: "по дням недели", sample: "weekly:mo" },
  { kind: "monthly", label: "числом месяца", sample: "monthly:1" },
  { kind: "yearly", label: "раз в год", sample: "yearly:01-01" },
];

export default function RepeatPicker({ rule, until, onChange }: {
  rule: string | null;
  until: string;
  onChange: (rule: string | null, until: string) => void;
}) {
  const kind = ruleKind(rule);
  const days = ruleWeekdays(rule);
  const everyN = kind === "every" ? Number(/^every:(\d+)d$/.exec(rule!)![1]) : 3;
  const monthDay = kind === "monthly" ? Number(/^monthly:(\d+)$/.exec(rule!)![1]) : 1;
  const yearDate = kind === "yearly" ? rule!.slice("yearly:".length) : "01-01";

  const toggleDay = (code: string) => {
    const next = days.includes(code) ? days.filter((d) => d !== code) : [...days, code];
    const ordered = WEEKDAYS.filter((d) => next.includes(d.code)).map((d) => d.code);
    // Сняли последний день — правила больше нет: «по дням недели», где не
    // выбран ни один день, не повторяется никогда.
    onChange(ordered.length ? `weekly:${ordered.join(",")}` : null, until);
  };

  return (
    <div className="rounded-lg border border-line p-3">
      <div className="mb-2 text-xs font-medium text-dim">Повтор</div>

      <div className="flex flex-wrap gap-1.5">
        {KINDS.map((k) => (
          <button key={k.kind} onClick={() => onChange(k.sample || null, until)}
            className={`rounded-full border px-2.5 py-1 text-xs ${
              kind === k.kind ? "border-accent/50 bg-accent-dim text-accent" : "border-line text-dim"}`}>
            {k.label}
          </button>
        ))}
      </div>

      {kind === "every" && (
        <label className="mt-2 block text-xs text-dim">
          Каждые N дней
          <input className={`${FIELD} mt-1`} inputMode="numeric" value={everyN}
            onChange={(e) => {
              const n = Number(e.target.value.replace(/\D/g, "")) || 1;
              onChange(`every:${n}d`, until);
            }} />
        </label>
      )}

      {kind === "weekly" && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {WEEKDAYS.map((d) => (
            <button key={d.code} onClick={() => toggleDay(d.code)}
              className={`size-9 rounded-lg border text-xs ${
                days.includes(d.code) ? "border-accent/50 bg-accent-dim text-accent" : "border-line text-dim"}`}>
              {d.label}
            </button>
          ))}
        </div>
      )}

      {kind === "monthly" && (
        <label className="mt-2 block text-xs text-dim">
          Число месяца
          <input className={`${FIELD} mt-1`} inputMode="numeric" value={monthDay}
            onChange={(e) => {
              const n = Math.min(31, Math.max(1, Number(e.target.value.replace(/\D/g, "")) || 1));
              onChange(`monthly:${n}`, until);
            }} />
          <span className="mt-1 block">
            31-е в коротком месяце сдвинется на последний день, а не пропустит месяц
          </span>
        </label>
      )}

      {kind === "yearly" && (
        <label className="mt-2 block text-xs text-dim">
          Дата (ММ-ДД)
          <input className={`${FIELD} mt-1`} value={yearDate} placeholder="03-08"
            onChange={(e) => onChange(`yearly:${e.target.value}`, until)} />
        </label>
      )}

      {kind !== "none" && (
        <>
          <label className="mt-2 block text-xs text-dim">
            Повторять до (пусто — бессрочно)
            <input className={`${FIELD} mt-1`} type="date" value={until}
              onChange={(e) => onChange(rule, e.target.value)} />
          </label>
          <div className="mt-1 text-xs text-dim">
            {formatRule(rule) || "правило не разобрано — повтор не сработает"}
          </div>
        </>
      )}
    </div>
  );
}
