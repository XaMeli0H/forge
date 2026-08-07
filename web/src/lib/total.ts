import type { Summary } from "../api/client";

export function netTotal(summary: Pick<Summary, "balance_base_minor" | "investments">): number {
  return summary.balance_base_minor + (summary.investments?.value_base_minor ?? 0);
}
