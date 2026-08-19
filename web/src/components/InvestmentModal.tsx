import { useEffect, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type Investment } from "../api/client";
import { parseAmountInput } from "../lib/money";
import { canSubmit } from "../lib/investmentForm";
import { errText } from "../lib/errText";

type Suggestion = { ticker: string; name: string; currency: string };

const KIND_LABEL: Record<string, string> = { stock: "Акция", cs_cases: "Кейсы CS", other: "Прочее" };
const KINDS = ["stock", "cs_cases", "other"] as const;

export default function InvestmentModal({ investment, onClose }: {
  investment: Investment | null; onClose: () => void;
}) {
  const qc = useQueryClient();
  const [kind, setKind] = useState(investment?.kind ?? "stock");
  const [name, setName] = useState(investment?.name ?? "");
  const [currency, setCurrency] = useState(investment?.currency ?? "USD");
  const [ticker, setTicker] = useState(investment?.ticker ?? "");
  const [tickerSelected, setTickerSelected] = useState(!!investment?.ticker);
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [quantity, setQuantity] = useState(investment?.quantity != null ? String(investment.quantity) : "");
  const [cost, setCost] = useState(investment ? String(investment.cost_minor / 100).replace(".", ",") : "");
  const [value, setValue] = useState(investment ? String(investment.value_minor / 100).replace(".", ",") : "");
  const [alertPrice, setAlertPrice] = useState(
    investment?.alert_price_minor != null ? String(investment.alert_price_minor / 100).replace(".", ",") : ""
  );
  const [err, setErr] = useState("");
  const searchTimer = useRef<number | undefined>(undefined);

  useEffect(() => {
    if (kind !== "stock" || tickerSelected || !ticker.trim()) {
      setSuggestions([]);
      return;
    }
    window.clearTimeout(searchTimer.current);
    searchTimer.current = window.setTimeout(() => {
      api.get<Suggestion[]>(`/investments/symbol-search?q=${encodeURIComponent(ticker.trim())}`)
        .then(setSuggestions)
        .catch(() => setSuggestions([]));
    }, 300);
    return () => window.clearTimeout(searchTimer.current);
  }, [ticker, kind, tickerSelected]);

  const pickSuggestion = (s: Suggestion) => {
    setTicker(s.ticker);
    setName(s.name);
    setCurrency(s.currency);
    setTickerSelected(true);
    setSuggestions([]);
  };

  const done = () => {
    qc.invalidateQueries({ queryKey: ["investments"] });
    qc.invalidateQueries({ queryKey: ["summary"] });
    onClose();
  };

  const save = useMutation({
    mutationFn: async () => {
      if (kind === "stock") {
        const qty = quantity.trim().replace(",", ".");
        const alert_price_minor = alertPrice.trim() ? parseAmountInput(alertPrice) : null;
        if (investment) {
          return api.patch(`/investments/${investment.id}`, {
            name, ticker: ticker.trim(), quantity: qty, cost_minor: parseAmountInput(cost), alert_price_minor,
          });
        }
        return api.post("/investments", {
          kind, name, currency, ticker: ticker.trim(), quantity: qty, cost_minor: parseAmountInput(cost), alert_price_minor,
        });
      }
      if (investment) {
        return api.patch(`/investments/${investment.id}`, {
          name, cost_minor: parseAmountInput(cost), value_minor: parseAmountInput(value),
        });
      }
      return api.post("/investments", {
        kind, name, currency, cost_minor: parseAmountInput(cost), value_minor: parseAmountInput(value),
      });
    },
    onSuccess: done,
    onError: (e: Error) => setErr(errText(e.message)),
  });

  const del = useMutation({
    mutationFn: () => api.del(`/investments/${investment!.id}`),
    onSuccess: done,
    onError: (e: Error) => setErr(errText(e.message)),
  });

  const field = "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60 disabled:opacity-50";

  const canSave = canSubmit(kind, { ticker, quantity, cost, name, value });

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 md:items-center" onClick={onClose}>
      <div className="w-full max-w-md rounded-t-2xl border border-line bg-srf-over p-4 pb-[max(1rem,env(safe-area-inset-bottom))] max-h-[90dvh] overflow-y-auto md:rounded-2xl" onClick={e => e.stopPropagation()}>
        <h2 className="mb-3 text-base font-semibold">{investment ? "Позиция" : "Новая позиция"}</h2>
        <div className="flex flex-col gap-2.5">
          {!investment ? (
            <div className="flex gap-2">
              {KINDS.map(k => (
                <button key={k} type="button"
                  className={`flex-1 rounded-lg border px-3 py-1.5 text-sm ${kind === k ? "border-accent/60 text-accent" : "border-line text-dim"}`}
                  onClick={() => { setKind(k); setCurrency(k === "other" ? "EUR" : "USD"); }}>
                  {KIND_LABEL[k]}
                </button>
              ))}
            </div>
          ) : (
            <div className="text-xs uppercase tracking-wider text-dim">{KIND_LABEL[kind] ?? kind}</div>
          )}

          {kind === "stock" ? (
            <>
              <div className="relative">
                <input className={field} placeholder="Тикер, напр. AAPL" value={ticker}
                  onChange={e => { setTicker(e.target.value); setTickerSelected(false); }} />
                {suggestions.length > 0 && (
                  <div className="absolute z-10 mt-1 w-full overflow-hidden rounded-lg border border-line bg-srf-over shadow-lg">
                    {suggestions.map(s => (
                      <button key={s.ticker} type="button"
                        className="block w-full px-3 py-2 text-left text-sm hover:bg-srf2"
                        onClick={() => pickSuggestion(s)}>
                        <span className="font-medium">{s.ticker}</span>{" "}
                        <span className="text-dim">{s.name}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
              {tickerSelected && name && <div className="-mt-1.5 text-xs text-dim">{name}</div>}
              {!investment ? (
                <select className={field} value={currency} onChange={e => setCurrency(e.target.value)}>
                  <option value="USD">USD</option>
                  <option value="EUR">EUR</option>
                </select>
              ) : (
                <div className="-mt-1.5 text-xs text-dim">Валюта: {currency}</div>
              )}
              <input className={field} placeholder="Количество, напр. 3.5" value={quantity}
                onChange={e => setQuantity(e.target.value)} inputMode="decimal" />
              <input className={field} placeholder="Вложено, напр. 950,00" value={cost}
                onChange={e => setCost(e.target.value)} inputMode="decimal" />
              <input className={field} placeholder="Алерт при цене ≥ (необязательно)" value={alertPrice}
                onChange={e => setAlertPrice(e.target.value)} inputMode="decimal" />
            </>
          ) : (
            <>
              <input className={field} placeholder="Название" value={name} onChange={e => setName(e.target.value)} />
              {!investment ? (
                <select className={field} value={currency} onChange={e => setCurrency(e.target.value)}>
                  <option value="USD">USD</option>
                  <option value="EUR">EUR</option>
                </select>
              ) : (
                <div className="-mt-1.5 text-xs text-dim">Валюта: {currency}</div>
              )}
              <input className={field} placeholder="Вложено, напр. 500,00" value={cost}
                onChange={e => setCost(e.target.value)} inputMode="decimal" />
              <input className={field} placeholder="Стоимость сейчас" value={value}
                onChange={e => setValue(e.target.value)} inputMode="decimal" />
            </>
          )}

          {err && <div className="text-sm text-neg">{err}</div>}
          <div className="mt-1 flex gap-2">
            {investment && (
              <button type="button" className="rounded-lg border border-neg/40 px-3 py-2 text-sm text-neg" disabled={del.isPending}
                onClick={() => { if (confirm("Удалить позицию?")) del.mutate(); }}>Удалить</button>
            )}
            <button type="button" className="ml-auto rounded-lg border border-line px-3 py-2 text-sm text-dim" onClick={onClose}>Отмена</button>
            <button type="button" className="rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
              disabled={!canSave || save.isPending} onClick={() => save.mutate()}>Сохранить</button>
          </div>
        </div>
      </div>
    </div>
  );
}
