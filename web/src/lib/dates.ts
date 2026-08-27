const MONTHS = [
  "января", "февраля", "марта", "апреля", "мая", "июня",
  "июля", "августа", "сентября", "октября", "ноября", "декабря",
];

/** «14 августа» — короткая подпись дня. Сегодня и вчера называем словами. */
export function dayLabel(iso: string): string {
  const day = iso.slice(0, 10);
  const today = new Date().toISOString().slice(0, 10);
  const yest = new Date(Date.now() - 864e5).toISOString().slice(0, 10);
  if (day === today) return "Сегодня";
  if (day === yest) return "Вчера";
  return `${Number(day.slice(8))} ${MONTHS[Number(day.slice(5, 7)) - 1]}`;
}

export function groupByDay<T extends { occurred_at: string }>(items: T[]) {
  const byDay = new Map<string, T[]>();
  for (const it of items) {
    const day = it.occurred_at.slice(0, 10);
    (byDay.get(day) ?? byDay.set(day, []).get(day)!).push(it);
  }
  return [...byDay.entries()]
    .sort((a, b) => b[0].localeCompare(a[0]))
    .map(([day, list]) => ({ day, label: dayLabel(day), items: list }));
}
