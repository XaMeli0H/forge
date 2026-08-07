import type { Investment } from "../api/client";

/** true, если среди позиций есть авто-приценённая (price_source=auto) без даты
 * цены или с ценой старше ttlMs. Позиции с ручной ценой игнорируются. */
export function needsRefresh(items: Investment[], ttlMs: number, now: number): boolean {
  return items.some(inv => {
    if (inv.price_source !== "auto") return false;
    if (!inv.last_priced_at) return true;
    return now - new Date(inv.last_priced_at).getTime() > ttlMs;
  });
}
