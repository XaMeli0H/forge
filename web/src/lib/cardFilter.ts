// Фильтры плоского списка карточек: сборка строки запроса и её человеческое
// описание для шапки. Отдельно от компонентов, потому что одна и та же
// фильтрация питает «Список», «Все задачи» и «Календарь», а собранный
// запрос — ещё и ключ кэша react-query.

export type CardFilter = {
  q?: string;
  boardId?: string;
  goalId?: string;
  labelId?: string;
  priority?: string;
  dueBefore?: string;
  done?: boolean;
  archived?: boolean;
};

const PRIORITY_LABEL: Record<string, string> = {
  low: "низкий приоритет",
  med: "средний приоритет",
  high: "высокий приоритет",
  none: "без приоритета",
};

/** Строка запроса для GET /cards. Пустой фильтр даёт пустую строку. */
export function buildCardQuery(f: CardFilter): string {
  const p = new URLSearchParams();
  if (f.q?.trim()) p.set("q", f.q.trim());
  if (f.boardId) p.set("board_id", f.boardId);
  if (f.goalId) p.set("goal_id", f.goalId);
  if (f.labelId) p.set("label_id", f.labelId);
  if (f.priority) p.set("priority", f.priority);
  if (f.dueBefore) p.set("due_before", f.dueBefore);
  if (f.done !== undefined) p.set("done", String(f.done));
  // archived=false — умолчание сервера, гонять его в каждом запросе незачем.
  if (f.archived) p.set("archived", "true");
  const s = p.toString();
  return s ? `?${s}` : "";
}

/** Короткая подпись под шапкой: что именно сейчас отфильтровано. */
export function describeFilter(f: CardFilter, labelName?: string): string {
  const parts: string[] = [];
  if (f.q?.trim()) parts.push(`«${f.q.trim()}»`);
  if (labelName) parts.push(`метка ${labelName}`);
  if (f.priority) parts.push(PRIORITY_LABEL[f.priority] ?? f.priority);
  if (f.done === true) parts.push("выполненные");
  if (f.done === false) parts.push("невыполненные");
  if (f.dueBefore) parts.push(`срок до ${f.dueBefore}`);
  if (f.archived) parts.push("из архива");
  return parts.join(" · ");
}

/** Есть ли хоть один активный фильтр — от этого зависит кнопка «Сбросить». */
export function hasActiveFilter(f: CardFilter): boolean {
  return Boolean(f.q?.trim() || f.labelId || f.priority || f.dueBefore
    || f.done !== undefined || f.archived);
}
