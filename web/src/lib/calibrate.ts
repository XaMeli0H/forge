import type { AccountT, Summary } from "../api/client";
import { parseAmountInput } from "./money";

export type CalibRow = { id: string; name: string; currency: string; balance_minor: number };
/** Банк (или наличные) со своими копилками. `total_minor` — то, что показывает
 *  банковское приложение: копилки в приложении лежат отдельными счетами. */
export type CalibGroup = { head: CalibRow; pockets: CalibRow[]; total_minor: number };

const UNATTRIBUTED = "__unattributed__";

export function buildGroups(accounts: AccountT[], balances: Summary["accounts"]): CalibGroup[] {
  const balanceOf = new Map(balances.map(b => [b.id, b.balance_minor]));
  const row = (a: AccountT): CalibRow => ({
    id: a.id,
    name: a.name === UNATTRIBUTED ? "Не распределено" : a.name,
    currency: a.currency,
    balance_minor: balanceOf.get(a.id) ?? 0,
  });
  // Порядок берём как есть: /accounts уже отсортирован по имени средствами БД,
  // а ru-локаль в JS раскладывает кириллицу и латиницу иначе — страница «Счета»
  // тогда шла бы в другом порядке, чем эта.
  return accounts
    .filter(a => !a.parent_account_id)
    .map(row)
    .map(head => {
      const pockets = accounts
        .filter(a => a.parent_account_id === head.id)
        .map(row)
        // служебная очередь атрибуции: пока пуста — калибровать в ней нечего
        .filter(p => p.name !== "Не распределено" || p.balance_minor !== 0);
      return {
        head,
        pockets,
        total_minor: head.balance_minor + pockets.reduce((s, p) => s + p.balance_minor, 0),
      };
    });
}

/** Введённый остаток в минорных единицах. `null` — пусто или не число.
 *  Минус разрешён: счёт может уйти в минус. */
export function parseActual(text: string): number | null {
  const s = text.trim();
  if (!s) return null;
  const neg = s.startsWith("-") || s.startsWith("−");
  try {
    const minor = parseAmountInput(neg ? s.slice(1) : s);
    return neg ? -minor : minor;
  } catch {
    return null;
  }
}

export function isInvalid(text: string): boolean {
  return text.trim() !== "" && parseActual(text) === null;
}

/** Разница «по факту минус в приложении». `null` — строку не трогали. */
export function diffOf(row: CalibRow, drafts: Record<string, string>): number | null {
  const actual = parseActual(drafts[row.id] ?? "");
  return actual === null ? null : actual - row.balance_minor;
}

export function pendingItems(
  groups: CalibGroup[], drafts: Record<string, string>,
): { account_id: string; actual_balance_minor: number }[] {
  const rows = groups.flatMap(g => [g.head, ...g.pockets]);
  return rows.flatMap(r => {
    const diff = diffOf(r, drafts);
    return diff === null || diff === 0
      ? []
      : [{ account_id: r.id, actual_balance_minor: r.balance_minor + diff }];
  });
}
