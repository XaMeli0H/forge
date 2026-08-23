// Какую доску открыть при заходе в «Цели».
// Запоминаем последнюю: доска — это рабочее место, и каждый раз выбирать её
// заново утомительно. Само чтение localStorage отделено от выбора, чтобы
// выбор можно было покрыть тестом.

const KEY = "forge:last-board";

export function readLastBoard(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    // Приватный режим Safari умеет запрещать localStorage — это не повод
    // ронять весь раздел.
    return null;
  }
}

export function writeLastBoard(id: string): void {
  try {
    localStorage.setItem(KEY, id);
  } catch {
    /* см. выше */
  }
}

/** Доска, которую надо открыть: запомненная, иначе первая, иначе никакой. */
export function pickBoard<T extends { id: string }>(boards: T[], last: string | null): T | null {
  if (boards.length === 0) return null;
  return boards.find((b) => b.id === last) ?? boards[0];
}
