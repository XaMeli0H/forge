import { useMemo } from "react";
import { buildPath, type ChartPoint } from "../lib/chartPath";
import { maskMoney } from "../lib/mask";

const W = 600;
const H = 200;
const PAD = 12;
const GRID_FRACTIONS = [0.25, 0.5, 0.75];

function formatAxisDate(iso: string): string {
  // "YYYY-MM-DD" -> "ДД.ММ"
  const day = iso.slice(8, 10);
  const month = iso.slice(5, 7);
  return `${day}.${month}`;
}

export default function CapitalChart({ points, hideBalance }: {
  points: ChartPoint[];
  hideBalance: boolean;
}) {
  const { line, area, lastX, lastY } = useMemo(() => buildPath(points, W, H, PAD), [points]);

  if (points.length === 0) {
    return (
      <div className="flex min-h-[220px] max-w-3xl items-center justify-center rounded-xl border border-line bg-srf p-4 text-center">
        <span className="text-sm text-dim">нет данных за период</span>
      </div>
    );
  }

  const first = points[0];
  const last = points[points.length - 1];
  const mid = points.length > 2 ? points[Math.floor((points.length - 1) / 2)] : null;
  const lastLabel = maskMoney(last.value_base_minor, "EUR", hideBalance).replace("+", "");

  return (
    <div className="max-w-3xl rounded-xl border border-line bg-srf p-4">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <span className="text-xs text-dim">последнее значение</span>
        <span className="text-sm font-semibold text-ink">{lastLabel}</span>
      </div>

      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="h-[160px] w-full"
        preserveAspectRatio="none"
        role="img"
        aria-label={`График капитала, последнее значение ${lastLabel}`}
      >
        {GRID_FRACTIONS.map(f => (
          <line
            key={f}
            x1={PAD}
            x2={W - PAD}
            y1={H * f}
            y2={H * f}
            className="stroke-line"
            strokeWidth={1}
          />
        ))}

        {area && <path d={area} className="fill-accent" fillOpacity={0.1} stroke="none" />}

        {line && (
          <path
            d={line}
            fill="none"
            className="stroke-accent"
            strokeWidth={2}
            strokeLinejoin="round"
            strokeLinecap="round"
          />
        )}

        {lastX != null && lastY != null && (
          <>
            <circle cx={lastX} cy={lastY} r={6} className="fill-srf" />
            <circle cx={lastX} cy={lastY} r={4} className="fill-accent" />
          </>
        )}
      </svg>

      <div className="mt-1 flex justify-between text-[10px] text-dim">
        <span>{formatAxisDate(first.at)}</span>
        {mid && <span>{formatAxisDate(mid.at)}</span>}
        <span>{formatAxisDate(last.at)}</span>
      </div>
    </div>
  );
}
