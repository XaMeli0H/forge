const MONTHS = [
  "января", "февраля", "марта", "апреля", "мая", "июня",
  "июля", "августа", "сентября", "октября", "ноября", "декабря",
];

export function groupByDay<T extends { occurred_at: string }>(items: T[]) {
  const byDay = new Map<string, T[]>();
  for (const it of items) {
    const day = it.occurred_at.slice(0, 10);
    (byDay.get(day) ?? byDay.set(day, []).get(day)!).push(it);
  }
  const today = new Date().toISOString().slice(0, 10);
  const yest = new Date(Date.now() - 864e5).toISOString().slice(0, 10);
  return [...byDay.entries()]
    .sort((a, b) => b[0].localeCompare(a[0]))
    .map(([day, list]) => ({
      day,
      label:
        day === today ? "Сегодня"
        : day === yest ? "Вчера"
        : `${Number(day.slice(8))} ${MONTHS[Number(day.slice(5, 7)) - 1]}`,
      items: list,
    }));
}
