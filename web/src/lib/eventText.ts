// Человеческий текст события журнала. Отдельно от компонента, потому что
// формулировки — это содержание, а не вёрстка, и их стоит проверять тестом:
// «переместил» без «откуда → куда» превращает историю в бесполезный список.

import type { CardEventT } from "../api/client";

function dash(value: string | null | undefined): string {
  return value ? value : "—";
}

export function eventText(e: CardEventT): string {
  const p = e.payload ?? {};
  switch (e.kind) {
    case "created":
      return p.column ? `создана в «${p.column}»` : "создана";
    case "moved":
      return `перенесена: ${dash(p.from)} → ${dash(p.to)}`;
    case "renamed":
      return `переименована: ${dash(p.from)} → ${dash(p.to)}`;
    case "due_changed":
      return `срок: ${dash(p.from)} → ${dash(p.to)}`;
    case "priority_changed":
      return `приоритет: ${dash(p.from)} → ${dash(p.to)}`;
    case "done":
      return "выполнена";
    case "undone":
      return "возвращена в работу";
    case "archived":
      return "в архиве";
    case "unarchived":
      return "возвращена из архива";
    case "label_added":
      return `метка ${dash(p.label)} добавлена`;
    case "label_removed":
      return `метка ${dash(p.label)} снята`;
    case "comment_added":
      return "добавлен комментарий";
    default:
      // Неизвестный вид лучше показать как есть, чем спрятать: значит,
      // на сервере появилось событие, о котором фронт ещё не знает.
      return e.kind;
  }
}

/** Время события коротко: «14:35» сегодня, «14 сен» раньше. */
export function eventTime(iso: string, today: string): string {
  const day = iso.slice(0, 10);
  if (day === today) return iso.slice(11, 16);
  return `${Number(day.slice(8, 10))}.${day.slice(5, 7)}`;
}
