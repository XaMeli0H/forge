// Срок карточки: «сегодня», «завтра», «14 сен», «просрочено».
// Логика переехала из удалённого экрана «Задачи» — там она была локальной
// и непокрытой, а на доске срок показывается в трёх видах сразу.

const MONTHS_SHORT = [
  "янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек",
];

/** Локальный день в формате YYYY-MM-DD. Не toISOString(): UTC-сдвиг вечером
 *  даёт «завтра» и срок начинает врать на полдня. */
export function localDay(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function dueLabel(due: string, today: string = localDay(new Date())): string {
  if (due === today) return "сегодня";
  const tomorrow = new Date(`${today}T00:00:00`);
  tomorrow.setDate(tomorrow.getDate() + 1);
  if (due === localDay(tomorrow)) return "завтра";
  const yesterday = new Date(`${today}T00:00:00`);
  yesterday.setDate(yesterday.getDate() - 1);
  if (due === localDay(yesterday)) return "вчера";
  return `${Number(due.slice(8, 10))} ${MONTHS_SHORT[Number(due.slice(5, 7)) - 1] ?? ""}`;
}

/** Выполненная карточка не просрочена, даже если срок давно прошёл: красным
 *  подсвечивают то, с чем ещё надо что-то делать. */
export function isOverdue(due: string | null, done: boolean, today: string = localDay(new Date())): boolean {
  return due !== null && !done && due < today;
}
