import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type AccountT, type PocketT, type Summary } from "../api/client";
import { formatMinor } from "../lib/money";
import { maskMoney } from "../lib/mask";
import { useSettings } from "../settings/SettingsContext";
import PocketModal from "../components/PocketModal";

export default function Accounts() {
  const summary = useQuery({ queryKey: ["summary"], queryFn: () => api.get<Summary>("/summary") });
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => api.get<AccountT[]>("/accounts") });
  const pockets = useQuery({ queryKey: ["pockets"], queryFn: () => api.get<PocketT[]>("/pockets") });
  const [modal, setModal] = useState<{ pocket: PocketT | null; parentId: string } | null>(null);
  const { settings } = useSettings();

  const banks = (summary.data?.accounts ?? []).filter(a =>
    !(accounts.data ?? []).find(x => x.id === a.id)?.parent_account_id);
  const pocketsOf = (bankId: string) => (pockets.data ?? []).filter(p => {
    const acc = (accounts.data ?? []).find(x => x.id === p.id);
    return acc?.parent_account_id === bankId;
  });

  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-4 text-lg font-semibold">Счета</h1>
      <div className="flex max-w-xl flex-col gap-2">
        {banks.map(a => (
          <div key={a.id}>
            <div className="flex items-center justify-between rounded-xl border border-line bg-srf px-4 py-3">
              <span><span className="text-sm font-medium">{a.name}</span> <span className="text-xs text-dim">· {a.currency}</span></span>
              <span className="text-sm font-semibold">{maskMoney(a.balance_minor, a.currency, settings.hideBalance).replace("+", "")}</span>
            </div>
            {pocketsOf(a.id).map(p => {
              const locked = p.name === "Не распределено";
              const body = (
                <>
                  <span className="flex justify-between text-sm">
                    <span className="text-dim">◇ {p.name}</span>
                    <span className="font-semibold">
                      {maskMoney(p.balance_minor, a.currency, settings.hideBalance).replace("+", "")}
                      {p.target_minor != null && <span className="font-normal text-dim"> из {formatMinor(p.target_minor, a.currency).replace("+", "")}</span>}
                    </span>
                  </span>
                  {p.target_minor != null && p.target_minor > 0 && (
                    <span className="mt-1.5 h-1 overflow-hidden rounded bg-[#233029]">
                      <span className="block h-full bg-accent/70"
                        style={{ width: `${Math.max(0, Math.min(100, Math.round((p.balance_minor / p.target_minor) * 100)))}%` }} />
                    </span>
                  )}
                </>
              );
              return locked ? (
                <div key={p.id} className="mt-1 ml-5 flex w-[calc(100%-1.25rem)] flex-col rounded-lg border border-line bg-srf2/60 px-3 py-2 text-left">
                  {body}
                </div>
              ) : (
                <button key={p.id} onClick={() => setModal({ pocket: p, parentId: a.id })}
                  className="mt-1 ml-5 flex w-[calc(100%-1.25rem)] flex-col rounded-lg border border-line bg-srf2/60 px-3 py-2 text-left hover:border-accent/40">
                  {body}
                </button>
              );
            })}
            {(accounts.data ?? []).find(x => x.id === a.id)?.kind === "bank" && a.name === "C24" && (
              <button onClick={() => setModal({ pocket: null, parentId: a.id })}
                className="mt-1 ml-5 rounded-lg border border-dashed border-line px-3 py-1.5 text-xs text-dim hover:text-ink">+ копилка</button>
            )}
          </div>
        ))}
      </div>
      {modal && <PocketModal pocket={modal.pocket} parentId={modal.parentId} onClose={() => setModal(null)} />}
    </div>
  );
}
