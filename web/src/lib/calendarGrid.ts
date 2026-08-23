// Сетка месяца для календарного вида. Недели с понедельника — как принято
// в приложении и как ожидает глаз в русском интерфейсе.
//
// Отдельный модуль, потому что арифметика дат — место, где ошибки не видны
// глазом: високосный февраль, месяц на шесть недель, переход через год.

import { localDay } from "./dueDate";

export type GridDay = { date: string; inMonth: boolean };

/** Недели месяца, каждая — семь дней с понедельника по воскресенье. */
export function monthGrid(year: number, month: number): GridDay[][] {
  const first = new Date(year, month - 1, 1);
  // getDay(): 0 — воскресенье. Сдвигаем к понедельнику как началу недели.
  const shift = (first.getDay() + 6) % 7;
  const start = new Date(year, month - 1, 1 - shift);

  const weeks: GridDay[][] = [];
  const cursor = new Date(start);
  // Месяц занимает пять недель, но иногда шесть (например, когда 1-е —
  // воскресенье). Идём, пока не вышли за месяц целиком.
  while (true) {
    const week: GridDay[] = [];
    for (let i = 0; i < 7; i++) {
      week.push({ date: localDay(cursor), inMonth: cursor.getMonth() === month - 1 });
      cursor.setDate(cursor.getDate() + 1);
    }
    weeks.push(week);
    if (week[6].inMonth === false && weeks.length >= 4 && cursor.getMonth() !== month - 1) break;
  }
  return weeks;
}

export const MONTH_NAMES = [
  "январь", "февраль", "март", "апрель", "май", "июнь",
  "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь",
];

export const WEEKDAY_SHORT = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"];

/** Предыдущий и следующий месяц без ручной возни с переходом через год. */
export function shiftMonth(year: number, month: number, by: number): [number, number] {
  const d = new Date(year, month - 1 + by, 1);
  return [d.getFullYear(), d.getMonth() + 1];
}
