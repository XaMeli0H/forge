import type { Investment, PocketT, Summary } from "../api/client";
import { netTotal } from "./total";
import { pnl } from "./pnl";

export type KpiTile = {
  label: string;
  minor: number;
  currency: string;
  pnl?: { abs: number; pct: number };
};

export type KpiKind = "capital" | "investments" | "investment" | "pocket" | "unknown";

export type KpiResult = {
  kind: KpiKind;
  tiles: KpiTile[];
  /** только для kind="capital" — справочная аннотация открытых долгов */
  debts?: { lentMinor: number; borrowedMinor: number };
  /** только для kind="investment" — найденная позиция (для карточки под графиком) */
  investment?: Investment;
  /** только для kind="pocket" — найденная копилка (для карточки под графиком) */
  pocket?: PocketT;
};

type SeriesPoint = { at: string; value_base_minor: number };

type KpiData = {
  summary?: Summary;
  investments?: Investment[];
  pockets?: PocketT[];
  series?: SeriesPoint[];
};

const EMPTY = (kind: KpiKind): KpiResult => ({ kind, tiles: [] });

/**
 * Строит KPI-плитки и вспомогательные данные для страницы «Обзор» по
 * выбранной сущности селектора (`capital` / `investments` / `investment:{id}`
 * / `pocket:{id}`).
 *
 * Чистая функция без React — легко покрыть тестами. Любые отсутствующие или
 * ещё не загруженные данные (undefined) и неизвестные/несовпадающие id дают
 * безопасный дефолт (пустой список тайлов), а не исключение.
 */
export function kpiForEntity(entity: string, data: KpiData): KpiResult {
  const { summary, investments, pockets, series } = data;

  if (entity === "capital") {
    const lastPoint = series && series.length > 0 ? series[series.length - 1] : undefined;
    const minor = lastPoint ? lastPoint.value_base_minor : summary ? netTotal(summary) : 0;
    const result: KpiResult = {
      kind: "capital",
      tiles: [{ label: "Капитал сейчас", minor, currency: "EUR" }],
    };
    if (summary?.debts) {
      result.debts = {
        lentMinor: summary.debts.lent_open_minor,
        borrowedMinor: summary.debts.borrowed_open_minor,
      };
    }
    return result;
  }

  if (entity === "investments") {
    const inv = summary?.investments;
    if (!inv) return EMPTY("investments");
    const { abs, pct } = pnl(inv.cost_base_minor, inv.value_base_minor);
    return {
      kind: "investments",
      tiles: [
        { label: "Вложено", minor: inv.cost_base_minor, currency: "EUR" },
        { label: "Сейчас", minor: inv.value_base_minor, currency: "EUR" },
        { label: "P&L", minor: abs, currency: "EUR", pnl: { abs, pct } },
      ],
    };
  }

  if (entity.startsWith("investment:")) {
    const id = entity.slice("investment:".length);
    const position = investments?.find(i => i.id === id);
    if (!position) return EMPTY("investment");
    const { abs, pct } = pnl(position.cost_minor, position.value_minor);
    return {
      kind: "investment",
      investment: position,
      tiles: [
        { label: "Вложено", minor: position.cost_minor, currency: position.currency },
        { label: "Сейчас", minor: position.value_minor, currency: position.currency },
        { label: "P&L", minor: abs, currency: position.currency, pnl: { abs, pct } },
      ],
    };
  }

  if (entity.startsWith("pocket:")) {
    const id = entity.slice("pocket:".length);
    const pocket = pockets?.find(p => p.id === id);
    if (!pocket) return EMPTY("pocket");
    return {
      kind: "pocket",
      pocket,
      tiles: [{ label: pocket.name, minor: pocket.balance_minor, currency: "EUR" }],
    };
  }

  return EMPTY("unknown");
}
