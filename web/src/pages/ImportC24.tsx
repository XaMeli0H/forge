import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type AccountT, type ImportPreview, type PocketT, type Tx } from "../api/client";
import { formatMinor } from "../lib/money";

export default function ImportC24() {
  const qc = useQueryClient();
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api.get<AccountT[]>("/accounts") });
  const unattributed = useQuery({ queryKey: ["unattributed"], queryFn: () => api.get<Tx[]>("/transactions/unattributed") });
  const pockets = useQuery({ queryKey: ["pockets"], queryFn: () => api.get<PocketT[]>("/pockets") });
  const pocketOptions = (pockets.data ?? []).filter(p => p.name !== "Не распределено");
  const [choice, setChoice] = useState<Record<string, string>>({});
  const attribute = useMutation({
    mutationFn: ({ id, pocketId }: { id: string; pocketId: string }) =>
      api.post(`/transactions/${id}/attribute`, { pocket_id: pocketId }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["unattributed"] });
      qc.invalidateQueries({ queryKey: ["pockets"] });
      qc.invalidateQueries({ queryKey: ["summary"] });
      qc.invalidateQueries({ queryKey: ["transactions"] });
    },
  });
  const [accountId, setAccountId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [result, setResult] = useState("");
  const [err, setErr] = useState("");
  const accId = accountId || accounts.data?.find(a => a.name === "C24")?.id || "";
  const currency = accounts.data?.find(a => a.id === accId)?.currency ?? "EUR";

  const form = () => { const f = new FormData(); f.append("file", file!); return f; };
  const doPreview = useMutation({
    mutationFn: () => api.post<ImportPreview>(`/imports/c24/preview?account_id=${accId}`, form()),
    onSuccess: p => { setPreview(p); setErr(""); },
    onError: (e: Error) => setErr(e.message),
  });
  const doCommit = useMutation({
    mutationFn: () => api.post<{ inserted: number; skipped: number }>(`/imports/c24/commit?account_id=${accId}`, form()),
    onSuccess: r => {
      setResult(`Импортировано: ${r.inserted}, пропущено дублей: ${r.skipped}`);
      setErr("");
      setPreview(null); setFile(null);
      qc.invalidateQueries({ queryKey: ["transactions"] });
      qc.invalidateQueries({ queryKey: ["summary"] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-1 text-lg font-semibold">Импорт выписки C24</h1>
      <p className="mb-4 text-sm text-dim">C24 → Transaktionen → экспорт CSV. Повторная загрузка того же файла безопасна.</p>

      <div className="flex max-w-xl flex-col gap-3">
        <select className="rounded-lg border border-line bg-srf2 px-3 py-2 text-sm" value={accId} onChange={e => setAccountId(e.target.value)}>
          {accounts.data?.map(a => <option key={a.id} value={a.id}>{a.name} · {a.currency}</option>)}
        </select>
        <label className="flex cursor-pointer items-center justify-center rounded-xl border border-dashed border-line bg-srf p-6 text-sm text-dim hover:border-accent/50">
          {file ? file.name : "Выбери CSV-файл"}
          <input type="file" accept=".csv" className="hidden"
            onChange={e => { setFile(e.target.files?.[0] ?? null); setPreview(null); setResult(""); setErr(""); }} />
        </label>
        {file && !preview && (
          <button className="self-start rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-50"
            disabled={!accId || doPreview.isPending}
            onClick={() => doPreview.mutate()}>{doPreview.isPending ? "Загрузка…" : "Предпросмотр"}</button>
        )}
        {result && <div className="text-sm text-accent">{result}</div>}
        {err && <div className="text-sm text-neg">{err}</div>}
      </div>

      {preview && (
        <div className="mt-5 max-w-3xl">
          <div className="mb-2 text-sm">
            Найдено <b>{preview.total}</b>, дублей <b>{preview.duplicates}</b>
            {preview.unmapped.length > 0 && (
              <span className="text-dim"> · без маппинга (→ Прочее): {preview.unmapped.join(", ")}</span>
            )}
          </div>
          <div className="overflow-hidden rounded-xl border border-line">
            {preview.rows.map((r, i) => (
              <div key={i} className={`flex items-center gap-3 border-t border-line/60 bg-srf px-3 py-2 text-sm first:border-t-0 ${r.duplicate ? "opacity-40" : ""}`}>
                <span className="w-20 shrink-0 text-xs text-dim">{r.booked}</span>
                <span className="min-w-0 flex-1 truncate">{r.merchant}</span>
                <span className="hidden w-28 shrink-0 truncate text-xs text-dim md:block">{r.category_name}</span>
                <span className={`shrink-0 font-semibold ${r.amount_minor < 0 ? "text-neg" : "text-accent"}`}>
                  {formatMinor(r.amount_minor, currency)}
                </span>
                {r.duplicate && <span className="shrink-0 text-[10px] uppercase text-dim">дубль</span>}
              </div>
            ))}
          </div>
          <button className="mt-3 rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-50"
            disabled={doCommit.isPending}
            onClick={() => doCommit.mutate()}>
            {doCommit.isPending ? "Загрузка…" : `Импортировать ${preview.total - preview.duplicates}`}
          </button>
        </div>
      )}

      {unattributed.data && unattributed.data.length > 0 && (
        <div className="mt-6 max-w-2xl">
          <h2 className="mb-2 text-sm font-semibold">
            {unattributed.data.length} переводов ждут уточнения копилки
          </h2>
          <div className="overflow-hidden rounded-xl border border-line">
            {unattributed.data.map(t => {
              const selected = choice[t.id] ?? pocketOptions[0]?.id ?? "";
              return (
                <div key={t.id} className="flex items-center gap-2 border-t border-line/60 bg-srf px-3 py-2 text-sm first:border-t-0">
                  <span className="w-20 shrink-0 text-xs text-dim">{t.occurred_at.slice(0, 10)}</span>
                  <span className={`shrink-0 font-semibold ${t.amount_minor < 0 ? "text-neg" : "text-accent"}`}>
                    {formatMinor(t.amount_minor, t.currency)}
                  </span>
                  <select className="ml-auto min-w-0 flex-1 rounded-lg border border-line bg-srf2 px-2 py-1 text-xs"
                    value={selected} onChange={e => setChoice(c => ({ ...c, [t.id]: e.target.value }))}>
                    {pocketOptions.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
                  </select>
                  <button className="shrink-0 rounded-lg border border-line px-3 py-1.5 text-xs text-dim hover:text-ink disabled:opacity-40"
                    disabled={!selected || attribute.isPending}
                    onClick={() => attribute.mutate({ id: t.id, pocketId: selected })}>
                    В копилку
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
