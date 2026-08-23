import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, NavLink, Outlet, useLocation, useMatch } from "react-router-dom";
import { api, type BoardFullT } from "../../api/client";
import { AppIcon } from "../../components/AppIcon";
import BoardMenu from "../../components/board/BoardMenu";
import BoardPicker from "../../components/board/BoardPicker";
import { writeLastBoard } from "../../lib/lastBoard";
import { BOARD_VIEWS, boardPath, goalPath } from "../../lib/nav";

// Каркас раздела «Цели»: шапка с выбором доски, переключатель вида и сам вид.
// Экран целей здесь — такой же вид, как доска или календарь: цель и проект
// в этой модели одно и то же, и разносить их по разным разделам не за что.

function headerTitle(pathname: string): string {
  if (pathname.startsWith("/goals/all")) return "Все задачи";
  if (pathname.startsWith("/goals/goals")) return "Цели";
  // Название самой цели не дублируем: экран цели пишет его крупно первой
  // же строкой, и в шапке это был бы повтор.
  if (pathname.startsWith("/goals/g/")) return "Цель";
  return "Доска";
}

export default function GoalsSection() {
  const { pathname } = useLocation();
  const match = useMatch("/goals/b/:boardId/*");
  const boardId = match?.params.boardId;
  const [picker, setPicker] = useState(false);
  const [menu, setMenu] = useState(false);

  const board = useQuery({
    queryKey: ["board", boardId],
    queryFn: () => api.get<BoardFullT>(`/boards/${boardId}/full`),
    enabled: !!boardId,
  });

  // Запоминаем открытую доску, чтобы следующий заход в «Цели» вёл сюда же.
  useEffect(() => {
    if (boardId) writeLastBoard(boardId);
  }, [boardId]);

  const title = boardId ? (board.data?.name ?? "…") : headerTitle(pathname);

  return (
    <div className="flex min-h-dvh flex-col p-4 md:p-6">
      <div className="mb-3 flex items-center gap-2">
        <button onClick={() => setPicker(true)}
          className="flex min-w-0 items-center gap-1.5 text-lg font-semibold">
          <span className="truncate">{title}</span>
          <span className="shrink-0 text-xs text-dim">▾</span>
        </button>
        {/* Бейдж цели — ссылка, а не просто подпись: иначе с доски к её цели
            (а значит и к проработке) не попасть иначе как через список. */}
        {board.data?.goal_id && board.data.goal_title && (
          <Link to={goalPath(board.data.goal_id)}
            className="shrink-0 truncate rounded-full border border-line px-2 py-0.5 text-[11px] text-dim hover:border-accent/40 hover:text-accent">
            {board.data.goal_title} ›
          </Link>
        )}
        {boardId && board.data && (
          <button onClick={() => setMenu(true)} aria-label="Меню доски"
            className="ml-auto flex size-9 shrink-0 items-center justify-center rounded-lg border border-line text-dim">
            <AppIcon name="more" className="size-4" />
          </button>
        )}
      </div>

      {boardId && (
        <nav className="-mx-4 mb-3 flex gap-1.5 overflow-x-auto px-4 pb-1 md:mx-0 md:px-0">
          {BOARD_VIEWS.map((v) => (
            <NavLink key={v.path} to={boardPath(boardId, v.path)} end={v.path === ""}
              className={({ isActive }) =>
                `flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm ${isActive
                  ? "bg-accent-dim font-semibold text-accent"
                  : "border border-line text-dim hover:text-ink"}`}>
              <AppIcon name={v.icon} className="size-4" />{v.label}
            </NavLink>
          ))}
        </nav>
      )}

      <div className="min-h-0 flex-1"><Outlet /></div>

      {picker && <BoardPicker currentId={boardId} onClose={() => setPicker(false)} />}
      {menu && board.data && <BoardMenu board={board.data} onClose={() => setMenu(false)} />}
    </div>
  );
}
