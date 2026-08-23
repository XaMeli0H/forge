// Порядок карточек в колонке — зеркало api/app/board_order.py.
// Доска рисует перенос оптимистично, до ответа сервера. Если клиент и сервер
// считают итоговый порядок по-разному, карточка встанет не туда и вернётся на
// место только после перезагрузки — поэтому набор тестов у обоих одинаковый
// (см. boardOrder.test.ts и tests/test_board_order.py).

function clamp(index: number, high: number): number {
  return Math.max(0, Math.min(index, high));
}

/** Переставить элемент внутри списка. toIndex — позиция в итоговом списке. */
export function moveWithin<T>(items: T[], item: T, toIndex: number): T[] {
  if (!items.includes(item)) return [...items];
  const rest = items.filter((x) => x !== item);
  const at = clamp(toIndex, rest.length);
  return [...rest.slice(0, at), item, ...rest.slice(at)];
}

/** Перенести элемент из одного списка в другой. Исходные массивы не меняются. */
export function moveAcross<T>(src: T[], dst: T[], item: T, toIndex: number): [T[], T[]] {
  if (!src.includes(item)) return [[...src], [...dst]];
  const newSrc = src.filter((x) => x !== item);
  const newDst = [...dst];
  newDst.splice(clamp(toIndex, newDst.length), 0, item);
  return [newSrc, newDst];
}
