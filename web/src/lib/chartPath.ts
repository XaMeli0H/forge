export type ChartPoint = { at: string; value_base_minor: number; cost_base_minor?: number };

export type ChartPaths = {
  /** SVG path `d` для линии стоимости */
  line: string;
  /** SVG path `d` для заливки под линией (замкнут до нижнего края) */
  area: string;
  /** SVG path `d` для пунктирной линии «вложено» (пусто, если ни у одной точки нет cost_base_minor) */
  costLine: string;
  /** минимум и максимум исходных значений (без паддинга масштаба, по объединению value∪cost) */
  min: number;
  max: number;
  /** координаты последней точки — для маркера/подписи */
  lastX: number | null;
  lastY: number | null;
};

const EMPTY: ChartPaths = { line: "", area: "", costLine: "", min: 0, max: 0, lastX: null, lastY: null };

function round(n: number): number {
  return Math.round(n * 100) / 100;
}

/**
 * Строит SVG-пути для графика капитала по точкам {at, value_base_minor,
 * cost_base_minor?}.
 *
 * Y масштабируется по min/max значений с небольшим паддингом (10% диапазона),
 * чтобы линия не касалась верхнего/нижнего края. Если у точек есть
 * `cost_base_minor` (серия «вложено»), масштаб считается по ОБЪЕДИНЁННОМУ
 * диапазону value∪cost, чтобы обе линии были в одном масштабе — иначе линия
 * «вложено» рисуется в масштабе одной лишь стоимости и выглядит некорректно.
 * X — равномерно по индексу точки (не по реальной дате — интервалы могут
 * быть неравномерными, но для лёгкого спарклайна это ожидаемое упрощение).
 *
 * Пустой вход и вход из одной точки не дают линии/заливки (нечего вести) —
 * возвращаются безопасные пустые строки. Если ни у одной точки нет
 * `cost_base_minor`, `costLine` пустой, а масштаб/линия стоимости не меняются.
 */
export function buildPath(points: ChartPoint[], w: number, h: number, pad = 8): ChartPaths {
  if (points.length === 0) return { ...EMPTY };

  const values = points.map(p => p.value_base_minor);
  const costPoints = points
    .map((p, i) => ({ i, v: p.cost_base_minor }))
    .filter((p): p is { i: number; v: number } => p.v !== undefined);

  const allValues = costPoints.length > 0 ? [...values, ...costPoints.map(p => p.v)] : values;
  const min = Math.min(...allValues);
  const max = Math.max(...allValues);

  if (points.length === 1) {
    return { line: "", area: "", costLine: "", min, max, lastX: null, lastY: null };
  }

  const range = max - min || 1;
  const yPad = range * 0.1;
  const scaledMin = min - yPad;
  const scaledMax = max + yPad;
  const scaledRange = scaledMax - scaledMin || 1;

  const innerW = Math.max(w - pad * 2, 0);
  const innerH = Math.max(h - pad * 2, 0);
  const xStep = innerW / (points.length - 1);

  const xOf = (i: number) => pad + i * xStep;
  const yOf = (v: number) => pad + innerH - ((v - scaledMin) / scaledRange) * innerH;

  const coords = values.map((v, i) => [xOf(i), yOf(v)] as const);

  const line = coords.map(([x, y], i) => `${i === 0 ? "M" : "L"}${round(x)},${round(y)}`).join(" ");

  const bottomY = pad + innerH;
  const [firstX] = coords[0];
  const [lastX, lastY] = coords[coords.length - 1];
  const area = `${line} L${round(lastX)},${round(bottomY)} L${round(firstX)},${round(bottomY)} Z`;

  const costLine = costPoints
    .map(({ i, v }, idx) => `${idx === 0 ? "M" : "L"}${round(xOf(i))},${round(yOf(v))}`)
    .join(" ");

  return { line, area, costLine, min, max, lastX: round(lastX), lastY: round(lastY) };
}
