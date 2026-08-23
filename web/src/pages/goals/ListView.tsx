import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api, type CardSearchT } from "../../api/client";
import CardModal from "../../components/board/CardModal";
import CardRow from "../../components/board/CardRow";
import FilterBar from "../../components/board/FilterBar";
import { buildCardQuery, describeFilter, type CardFilter } from "../../lib/cardFilter";
import { errText } from "../../lib/errText";

// Тот же набор карточек, что на доске, но списком: длинную доску быстрее
// просмотреть сверху вниз, чем прокручивать колонки боком.
export default function ListView() {
  const { boardId = "" } = useParams();
  const [filter, setFilter] = useState<CardFilter>({});
  const [openCard, setOpenCard] = useState<string | null>(null);

  const query = buildCardQuery({ ...filter, boardId });
  const cards = useQuery({
    queryKey: ["cards", query],
    queryFn: () => api.get<CardSearchT[]>(`/cards${query}`),
  });
  const summary = describeFilter(filter);

  return (
    <div className="md:max-w-2xl">
      <FilterBar filter={filter} onChange={setFilter} />
      {summary && <p className="mb-2 text-xs text-dim">{summary}</p>}
      {cards.isError && <p className="text-sm text-neg">{errText(String(cards.error))}</p>}
      <div className="flex flex-col gap-2">
        {(cards.data ?? []).map((c) => (
          <CardRow key={c.id} card={c} showPath={false} onOpen={() => setOpenCard(c.id)} />
        ))}
        {cards.isSuccess && cards.data.length === 0 && (
          <p className="text-sm text-dim">пусто</p>
        )}
      </div>
      {openCard && (
        <CardModal cardId={openCard} boardKey={["board", boardId]}
          onClose={() => setOpenCard(null)} />
      )}
    </div>
  );
}
