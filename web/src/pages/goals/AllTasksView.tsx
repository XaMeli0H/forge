import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type CardSearchT } from "../../api/client";
import CardModal from "../../components/board/CardModal";
import CardRow from "../../components/board/CardRow";
import FilterBar from "../../components/board/FilterBar";
import { buildCardQuery, describeFilter, type CardFilter } from "../../lib/cardFilter";
import { errText } from "../../lib/errText";

// Все задачи со всех досок сразу. Нужен, когда вопрос звучит как «что у меня
// вообще горит», а не «что на этой доске»: по одной доске такое не увидеть.
export default function AllTasksView() {
  const [filter, setFilter] = useState<CardFilter>({ done: false });
  const [openCard, setOpenCard] = useState<string | null>(null);

  const query = buildCardQuery(filter);
  const cards = useQuery({
    queryKey: ["cards", query],
    queryFn: () => api.get<CardSearchT[]>(`/cards${query}`),
  });
  const summary = describeFilter(filter);
  const openBoardKey = (cardId: string) => {
    const card = (cards.data ?? []).find((c) => c.id === cardId);
    return ["board", card?.board_id ?? ""];
  };

  return (
    <div className="md:max-w-2xl">
      <FilterBar filter={filter} onChange={setFilter} />
      {summary && <p className="mb-2 text-xs text-dim">{summary}</p>}
      {cards.isError && <p className="text-sm text-neg">{errText(String(cards.error))}</p>}
      <div className="flex flex-col gap-2">
        {(cards.data ?? []).map((c) => (
          <CardRow key={c.id} card={c} onOpen={() => setOpenCard(c.id)} />
        ))}
        {cards.isSuccess && cards.data.length === 0 && (
          <p className="text-sm text-dim">пусто</p>
        )}
      </div>
      {openCard && (
        <CardModal cardId={openCard} boardKey={openBoardKey(openCard)}
          onClose={() => setOpenCard(null)} />
      )}
    </div>
  );
}
