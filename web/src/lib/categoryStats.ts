import type { Tx } from "../api/client";
export type CategoryStatItem = {
  category_id: string | null;
  name: string | null;
  icon: string;
  spent_base_minor: number;
  prev_spent_base_minor: number;
};

export type CategoryRow = {
  key: string;
  name: string;
  icon: string;
  /** Положительное = потрачено. В минус уходит, если компенсаций пришло больше трат. */
  spend_minor: number;
  prev_spend_minor: number;
  /** Положительное = в этом месяце потрачено больше, чем в прошлом. */
  delta_minor: number;
  /** Доля в трате месяца, 0..100. */
  share_pct: number;
};

export const NO_CATEGORY = "Без категории";
const NO_CATEGORY_ICON = "🗂";

export function rankCategories(items: CategoryStatItem[]): {
  rows: CategoryRow[]; total_minor: number; prev_total_minor: number;
} {
  // Траты в базе отрицательные — переворачиваем знак один раз здесь, дальше по
  // экрану идут привычные положительные суммы.
  // Вычитание из нуля, а не унарный минус: -0 просачивался бы дальше по экрану.
  const spend = items.map(i => ({
    item: i,
    spend_minor: 0 - i.spent_base_minor,
    prev_spend_minor: 0 - i.prev_spent_base_minor,
  }));
  const total_minor = spend.reduce((s, x) => s + x.spend_minor, 0);
  const prev_total_minor = spend.reduce((s, x) => s + x.prev_spend_minor, 0);

  const rows = spend
    .map(({ item, spend_minor, prev_spend_minor }) => ({
      key: item.category_id ?? "none",
      name: item.name ?? NO_CATEGORY,
      icon: item.icon || NO_CATEGORY_ICON,
      spend_minor,
      prev_spend_minor,
      delta_minor: spend_minor - prev_spend_minor,
      share_pct: total_minor > 0 ? Math.max(0, Math.round((spend_minor / total_minor) * 100)) : 0,
    }))
    .sort((a, b) => b.spend_minor - a.spend_minor);

  return { rows, total_minor, prev_total_minor };
}

/** Тратой считается то же, что и в `spent_expr()` (api/app/stats.py): обычный
 * расход и компенсация с любым знаком. Переводы, долговые проводки и доходы —
 * не траты. Разойдётся с бэкендом — сумма раскрытых строк перестанет сходиться
 * с числом в шапке категории. */
export function isSpendTx(tx: Tx): boolean {
  return tx.kind === "compensation" || (tx.kind === "regular" && tx.amount_base_minor < 0);
}

/** Операции категории за месяц, крупные траты сверху. `key` — как у `CategoryRow`:
 * id категории либо `"none"` для операций без категории. */
export function txsForCategory(txs: Tx[], key: string): Tx[] {
  return txs
    .filter(t => isSpendTx(t) && (t.category_id ?? "none") === key)
    .sort((a, b) => (0 - b.amount_base_minor) - (0 - a.amount_base_minor));
}
