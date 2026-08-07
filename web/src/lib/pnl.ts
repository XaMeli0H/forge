export function pnl(cost: number, value: number): { abs: number; pct: number } {
  const abs = value - cost;
  const pct = cost ? (abs / cost) * 100 : 0;
  return { abs, pct };
}
