import { useQuery } from "@tanstack/react-query";
import { api, type MoveT, type ObligationsT, type VisitT } from "../api/client";
import MetricCard from "../components/MetricCard";
import MoveCard from "../components/MoveCard";
import { scoreLine, type MetricT } from "../lib/metrics";

export default function Pult() {
  // POST, а не GET: /visits/today идемпотентна (ON CONFLICT DO NOTHING на
  // бэкенде), а useQuery даёт нужное поведение «из коробки» — кэш на время
  // сессии и дедупликацию параллельных рендеров, без ручного useEffect.
  // Дёргать её при каждом открытии Пульта — осознанно, это и есть отметка
  // «зашёл сегодня» для стрика. Но это по сути запись, а не чтение: обычная
  // политика GET-подобного рефетча (фокус вкладки, реконнект, до трёх
  // ретраев) на самом деле означала бы лишний POST в БД при каждом
  // возвращении на вкладку с уже открытым Пультом — сама запись безвредна
  // (идемпотентна), но незачем дёргать бэкенд без причины. staleTime:
  // Infinity + refetchOnWindowFocus: false ограничивают её одним вызовом
  // за сессию вкладки.
  const visit = useQuery({
    queryKey: ["visit"], queryFn: () => api.post<VisitT>("/visits/today"),
    staleTime: Infinity, refetchOnWindowFocus: false,
  });
  const metrics = useQuery({ queryKey: ["metrics"], queryFn: () => api.get<MetricT[]>("/metrics") });
  const move = useQuery({ queryKey: ["move-today"], queryFn: () => api.get<MoveT | null>("/moves/today") });
  const obligations = useQuery({ queryKey: ["obligations"], queryFn: () => api.get<ObligationsT>("/obligations") });
  const score = scoreLine(metrics.data ?? []);

  return (
    <div className="p-4 md:p-6">
      {/* Строка счёта → ход дня → метрики → обязательства: порядок из §4.2,
          не переставлять — это и есть смысл «Утреннего счёта». */}
      <div className="mb-3 text-sm">
        <span className="font-semibold">Зелёных метрик: {score.green} из {score.total}</span>
        <span className="text-dim"> · Стрик: {visit.data?.streak_days ?? 0} дней
          (рекорд {visit.data?.record_days ?? 0})</span>
      </div>

      <MoveCard move={move.data ?? null} streak={visit.data?.streak_days ?? 0} />

      <div className="mt-3 flex flex-col gap-2 md:max-w-xl">
        {(metrics.data ?? []).map(m => <MetricCard key={m.id} m={m} />)}
      </div>

      {/* Страницы /obligations ещё нет (следующая задача) — блок пока не
          ссылка, чтобы не вести на несуществующий маршрут. */}
      <div className={`mt-3 w-full rounded-xl border px-4 py-3 text-left md:max-w-xl ${
        obligations.data?.over_limit ? "border-neg/50" : "border-line"} bg-srf`}>
        <span className="text-sm font-medium">Обязательства</span>
        <span className={`ml-2 text-sm font-semibold ${obligations.data?.over_limit ? "text-neg" : ""}`}>
          {obligations.data?.count ?? 0} / {obligations.data?.limit ?? 5}
        </span>
        {obligations.data?.over_limit && (
          <span className="block text-xs text-neg">перегруз — что снимешь?</span>
        )}
      </div>
    </div>
  );
}
