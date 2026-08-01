import { useQuery } from "@tanstack/react-query";
import { api, type Summary } from "../api/client";
import { formatMinor } from "../lib/money";

export default function Pult() {
  const { data } = useQuery({ queryKey: ["summary"], queryFn: () => api.get<Summary>("/summary") });
  const spent = data?.month.spent_base_minor ?? 0;
  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-4 text-lg font-semibold">Пульт</h1>
      <div className="grid grid-cols-2 gap-3 md:max-w-2xl md:grid-cols-3">
        <div className="col-span-2 rounded-xl border border-line border-t-2 border-t-accent bg-srf p-4">
          <div className="text-[10px] uppercase tracking-widest text-dim">Финансы</div>
          <div className="mt-1 text-2xl font-semibold">{data ? formatMinor(data.balance_base_minor, "EUR").replace("+", "") : "…"}</div>
          <div className="mt-1 text-sm text-dim">за месяц: <span className="text-neg">{formatMinor(spent, "EUR")}</span></div>
        </div>
        {["Задачи", "Привычки", "Заметки"].map(t => (
          <div key={t} className="rounded-xl border border-line bg-srf p-4 text-dim/50">
            <div className="text-[10px] uppercase tracking-widest">{t}</div>
            <div className="mt-1 text-sm">скоро</div>
          </div>
        ))}
      </div>
    </div>
  );
}
