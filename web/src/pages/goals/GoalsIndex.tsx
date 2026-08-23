import { useQuery } from "@tanstack/react-query";
import { Navigate } from "react-router-dom";
import { api, type BoardT } from "../../api/client";
import { pickBoard, readLastBoard } from "../../lib/lastBoard";
import { boardPath } from "../../lib/nav";

// /goals сам по себе ничего не показывает — он ведёт на последнюю открытую
// доску. Досок нет вообще (чистая установка) — показываем цели: там есть
// кнопка «+ Цель», и раздел не встречает пустотой.
export default function GoalsIndex() {
  const boards = useQuery({ queryKey: ["boards"], queryFn: () => api.get<BoardT[]>("/boards") });
  if (boards.isPending) return <p className="text-sm text-dim">…</p>;
  const target = pickBoard(boards.data ?? [], readLastBoard());
  return <Navigate to={target ? boardPath(target.id) : "/goals/goals"} replace />;
}
