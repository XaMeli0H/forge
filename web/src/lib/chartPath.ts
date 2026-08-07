export type ChartPoint = { at: string; value_base_minor: number };

export type ChartPaths = {
  /** SVG path `d` для линии стоимости */
  line: string;
  /** SVG path `d` для заливки под линией (замкнут до нижнего края) */
  area: string;
  /** минимум и максимум исходных значений (без паддинга масштаба) */
  min: number;
  max: number;
  /** координаты последней точки — для маркера/подписи */
  lastX: number | null;
  lastY: number | null;
};

const EMPTY: ChartPaths = { line: "", area: "", min: 0, max: 0, lastX: null, lastY: null };

function round(n: number): number {
  return Math.round(n * 100) / 100;
}

/**
 * Строит SVG-пути для графика капитала по точкам {at, value_base_minor}.
 *
 * Y масштабируется по min/max значений с небольшим паддингом (10% диапазона),
 * чтобы линия не касалась верхнего/нижнего края. X — равномерно по индексу
 * точки (не по реальной дате — интервалы могут быть неравномерными, но для
 * лёгкого спарклайна это ожидаемое упрощение).
 *
 * Пустой вход и вход из одной точки не дают линии/заливки (нечего вести) —
 * возвращаются безопасные пустые строки.
 */
export function buildPath(points: ChartPoint[], w: number, h: number, pad = 8): ChartPaths {
  if (points.length === 0) return { ...EMPTY };

  const values = points.map(p => p.value_base_minor);
  const min = Math.min(...values);
  const max = Math.max(...values);

  if (points.length === 1) {
    return { line: "", area: "", min, max, lastX: null, lastY: null };
  }

  const range = max - min || 1;
  const yPad = range * 0.1;
  const scaledMin = min - yPad;
  const scaledMax = max + yPad;
  const scaledRange = scaledMax - scaledMin || 1;

  const innerW = Math.max(w - pad * 2, 0);
  const innerH = Math.max(h - pad * 2, 0);
  const xStep = innerW / (points.length - 1);

  const coords = values.map((v, i) => {
    const x = pad + i * xStep;
    const y = pad + innerH - ((v - scaledMin) / scaledRange) * innerH;
    return [x, y] as const;
  });

  const line = coords.map(([x, y], i) => `${i === 0 ? "M" : "L"}${round(x)},${round(y)}`).join(" ");

  const bottomY = pad + innerH;
  const [firstX] = coords[0];
  const [lastX, lastY] = coords[coords.length - 1];
  const area = `${line} L${round(lastX)},${round(bottomY)} L${round(firstX)},${round(bottomY)} Z`;

  return { line, area, min, max, lastX: round(lastX), lastY: round(lastY) };
}
