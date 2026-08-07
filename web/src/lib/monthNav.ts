const MONTH_RE = /^(\d{4})-(\d{2})$/;

/**
 * Сдвигает `'YYYY-MM'` на `delta` месяцев (может быть отрицательным),
 * корректно перенося год через границы декабрь↔январь.
 */
export function shiftMonth(ym: string, delta: number): string {
  const m = MONTH_RE.exec(ym);
  if (!m) throw new Error(`некорректный месяц: ${ym}`);
  const year = Number(m[1]);
  const month = Number(m[2]) - 1; // 0-based
  const total = year * 12 + month + delta;
  const newYear = Math.floor(total / 12);
  const newMonth = ((total % 12) + 12) % 12;
  return `${newYear}-${String(newMonth + 1).padStart(2, "0")}`;
}

/** Текущий месяц как `'YYYY-MM'`; принимает `now` явно — для тестируемости. */
export function currentMonth(now: Date): string {
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}
