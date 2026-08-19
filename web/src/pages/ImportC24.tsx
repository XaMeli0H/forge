import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type AccountT, type CategoryT, type ImportPreview, type MerchantRuleT, type PocketT, type Tx } from "../api/client";
import { buildImportOverrides } from "../lib/importOverrides";
import { formatMinor } from "../lib/money";
import { errText } from "../lib/errText";

// "2026-08-14T..." → "14.08" — привычный человеку формат даты в подписи совпадения.
function ddmm(iso: string): string {
  const [, m, d] = iso.slice(0, 10).split("-");
  return `${d}.${m}`;
}

export default function ImportC24() {
  const qc = useQueryClient();
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api.get<AccountT[]>("/accounts") });
  const categories = useQuery({ queryKey: ["categories"], queryFn: () => api.get<CategoryT[]>("/categories") });
  const unattributed = useQuery({ queryKey: ["unattributed"], queryFn: () => api.get<Tx[]>("/transactions/unattributed") });
  const pockets = useQuery({ queryKey: ["pockets"], queryFn: () => api.get<PocketT[]>("/pockets") });
  const pocketOptions = (pockets.data ?? []).filter(p => p.name !== "Не распределено");
  // Правила категоризации по получателю — свёрнуто по умолчанию: это не часть
  // основного сценария импорта, а редкая ручная уборка (см. §5 отчёта задачи).
  const [rulesOpen, setRulesOpen] = useState(false);
  const rules = useQuery({ queryKey: ["merchant-rules"], queryFn: () => api.get<MerchantRuleT[]>("/merchant-rules") });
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
  // §5: правило по умолчанию учится при любом ручном выборе категории — база
  // правил в бою почти пустая, и цена «лишнего тапа на каждого получателя»
  // каждый месяц — ровно та рутина, которую §1 называет смертью продукта.
  // dontLearn — множество ИСКЛЮЧЕНИЙ: явный отказ тапом по кнопке, а не
  // явное согласие. Кнопка при этом всё равно видима и отменяема.
  const [dontLearn, setDontLearn] = useState<Set<string>>(new Set());
  const [result, setResult] = useState("");
  const [err, setErr] = useState("");
  const accId = accountId || accounts.data?.find(a => a.name === "C24")?.id || "";
  const currency = accounts.data?.find(a => a.id === accId)?.currency ?? "EUR";
  // считаем по факту, а не total - duplicates - skipped.size: пропустить можно и дубль, вычитать дважды нельзя
  const willImport = (preview?.rows ?? []).filter(
    r => !r.duplicate && !skipped.has(r.external_id ?? "")).length;

  const fileForm = () => { const f = new FormData(); f.append("file", file!); return f; };
  // keepMarkup=true — перезапрос того же файла после удаления правила: разметку,
  // которую пользователь уже проставил руками, стирать нельзя. Сброс нужен только
  // при заливке нового файла, где старые пометки относились бы к чужим строкам.
  const doPreview = useMutation<ImportPreview, Error, boolean | void>({
    mutationFn: () => api.post<ImportPreview>(`/imports/c24/preview?account_id=${accId}`, fileForm()),
    onSuccess: (p, keepMarkup) => {
      setPreview(p);
      if (!keepMarkup) {
        setCatChoice({});
        // Строки, похожие на уже занесённую руками операцию, заранее помечаем
        // «пропустить» — но только на новом файле: при keepMarkup (перезапрос
        // того же файла после правки правил) уже проставленные пользователем
        // галочки трогать нельзя.
        setSkipped(new Set(p.rows.filter(r => r.manual_match && r.external_id).map(r => r.external_id!)));
        setAnchorOf({}); setDontLearn(new Set());
      }
      setErr("");
    },
    onError: (e: Error) => setErr(errText(e.message)),
  });
  const doCommit = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("file", file!);
      const overrides = buildImportOverrides(preview?.rows ?? [], { catChoice, skipped, anchorOf, dontLearn });
      fd.append("overrides", JSON.stringify(overrides));
      return api.post<{ inserted: number; skipped: number }>(`/imports/c24/commit?account_id=${accId}`, fd);
    },
    onSuccess: r => {
      setResult(`Импортировано: ${r.inserted}, пропущено дублей: ${r.skipped}`);
      setErr("");
      setPreview(null); setFile(null); setCatChoice({}); setSkipped(new Set()); setAnchorOf({}); setDontLearn(new Set());
      qc.invalidateQueries({ queryKey: ["transactions"] });
      qc.invalidateQueries({ queryKey: ["summary"] });
      // Коммит импорта создаёт правила по отмеченным получателям — без этого
      // блок правил остался бы с нулём, хотя правила уже есть.
      qc.invalidateQueries({ queryKey: ["merchant-rules"] });
    },
    onError: (e: Error) => setErr(errText(e.message)),
  });
  const deleteRule = useMutation({
    mutationFn: (id: string) => api.del(`/merchant-rules/${id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["merchant-rules"] });
      // Открытый предпросмотр держит уже посчитанный needs_category по СТАРОМУ
      // правилу — без перезапроса строка получателя молча продолжит показывать
      // категорию от удалённого правила, пока файл не перезалит руками.
      if (preview && file) doPreview.mutate(true);
      setErr("");
    },
    onError: (e: Error) => setErr(errText(e.message)),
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
                {/* Похоже на ручную запись — отпечаток такое не ловит (другое
                    написание получателя), поэтому предупреждаем текстом и заранее
                    ставим «пропустить» (см. seed skipped в doPreview.onSuccess). */}
                {r.manual_match && (
                  <span className="w-full basis-full text-xs text-dim">
                    похоже на твою запись от {ddmm(r.manual_match.occurred_at)} — {formatMinor(r.manual_match.amount_minor, currency)}
                  </span>
                )}
                <select
                  className={`w-full rounded-lg bg-srf2 px-2 py-1.5 text-xs sm:w-40 ${r.needs_category && !catChoice[r.external_id ?? ""] ? "border border-accent/50" : "border border-line"}`}
                  value={catChoice[r.external_id ?? ""] ?? r.category_id ?? ""}
                  onChange={e => setCatChoice(c => ({ ...c, [r.external_id ?? ""]: e.target.value }))}>
                  <option value="">категория?</option>
                  {categories.data?.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
                {/* §5: предложение появляется только при РУЧНОМ назначении категории
                    (не при готовой из C24/правила) и не для переводов физлицам —
                    там каждый раз своя категория, запоминать нечего. По умолчанию
                    правило БУДЕТ создано (dontLearn пуст) — база правил в бою почти
                    пустая, и цена лишнего тапа на каждого получателя каждый месяц
                    не окупается; тап по кнопке — явный отказ, а не согласие. */}
                {r.external_id && catChoice[r.external_id] && !r.ask_always && (
                  <button type="button"
                    className={`shrink-0 rounded-lg border px-2 py-1.5 text-xs ${
                      dontLearn.has(r.external_id) ? "border-line text-dim" : "border-accent/60 text-accent"}`}
                    onClick={() => setDontLearn(s => {
                      const next = new Set(s);
                      const id = r.external_id ?? "";
                      if (next.has(id)) next.delete(id); else next.add(id);
                      return next;
                    })}>
                    {dontLearn.has(r.external_id) ? "без правила для получателя" : "правило будет создано ✓"}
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

      {/* Правила «получатель → категория» перебивают категорию из выписки —
          свёрнуто по умолчанию, но всегда доступно: без этого блока их можно
          было только переписать новым тапом, а не посмотреть или снять. */}
      <div className="mt-6 w-full max-w-2xl">
        <button type="button" onClick={() => setRulesOpen(o => !o)}
          className="flex w-full items-center justify-between rounded-xl border border-line bg-srf px-3 py-2.5 text-left text-sm font-semibold">
          <span>{rulesOpen ? "▾" : "▸"} Правила категоризации</span>
          <span className="rounded-full bg-srf2 px-2 py-0.5 text-xs font-normal text-dim">{rules.data?.length ?? 0}</span>
        </button>
        {rulesOpen && (
          <div className="mt-2 overflow-hidden rounded-xl border border-line">
            {(rules.data ?? []).length === 0 ? (
              <div className="p-3 text-sm text-dim">
                Правил пока нет — они появятся, когда разметишь получателя при импорте.
              </div>
            ) : (
              rules.data!.map(r => (
                <div key={r.id} className="flex flex-wrap items-center gap-2 border-t border-line/60 bg-srf px-3 py-2 text-sm first:border-t-0">
                  <span className="min-w-0 flex-1 truncate">{r.merchant_norm} → {r.category_name}</span>
                  <button className="shrink-0 rounded-lg border border-neg/40 px-2 py-1.5 text-xs text-neg disabled:opacity-40"
                    disabled={deleteRule.isPending}
                    onClick={() => { if (confirm(`Удалить правило «${r.merchant_norm} → ${r.category_name}»?`)) deleteRule.mutate(r.id); }}>
                    Удалить
                  </button>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
}
