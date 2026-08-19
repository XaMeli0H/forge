import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type PocketT } from "../api/client";
import { parseAmountInput } from "../lib/money";
import { errText } from "../lib/errText";

export default function PocketModal({ pocket, parentId, onClose }: {
  pocket: PocketT | null; parentId: string; onClose: () => void;
}) {
  const qc = useQueryClient();
  const [name, setName] = useState(pocket?.name ?? "");
  const [target, setTarget] = useState(pocket?.target_minor ? String(pocket.target_minor / 100).replace(".", ",") : "");
  const [actual, setActual] = useState("");
  const [err, setErr] = useState("");
  const done = () => {
    qc.invalidateQueries({ queryKey: ["pockets"] });
    qc.invalidateQueries({ queryKey: ["summary"] });
    qc.invalidateQueries({ queryKey: ["accounts"] });
    onClose();
  };
  const save = useMutation({
    mutationFn: async () => {
      const body = { name, target_minor: target ? parseAmountInput(target) : null };
      return pocket ? api.patch(`/pockets/${pocket.id}`, body)
                    : api.post("/pockets", { ...body, parent_account_id: parentId });
    },
    onSuccess: done, onError: (e: Error) => setErr(errText(e.message)),
  });
  const adjust = useMutation({
    mutationFn: () => api.post(`/pockets/${pocket!.id}/adjust`, { actual_balance_minor: parseAmountInput(actual) }),
    onSuccess: done, onError: (e: Error) => setErr(errText(e.message)),
  });
  const field = "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60";
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 md:items-center" onClick={onClose}>
      <div className="w-full max-w-md rounded-t-2xl border border-line bg-srf-over p-4 pb-[max(1rem,env(safe-area-inset-bottom))] max-h-[90dvh] overflow-y-auto md:rounded-2xl" onClick={e => e.stopPropagation()}>
        <h2 className="mb-3 text-base font-semibold">{pocket ? "Копилка" : "Новая копилка"}</h2>
        <div className="flex flex-col gap-2.5">
          <input className={field} placeholder="Название, напр. Отпуск" value={name} onChange={e => setName(e.target.value)} />
          <input className={field} placeholder="Цель, напр. 1200 (пусто — без цели)" value={target} onChange={e => setTarget(e.target.value)} inputMode="decimal" />
          {pocket && (
            <div className="flex gap-2">
              <input className={`${field} flex-1 min-w-0`} placeholder="Фактический баланс (из C24)" value={actual} onChange={e => setActual(e.target.value)} inputMode="decimal" />
              <button className="shrink-0 rounded-lg border border-line px-3 text-sm text-dim disabled:opacity-40"
                disabled={!actual || adjust.isPending} onClick={() => adjust.mutate()}>Уточнить</button>
            </div>
          )}
          {err && <div className="text-sm text-neg">{err}</div>}
          <div className="mt-1 flex gap-2">
            <button className="ml-auto rounded-lg border border-line px-3 py-2 text-sm text-dim" onClick={onClose}>Отмена</button>
            <button className="rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
              disabled={!name.trim() || save.isPending} onClick={() => save.mutate()}>Сохранить</button>
          </div>
        </div>
      </div>
    </div>
  );
}
