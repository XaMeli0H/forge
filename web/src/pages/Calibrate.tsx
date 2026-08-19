import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type AccountT, type Summary } from "../api/client";
import { type CalibRow, buildGroups, diffOf, isInvalid, pendingItems } from "../lib/calibrate";
import { formatMinor } from "../lib/money";
import { errText } from "../lib/errText";

const field = "w-32 rounded-lg border bg-srf2 px-2.5 py-1.5 text-sm outline-none focus:border-accent/60";

function Row({ row, draft, onDraft, indent }: {
  row: CalibRow; draft: string; onDraft: (v: string) => void; indent?: boolean;
}) {
  const diff = diffOf(row, { [row.id]: draft });
  const bad = isInvalid(draft);
  return (
    <div className={`flex flex-wrap items-center gap-x-3 gap-y-1.5 py-2 ${indent ? "pl-5" : ""}`}>
      <span className="text-sm">{indent && <span className="text-dim">◇ </span>}{row.name}</span>
      <span className="text-sm text-dim">
        {formatMinor(row.balance_minor, row.currency).replace("+", "")}
      </span>
      <input
        className={`${field} ml-auto ${bad ? "border-neg" : "border-line"}`}
        placeholder="по факту" inputMode="decimal" value={draft}
        onChange={e => onDraft(e.target.value)}
        aria-label={`Фактический остаток: ${row.name}`}
      />
      <span className={`w-24 shrink-0 text-right text-sm ${
        diff === null || diff === 0 ? "text-dim" : diff > 0 ? "text-accent" : "text-neg"}`}>
        {diff === null ? "" : diff === 0 ? "сходится" : formatMinor(diff, row.currency)}
      </span>
    </div>
  );
}

export default function Calibrate() {
  const qc = useQueryClient();
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api.get<AccountT[]>("/accounts") });
  const summary = useQuery({ queryKey: ["summary"], queryFn: () => api.get<Summary>("/summary") });
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [err, setErr] = useState("");
  const [applied, setApplied] = useState<number | null>(null);

  const groups = buildGroups(accounts.data ?? [], summary.data?.accounts ?? []);
  const items = pendingItems(groups, drafts);

  const apply = useMutation({
    mutationFn: () => api.post<{ applied: { account_id: string; delta_minor: number }[] }>(
      "/accounts/calibrate", { items }),
    onSuccess: r => {
      setDrafts({});
      setErr("");
      setApplied(r.applied.filter(a => a.delta_minor !== 0).length);
      qc.invalidateQueries({ queryKey: ["summary"] });
      qc.invalidateQueries({ queryKey: ["accounts"] });
      qc.invalidateQueries({ queryKey: ["pockets"] });
      qc.invalidateQueries({ queryKey: ["transactions"] });
    },
    onError: (e: Error) => { setErr(errText(e.message)); setApplied(null); },
  });

  const setDraft = (id: string, v: string) => {
    setApplied(null);
    setDrafts(d => ({ ...d, [id]: v }));
  };

  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-1 text-lg font-semibold">Калибровка</h1>
      <p className="mb-4 max-w-xl text-xs text-dim">
        Впиши фактические остатки — разница закроется служебной операцией «Калибровка».
        В «потрачено» она не попадёт. Пустые поля не трогаются.
      </p>

      <div className="flex max-w-xl flex-col gap-3">
        {groups.map(g => (
          <div key={g.head.id} className="rounded-xl border border-line bg-srf px-4 py-2">
            <Row row={g.head} draft={drafts[g.head.id] ?? ""} onDraft={v => setDraft(g.head.id, v)} />
            {g.pockets.map(p => (
              <Row key={p.id} row={p} draft={drafts[p.id] ?? ""} onDraft={v => setDraft(p.id, v)} indent />
            ))}
            {g.pockets.length > 0 && (
              <div className="border-t border-line pt-1.5 pb-1 text-xs text-dim">
                с копилками: {formatMinor(g.total_minor, g.head.currency).replace("+", "")}
                {" — "}это и показывает банк
              </div>
            )}
          </div>
        ))}

        {err && <div className="text-sm text-neg">{err}</div>}
        {applied !== null && (
          <div className="text-sm text-accent">
            {applied === 0 ? "Всё сходилось — ничего не меняли." : `Готово, поправлено счетов: ${applied}.`}
          </div>
        )}

        <button
          className="self-start rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
          disabled={items.length === 0 || apply.isPending} onClick={() => apply.mutate()}
        >Применить{items.length > 0 && ` (${items.length})`}</button>
      </div>
    </div>
  );
}
