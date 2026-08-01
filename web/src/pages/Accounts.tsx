import { useQuery } from "@tanstack/react-query";
import { api, type Summary } from "../api/client";
import { formatMinor } from "../lib/money";

export default function Accounts() {
  const { data } = useQuery({ queryKey: ["summary"], queryFn: () => api.get<Summary>("/summary") });
  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-4 text-lg font-semibold">Счета</h1>
      <div className="flex max-w-md flex-col gap-2">
        {data?.accounts.map(a => (
          <div key={a.id} className="flex items-center justify-between rounded-xl border border-line bg-srf px-4 py-3">
            <span><span className="text-sm font-medium">{a.name}</span> <span className="text-xs text-dim">· {a.currency}</span></span>
            <span className="text-sm font-semibold">{formatMinor(a.balance_minor, a.currency).replace("+", "")}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
