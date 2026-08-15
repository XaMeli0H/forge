import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type AccountT, type CategoryT, type ImportPreview, type PocketT, type Tx } from "../api/client";
import { formatMinor } from "../lib/money";

export default function ImportC24() {
  const qc = useQueryClient();
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api.get<AccountT[]>("/accounts") });
  const categories = useQuery({ queryKey: ["categories"], queryFn: () => api.get<CategoryT[]>("/categories") });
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
  const [catChoice, setCatChoice] = useState<Record<string, string>>({});  // merchant → category_id
  const [result, setResult] = useState("");
  const [err, setErr] = useState("");
  const accId = accountId || accounts.data?.find(a => a.name === "C24")?.id || "";
  const currency = accounts.data?.find(a => a.id === accId)?.currency ?? "EUR";

  const fileForm = () => { const f = new FormData(); f.append("file", file!); return f; };
  const doPreview = useMutation({
    mutationFn: () => api.post<ImportPreview>(`/imports/c24/preview?account_id=${accId}`, fileForm()),
    onSuccess: p => { setPreview(p); setCatChoice({}); setErr(""); },
    onError: (e: Error) => setErr(e.message),
  });
  const doCommit = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("file", file!);
      const seen = new Set<string>();
      const overrides = (preview?.rows ?? [])
        .filter(r => r.needs_category && catChoice[r.merchant])
        .filter(r => (seen.has(r.merchant) ? false : (seen.add(r.merchant), true)))
        .map(r => ({ merchant: r.merchant, c24_category: r.c24_category ?? undefined, category_id: catChoice[r.merchant] }));
      fd.append("overrides", JSON.stringify(overrides));
      return api.post<{ inserted: number; skipped: number }>(`/imports/c24/commit?account_id=${accId}`, fd);
    },
    onSuccess: r => {
      setResult(`Импортировано: ${r.inserted}, пропущено дублей: ${r.skipped}`);
      setErr("");
      setPreview(null); setFile(null); setCatChoice({});
      qc.invalidateQueries({ queryKey: ["transactions"] });
      qc.invalidateQueries({ queryKey: ["summary"] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-1 text-lg font-semibold">Импорт C24</h1>
      <p className="mb-4 text-sm text-dim">C24 → Transaktionen → экспорт CSV, залей файл (с телефона или Mac). Повторная загрузка безопасна.</p>

      <div className="flex w-full max-w-xl flex-col gap-3">
        <select className="rounded-lg border border-line bg-srf2 px-3 py-2 text-sm" value={accId} onChange={e => setAccountId(e.target.value)}>
          {accounts.data?.map(a => <option key={a.id} value={a.id}>{a.name} · {a.currency}</option>)}
        </select>
        <label className="flex cursor-pointer items-center justify-center rounded-xl border border-dashed border-line bg-srf p-6 text-center text-sm text-dim hover:border-accent/50">
          {file ? file.name : "Выбери CSV-файл"}
          <input type="file" accept=".csv,text/csv" className="hidden"
            onChange={e => { setFile(e.target.files?.[0] ?? null); setPreview(null); setResult(""); setErr(""); }} />
        </label>
        {file && !preview && (
          <button className="self-start rounded-lg bg-accent-dim px-4 py-2.5 text-sm font-semibold text-accent disabled:opacity-50"
            disabled={!accId || doPreview.isPending}
            onClick={() => doPreview.mutate()}>{doPreview.isPending ? "Загрузка…" : "Предпросмотр"}</button>
        )}
        {result && <div className="text-sm text-accent">{result}</div>}
        {err && <div className="text-sm text-neg">{err}</div>}
      </div>

      {preview && (
        <div className="mt-5 w-full max-w-3xl">
          <div className="mb-2 text-sm">
            Найдено <b>{preview.total}</b>, дублей <b>{preview.duplicates}</b>
            {preview.needs_category > 0 && (
              <span className="text-neg"> · уточнить категорий: {preview.needs_category}</span>
            )}
          </div>
          <div className="overflow-hidden rounded-xl border border-line">
            {preview.rows.map((r, i) => (
              <div key={i} className={`flex flex-wrap items-center gap-2 border-t border-line/60 bg-srf px-3 py-2 text-sm first:border-t-0 ${r.duplicate ? "opacity-40" : ""}`}>
                <span className="w-14 shrink-0 text-xs text-dim">{r.booked.slice(5)}</span>
                <span className="min-w-0 flex-1 truncate">{r.merchant}</span>
                <span className={`shrink-0 font-semibold ${r.amount_minor < 0 ? "text-neg" : "text-accent"}`}>
                  {formatMinor(r.amount_minor, currency)}
                </span>
                {r.needs_category ? (
                  <select className="w-full rounded-lg border border-accent/40 bg-srf2 px-2 py-1.5 text-xs sm:w-40"
                    value={catChoice[r.merchant] ?? ""}
                    onChange={e => setCatChoice(c => ({ ...c, [r.merchant]: e.target.value }))}>
                    <option value="">категория?</option>
                    {categories.data?.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </select>
                ) : (
                  <span className="hidden w-28 shrink-0 truncate text-xs text-dim sm:block">{r.category_name}</span>
                )}
                {r.duplicate && <span className="shrink-0 text-[10px] uppercase text-dim">дубль</span>}
              </div>
            ))}
          </div>
          <button className="mt-3 rounded-lg bg-accent-dim px-4 py-2.5 text-sm font-semibold text-accent disabled:opacity-50"
            disabled={doCommit.isPending}
            onClick={() => doCommit.mutate()}>
            {doCommit.isPending ? "Загрузка…" : `Импортировать ${preview.total - preview.duplicates}`}
          </button>
        </div>
      )}

      {unattributed.data && unattributed.data.length > 0 && (
        <div className="mt-6 w-full max-w-2xl">
          <h2 className="mb-2 text-sm font-semibold">
            {unattributed.data.length} переводов ждут уточнения копилки
          </h2>
          <div className="overflow-hidden rounded-xl border border-line">
            {unattributed.data.map(t => {
              const selected = choice[t.id] ?? pocketOptions[0]?.id ?? "";
              return (
                <div key={t.id} className="flex flex-wrap items-center gap-2 border-t border-line/60 bg-srf px-3 py-2 text-sm first:border-t-0">
                  <span className="w-20 shrink-0 text-xs text-dim">{t.occurred_at.slice(0, 10)}</span>
                  <span className={`shrink-0 font-semibold ${t.amount_minor < 0 ? "text-neg" : "text-accent"}`}>
                    {formatMinor(t.amount_minor, t.currency)}
                  </span>
                  <select className="ml-auto min-w-0 flex-1 rounded-lg border border-line bg-srf2 px-2 py-1.5 text-xs"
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
