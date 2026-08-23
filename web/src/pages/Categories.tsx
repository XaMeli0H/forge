import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type AccountT, type CategoryT, type DebtT, type Tx } from "../api/client";
import { AppIcon } from "../components/AppIcon";
import MonthYearPicker from "../components/MonthYearPicker";
import TransactionRow from "../components/TransactionRow";
import TxModal from "../components/TxModal";
import { dayLabel } from "../lib/dates";
import { rankCategories, txsForCategory, type CategoryRow, type CategoryStatItem } from "../lib/categoryStats";
import { currentMonth } from "../lib/monthNav";
import { formatMinor } from "../lib/money";

type Stats = { month: string; items: CategoryStatItem[] };

function Row({ row, open, onToggle, txs, loading, cats, onPick }: {
  row: CategoryRow; open: boolean; onToggle: () => void;
  txs: Tx[]; loading: boolean; cats: Map<string, CategoryT>; onPick: (tx: Tx) => void;
}) {
  const grew = row.delta_minor > 0;
  return (
    <div className="overflow-hidden rounded-xl border border-line bg-srf">
      <button onClick={onToggle} aria-expanded={open} className="w-full px-4 py-3 text-left hover:bg-srf2/40">
        <div className="flex items-baseline justify-between gap-2">
          <span className="text-sm font-medium">
            <span className="mr-1.5">{row.icon}</span>{row.name}
          </span>
          <span className="flex items-baseline gap-1.5">
            <span className="text-sm font-semibold">
              {formatMinor(row.spend_minor, "EUR").replace("+", "")}
            </span>
            <AppIcon name="chevron"
              className={`size-3.5 self-center text-dim transition-transform ${open ? "rotate-180" : ""}`} />
          </span>
        </div>
        <div className="mt-1.5 h-1 overflow-hidden rounded bg-srf2">
          <span className="block h-full bg-accent/70" style={{ width: `${row.share_pct}%` }} />
        </div>
        <div className="mt-1 flex justify-between text-xs text-dim">
          <span>{row.share_pct}%</span>
          {row.delta_minor === 0
            ? <span>как в прошлом месяце</span>
            : <span className={grew ? "text-neg" : "text-accent"}>
                {grew ? "+" : "−"}{formatMinor(Math.abs(row.delta_minor), "EUR").replace("+", "")} к прошлому
              </span>}
        </div>
      </button>
      {open && (
        <div className="border-t border-line/60">
          {loading
            ? <p className="px-4 py-3 text-xs text-dim">загрузка…</p>
            : txs.length === 0
            ? <p className="px-4 py-3 text-xs text-dim">В этом месяце операций не было</p>
            : txs.map(t => (
                <TransactionRow key={t.id} tx={t} cats={cats} onClick={() => onPick(t)}
                  subtitle={dayLabel(t.occurred_at)} />
              ))}
        </div>
      )}
    </div>
  );
}

export default function Categories() {
  const [ym, setYm] = useState(() => currentMonth(new Date()));
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [modal, setModal] = useState<Tx | null>(null);

  const stats = useQuery({
    queryKey: ["stats-categories", ym],
    queryFn: () => api.get<Stats>(`/stats/categories?month=${ym}`),
  });
  // Операции и справочники нужны только раскрытой карточке — до первого тапа
  // экран остаётся тем же одним запросом, что и раньше.
  const drilldown = open.size > 0;
  const txs = useQuery({
    queryKey: ["transactions", ym],
    queryFn: () => api.get<Tx[]>(`/transactions?month=${ym}`),
    enabled: drilldown,
  });
  const cats = useQuery({
    queryKey: ["categories"], queryFn: () => api.get<CategoryT[]>("/categories"), enabled: drilldown,
  });
  const accounts = useQuery({
    queryKey: ["accounts"], queryFn: () => api.get<AccountT[]>("/accounts"), enabled: drilldown,
  });
  const debts = useQuery({
    queryKey: ["debts"], queryFn: () => api.get<DebtT[]>("/debts"), enabled: drilldown,
  });
  const catMap = useMemo(() => new Map((cats.data ?? []).map(c => [c.id, c])), [cats.data]);

  const { rows, total_minor, prev_total_minor } = rankCategories(stats.data?.items ?? []);
  const totalDelta = total_minor - prev_total_minor;

  const toggle = (key: string) => setOpen(prev => {
    const next = new Set(prev);
    if (!next.delete(key)) next.add(key);
    return next;
  });
  // Смена месяца: раскрытые карточки схлопываем — под тем же ключом там уже
  // другие операции, и открытая простыня чужих трат только путает.
  const changeMonth = (next: string) => { setOpen(new Set()); setYm(next); };

  return (
    <div>
      {/* Заголовок и паддинг общие для раздела «Финансы» — рисует Finance.tsx */}
      <div className="mb-4 md:max-w-xl">
        <MonthYearPicker value={ym} onChange={changeMonth} />
      </div>

      <div className="flex max-w-xl flex-col gap-2">
        <div className="rounded-xl border border-line bg-srf px-4 py-3">
          <div className="text-[10px] uppercase tracking-widest text-dim">Потрачено за месяц</div>
          <div className="mt-1 text-xl font-semibold">
            {formatMinor(total_minor, "EUR").replace("+", "")}
          </div>
          {rows.length > 0 && (
            <div className={`mt-0.5 text-xs ${totalDelta > 0 ? "text-neg" : "text-accent"}`}>
              {totalDelta === 0 ? "как в прошлом месяце" : (
                <>{totalDelta > 0 ? "+" : "−"}
                {formatMinor(Math.abs(totalDelta), "EUR").replace("+", "")} к прошлому месяцу</>
              )}
            </div>
          )}
        </div>

        {stats.isLoading && <p className="text-sm text-dim">загрузка…</p>}
        {stats.isError && <p className="text-sm text-neg">ошибка загрузки статистики</p>}
        {!stats.isLoading && !stats.isError && rows.length === 0 && (
          <p className="text-sm text-dim">В этом месяце трат не было</p>
        )}
        {rows.map(r => (
          <Row key={r.key} row={r} open={open.has(r.key)} onToggle={() => toggle(r.key)}
            txs={txsForCategory(txs.data ?? [], r.key)} loading={txs.isPending && drilldown}
            cats={catMap} onPick={setModal} />
        ))}
      </div>

      {modal && (
        <TxModal tx={modal} accounts={accounts.data ?? []} cats={cats.data ?? []}
          recent={txs.data ?? []} debts={(debts.data ?? []).filter(d => d.status === "open")}
          onClose={() => setModal(null)} restricted={modal.kind !== "regular"} />
      )}
    </div>
  );
}
