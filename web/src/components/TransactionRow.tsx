import type { CategoryT, Tx } from "../api/client";
import { formatMinor } from "../lib/money";

/** `subtitle` перебивает подпись под названием: внутри своей же категории
 * повторять её имя незачем, там полезнее дата. */
export default function TransactionRow({ tx, cats, onClick, subtitle }: {
  tx: Tx; cats: Map<string, CategoryT>; onClick: () => void; subtitle?: string;
}) {
  const cat = tx.category_id ? cats.get(tx.category_id) : undefined;
  const muted = tx.kind !== "regular";
  const icon = tx.kind === "transfer" ? "⇄" : tx.kind === "debt" ? "⚖" : (cat?.icon ?? "▫️");
  return (
    <button onClick={onClick}
      className={`flex w-full items-center gap-3 border-t border-line/60 px-4 py-2.5 text-left hover:bg-srf2/60 ${muted ? "opacity-60" : ""}`}>
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-line bg-srf2 text-sm">
        {icon}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium">{tx.merchant || cat?.name || "Без названия"}</span>
        <span className="block text-xs text-dim">{subtitle ?? cat?.name ?? "Без категории"}</span>
      </span>
      <span className="text-right">
        <span className={`block text-sm font-semibold ${tx.amount_minor < 0 ? "text-neg" : "text-accent"}`}>
          {formatMinor(tx.amount_minor, tx.currency)}
        </span>
        {tx.currency !== "EUR" && (
          <span className="block text-[11px] text-dim">≈ {formatMinor(tx.amount_base_minor, "EUR")}</span>
        )}
      </span>
    </button>
  );
}
