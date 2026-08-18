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
  const [catChoice, setCatChoice] = useState<Record<string, string>>({});  // external_id → category_id
  const [skipped, setSkipped] = useState<Set<string>>(new Set());        // external_id
  const [anchorOf, setAnchorOf] = useState<Record<string, string>>({});  // external_id → external_id якоря
  // §5: правило создаётся не автоматом при любом выборе категории, а по явному
  // тапу на «создать правило?» — без этого множества любой ручной выбор молча
  // запоминался бы навсегда, а спека просит именно предложение с одной кнопкой.
  const [learnFor, setLearnFor] = useState<Set<string>>(new Set());
  const [result, setResult] = useState("");
  const [err, setErr] = useState("");
  const accId = accountId || accounts.data?.find(a => a.name === "C24")?.id || "";
  const currency = accounts.data?.find(a => a.id === accId)?.currency ?? "EUR";
  // считаем по факту, а не total - duplicates - skipped.size: пропустить можно и дубль, вычитать дважды нельзя
  const willImport = (preview?.rows ?? []).filter(
    r => !r.duplicate && !skipped.has(r.external_id ?? "")).length;

  const fileForm = () => { const f = new FormData(); f.append("file", file!); return f; };
  const doPreview = useMutation({
    mutationFn: () => api.post<ImportPreview>(`/imports/c24/preview?account_id=${accId}`, fileForm()),
    onSuccess: p => { setPreview(p); setCatChoice({}); setSkipped(new Set()); setAnchorOf({}); setLearnFor(new Set()); setErr(""); },
    onError: (e: Error) => setErr(e.message),
  });
  const doCommit = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("file", file!);
      const rowByExtid = new Map((preview?.rows ?? []).map(r => [r.external_id ?? "", r]));
      const touched = new Set([
        ...Object.keys(catChoice), ...Object.keys(anchorOf), ...skipped,
      ].filter(Boolean));
      const overrides = [...touched].map(extid => {
        // пропуск исключает остальную разметку — иначе на один external_id уйдут и skip, и role
        if (skipped.has(extid)) return { external_id: extid, skip: true };
        const r = rowByExtid.get(extid);
        const catId = catChoice[extid];
        return {
          external_id: extid,
          category_id: catId || undefined,
          merchant: catId ? r?.merchant : undefined,
          learn: catId ? learnFor.has(extid) : undefined,
          role: anchorOf[extid] ? "compensation" : undefined,
          anchor_external_id: anchorOf[extid] || undefined,
        };
      });
      fd.append("overrides", JSON.stringify(overrides));
      return api.post<{ inserted: number; skipped: number }>(`/imports/c24/commit?account_id=${accId}`, fd);
    },
    onSuccess: r => {
      setResult(`Импортировано: ${r.inserted}, пропущено дублей: ${r.skipped}`);
      setErr("");
      setPreview(null); setFile(null); setCatChoice({}); setSkipped(new Set()); setAnchorOf({}); setLearnFor(new Set());
      qc.invalidateQueries({ queryKey: ["transactions"] });
      qc.invalidateQueries({ queryKey: ["summary"] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  return (
    <div>
      {/* Заголовок и паддинг общие для раздела «Финансы» — рисует Finance.tsx */}
      <p className="mb-4 text-sm text-dim">
        C24 → Transaktionen → экспорт CSV, залей файл (с телефона или Mac).
        Повторная загрузка не задваивает уже импортированное, но пометки «пропустить»
        и выбор якоря действуют только на текущую заливку — при повторной загрузке
        их надо проставить заново.
      </p>

      <div className="flex w-full max-w-xl flex-col gap-3">
        <label className="text-xs text-dim">
          Основной счёт файла — копилки из него разнесутся сами
          <select className="mt-1 w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm" value={accId} onChange={e => setAccountId(e.target.value)}>
            {accounts.data?.map(a => <option key={a.id} value={a.id}>{a.name} · {a.currency}</option>)}
          </select>
        </label>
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
              <div key={i} className={`flex flex-wrap items-center gap-2 border-t border-line/60 bg-srf px-3 py-2 text-sm first:border-t-0 ${r.duplicate || skipped.has(r.external_id ?? "") ? "opacity-40" : ""}`}>
                <span className="w-14 shrink-0 text-xs text-dim">{r.booked.slice(5)}</span>
                <span className="min-w-0 flex-1 truncate">{r.merchant}</span>
                <span className={`shrink-0 font-semibold ${r.amount_minor < 0 ? "text-neg" : "text-accent"}`}>
                  {formatMinor(r.amount_minor, currency)}
                </span>
                <select
                  className={`w-full rounded-lg bg-srf2 px-2 py-1.5 text-xs sm:w-40 ${r.needs_category && !catChoice[r.external_id ?? ""] ? "border border-accent/50" : "border border-line"}`}
                  value={catChoice[r.external_id ?? ""] ?? r.category_id ?? ""}
                  onChange={e => setCatChoice(c => ({ ...c, [r.external_id ?? ""]: e.target.value }))}>
                  <option value="">категория?</option>
                  {categories.data?.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
                {/* §5: предложение появляется только при РУЧНОМ назначении категории
                    (не при готовой из C24/правила) и не для переводов физлицам —
                    там каждый раз своя категория, запоминать нечего */}
                {r.external_id && catChoice[r.external_id] && !r.ask_always && (
                  <button type="button"
                    className={`shrink-0 rounded-lg border px-2 py-1.5 text-xs ${
                      learnFor.has(r.external_id) ? "border-accent/60 text-accent" : "border-line text-dim"}`}
                    onClick={() => setLearnFor(s => {
                      const next = new Set(s);
                      const id = r.external_id ?? "";
                      if (next.has(id)) next.delete(id); else next.add(id);
                      return next;
                    })}>
                    {learnFor.has(r.external_id) ? "правило будет создано ✓" : "создать правило для получателя?"}
                  </button>
                )}
                {/* без external_id строку нечем адресовать в overrides — разметку не показываем, импортируется как есть */}
                {r.external_id && r.amount_minor > 0 && (
                  <select className="w-full rounded-lg border border-line bg-srf2 px-2 py-1.5 text-xs sm:w-44"
                    value={anchorOf[r.external_id ?? ""] ?? ""}
                    onChange={e => setAnchorOf(a => ({ ...a, [r.external_id ?? ""]: e.target.value }))}>
                    <option value="">не компенсация</option>
                    {preview.rows
                      /* якорем бэкенд принимает только обычную трату — переводы и
                         снятия наличных в список не предлагаем */
                      .filter(a => a.amount_minor < 0 && a.external_id && a.kind === "regular")
                      .map(a => (
                        <option key={a.external_id} value={a.external_id ?? ""}>
                          {a.booked.slice(5)} · {a.merchant} · {formatMinor(a.amount_minor, currency)}
                        </option>
                      ))}
                  </select>
                )}
                {r.external_id && (
                  <button
                    className={`shrink-0 rounded-lg border px-2 py-1.5 text-xs ${
                      skipped.has(r.external_id ?? "") ? "border-neg/50 text-neg" : "border-line text-dim"}`}
                    onClick={() => setSkipped(s => {
                      const next = new Set(s);
                      const id = r.external_id ?? "";
                      if (next.has(id)) next.delete(id); else next.add(id);
                      return next;
                    })}>
                    {skipped.has(r.external_id ?? "") ? "пропущено" : "пропустить"}
                  </button>
                )}
                {!r.external_id && <span className="shrink-0 text-[10px] uppercase text-dim">новая копилка</span>}
                {r.duplicate && <span className="shrink-0 text-[10px] uppercase text-dim">дубль</span>}
              </div>
            ))}
          </div>
          <button className="mt-3 rounded-lg bg-accent-dim px-4 py-2.5 text-sm font-semibold text-accent disabled:opacity-50"
            disabled={doCommit.isPending}
            onClick={() => doCommit.mutate()}>
            {doCommit.isPending ? "Загрузка…" : `Импортировать ${willImport}`}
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
