import type { Investment } from "../api/client";

/** true, если у позиции задан порог алерта и текущая цена достигла/превысила его. */
export function alertTriggered(inv: Investment): boolean {
  return (
    inv.alert_price_minor != null &&
    inv.unit_price_minor != null &&
    inv.unit_price_minor >= inv.alert_price_minor
  );
}
