import { useMemo } from "react";
import { shiftMonth } from "../lib/monthNav";

const MONTHS = [
  "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
  "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
];

const YEAR_SPAN = 6; // текущий год ± YEAR_SPAN — диапазон в выпадашке (можно ввести любой другой)

export default function MonthYearPicker({ value, onChange }: {
  value: string; onChange: (ym: string) => void;
}) {
  const [year, month] = useMemo(() => {
    const [y, m] = value.split("-");
    return [Number(y), Number(m)];
  }, [value]);

  const years = useMemo(() => {
    const nowYear = new Date().getFullYear();
    const base = Math.max(year, nowYear);
    const list: number[] = [];
    for (let y = base - YEAR_SPAN; y <= base + YEAR_SPAN; y++) list.push(y);
    if (!list.includes(year)) list.push(year);
    return list.sort((a, b) => a - b);
  }, [year]);

  const setMonth = (m: number) => onChange(`${year}-${String(m).padStart(2, "0")}`);
  const setYear = (y: number) => onChange(`${y}-${String(month).padStart(2, "0")}`);

  return (
    <div className="flex items-center gap-1.5">
      <button
        type="button"
        aria-label="Предыдущий месяц"
        onClick={() => onChange(shiftMonth(value, -1))}
        className="rounded-lg border border-line bg-srf2 px-2 py-1 text-sm text-dim hover:text-ink"
      >
        ‹
      </button>

      <select
        aria-label="Месяц"
        value={month}
        onChange={e => setMonth(Number(e.target.value))}
        className="rounded-lg border border-line bg-srf px-2 py-1 text-sm text-ink outline-none"
      >
        {MONTHS.map((label, i) => (
          <option key={label} value={i + 1}>{label}</option>
        ))}
      </select>

      <select
        aria-label="Год"
        value={year}
        onChange={e => setYear(Number(e.target.value))}
        className="rounded-lg border border-line bg-srf px-2 py-1 text-sm text-ink outline-none"
      >
        {years.map(y => (
          <option key={y} value={y}>{y}</option>
        ))}
      </select>

      <button
        type="button"
        aria-label="Следующий месяц"
        onClick={() => onChange(shiftMonth(value, 1))}
        className="rounded-lg border border-line bg-srf2 px-2 py-1 text-sm text-dim hover:text-ink"
      >
        ›
      </button>
    </div>
  );
}
