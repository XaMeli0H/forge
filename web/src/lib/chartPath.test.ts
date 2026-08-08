import { describe, expect, it } from "vitest";
import { buildPath, type ChartPoint } from "./chartPath";

const POINTS: ChartPoint[] = [
  { at: "2026-01-01", value_base_minor: 100000 },
  { at: "2026-02-01", value_base_minor: 50000 },
  { at: "2026-03-01", value_base_minor: 150000 },
];

function coordsOf(path: string): [number, number][] {
  const nums = path.match(/-?\d+(\.\d+)?/g) ?? [];
  const out: [number, number][] = [];
  for (let i = 0; i < nums.length - 1; i += 2) out.push([Number(nums[i]), Number(nums[i + 1])]);
  return out;
}

describe("buildPath", () => {
  it("на 3 точках даёт корректный масштаб (min/max) и непустые line/area", () => {
    const r = buildPath(POINTS, 300, 100);
    expect(r.min).toBe(50000);
    expect(r.max).toBe(150000);
    expect(r.line).not.toBe("");
    expect(r.area).not.toBe("");
    expect(r.line.startsWith("M")).toBe(true);
    expect(r.area.endsWith("Z")).toBe(true);
  });

  it("монотонный масштаб: точка с большим значением выше (меньший y) точки с меньшим", () => {
    const r = buildPath(POINTS, 300, 100);
    const coords = coordsOf(r.line);
    expect(coords).toHaveLength(3);
    // индекс 1 — минимум (50000), индекс 2 — максимум (150000)
    expect(coords[1][1]).toBeGreaterThan(coords[0][1]); // мин ниже (больший y)
    expect(coords[2][1]).toBeLessThan(coords[0][1]); // макс выше (меньший y)
  });

  it("держит координаты в пределах viewBox с учётом паддинга", () => {
    const r = buildPath(POINTS, 300, 100, 10);
    const coords = coordsOf(r.line);
    for (const [x, y] of coords) {
      expect(x).toBeGreaterThanOrEqual(10);
      expect(x).toBeLessThanOrEqual(290);
      expect(y).toBeGreaterThanOrEqual(10);
      expect(y).toBeLessThanOrEqual(90);
    }
  });

  it("экспонирует координаты последней точки для маркера", () => {
    const r = buildPath(POINTS, 300, 100);
    expect(r.lastX).not.toBeNull();
    expect(r.lastY).not.toBeNull();
  });

  it("пустой вход → безопасные пустые строки", () => {
    const r = buildPath([], 300, 100);
    expect(r).toEqual({ line: "", area: "", costLine: "", min: 0, max: 0, lastX: null, lastY: null });
  });

  it("один элемент → безопасные пустые строки, min/max равны значению", () => {
    const r = buildPath([{ at: "2026-01-01", value_base_minor: 42000 }], 300, 100);
    expect(r.line).toBe("");
    expect(r.area).toBe("");
    expect(r.min).toBe(42000);
    expect(r.max).toBe(42000);
    expect(r.lastX).toBeNull();
    expect(r.lastY).toBeNull();
  });

  it("плоская линия (все значения равны) не делится на ноль", () => {
    const flat: ChartPoint[] = [
      { at: "2026-01-01", value_base_minor: 1000 },
      { at: "2026-02-01", value_base_minor: 1000 },
      { at: "2026-03-01", value_base_minor: 1000 },
    ];
    const r = buildPath(flat, 300, 100);
    expect(r.line).not.toBe("");
    expect(Number.isFinite(r.lastY)).toBe(true);
  });

  it("без cost_base_minor у точек costLine пустой, а value-путь как раньше", () => {
    const r = buildPath(POINTS, 300, 100);
    expect(r.costLine).toBe("");
    expect(r.line).toBe(buildPath(POINTS, 300, 100).line);
    expect(r.min).toBe(50000);
    expect(r.max).toBe(150000);
  });

  it("масштаб по объединённому диапазону value∪cost: cost ниже value — обе линии в границах viewBox", () => {
    const withCost: ChartPoint[] = [
      { at: "2026-01-01", value_base_minor: 100000, cost_base_minor: 20000 },
      { at: "2026-02-01", value_base_minor: 150000, cost_base_minor: 25000 },
      { at: "2026-03-01", value_base_minor: 120000, cost_base_minor: 30000 },
    ];
    const r = buildPath(withCost, 300, 100, 10);
    // объединённый диапазон: min по cost (20000), max по value (150000)
    expect(r.min).toBe(20000);
    expect(r.max).toBe(150000);
    expect(r.costLine).not.toBe("");
    expect(r.costLine.startsWith("M")).toBe(true);

    for (const coords of [coordsOf(r.line), coordsOf(r.costLine)]) {
      for (const [x, y] of coords) {
        expect(x).toBeGreaterThanOrEqual(10);
        expect(x).toBeLessThanOrEqual(290);
        expect(y).toBeGreaterThanOrEqual(10);
        expect(y).toBeLessThanOrEqual(90);
      }
    }
  });

  it("cost_base_minor задан только у части точек — costLine строится по доступным точкам без падения", () => {
    const partial: ChartPoint[] = [
      { at: "2026-01-01", value_base_minor: 100000, cost_base_minor: 40000 },
      { at: "2026-02-01", value_base_minor: 110000 },
      { at: "2026-03-01", value_base_minor: 120000, cost_base_minor: 45000 },
    ];
    const r = buildPath(partial, 300, 100);
    expect(r.costLine).not.toBe("");
    const coords = coordsOf(r.costLine);
    expect(coords).toHaveLength(2);
  });
});
