import { useQuery } from "@tanstack/react-query";
import { api, type LabelT } from "../../api/client";
import { hasActiveFilter, type CardFilter } from "../../lib/cardFilter";

// Панель фильтров плоских видов. Доска и цель сюда не входят — это область
// просмотра, а не фильтр, и сбрасывать их кнопкой «Сбросить» было бы
// неожиданно (вид молча превратился бы в другой).

const CHIP = "shrink-0 rounded-full border px-2.5 py-1 text-xs";

export default function FilterBar({ filter, onChange }: {
  filter: CardFilter; onChange: (next: CardFilter) => void;
}) {
  const labels = useQuery({ queryKey: ["labels"], queryFn: () => api.get<LabelT[]>("/labels") });
  const set = (patch: Partial<CardFilter>) => onChange({ ...filter, ...patch });
  const chip = (on: boolean) =>
    `${CHIP} ${on ? "border-accent/50 bg-accent-dim text-accent" : "border-line text-dim"}`;

  return (
    <div className="mb-3 flex flex-col gap-2">
      <input value={filter.q ?? ""} onChange={(e) => set({ q: e.target.value })}
        placeholder="Поиск по названию и описанию"
        className="w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60" />

      <div className="-mx-4 flex gap-1.5 overflow-x-auto px-4 md:mx-0 md:flex-wrap md:px-0">
        <button className={chip(filter.done === false)}
          onClick={() => set({ done: filter.done === false ? undefined : false })}>
          невыполненные
        </button>
        <button className={chip(filter.done === true)}
          onClick={() => set({ done: filter.done === true ? undefined : true })}>
          выполненные
        </button>
        <button className={chip(filter.priority === "high")}
          onClick={() => set({ priority: filter.priority === "high" ? undefined : "high" })}>
          высокий приоритет
        </button>
        {(labels.data ?? []).map((l) => (
          <button key={l.id} className={chip(filter.labelId === l.id)}
            onClick={() => set({ labelId: filter.labelId === l.id ? undefined : l.id })}>
            <span className="mr-1 inline-block size-1.5 rounded-full align-middle"
              style={{ background: l.color || "var(--dim)" }} />
            {l.name}
          </button>
        ))}
        <button className={chip(Boolean(filter.archived))}
          onClick={() => set({ archived: filter.archived ? undefined : true })}>
          архив
        </button>
        {hasActiveFilter(filter) && (
          <button className={`${CHIP} border-line text-dim`}
            onClick={() => onChange({ boardId: filter.boardId, goalId: filter.goalId })}>
            сбросить
          </button>
        )}
      </div>
    </div>
  );
}
