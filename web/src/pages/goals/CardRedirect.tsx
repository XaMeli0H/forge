import { useQuery } from "@tanstack/react-query";
import { Navigate, useParams } from "react-router-dom";
import { api, type CardT } from "../../api/client";
import { boardPath } from "../../lib/nav";

// Ссылка на карточку не знает про доску: карточку могли перетащить, а ссылка
// должна пережить переезд. Доску спрашиваем у самой карточки и открываем её
// доску с уже раскрытой карточкой.
export default function CardRedirect() {
  const { cardId = "" } = useParams();
  const card = useQuery({
    queryKey: ["card", cardId], queryFn: () => api.get<CardT>(`/cards/${cardId}`),
  });
  if (card.isPending) return <p className="text-sm text-dim">…</p>;
  if (!card.data?.board_id) return <Navigate to="/goals" replace />;
  return <Navigate to={`${boardPath(card.data.board_id)}?card=${cardId}`} replace />;
}
