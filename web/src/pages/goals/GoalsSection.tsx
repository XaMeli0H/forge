import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { NavLink, Outlet, useLocation, useMatch } from "react-router-dom";
import { api, type BoardFullT } from "../../api/client";
import { AppIcon } from "../../components/AppIcon";
import AddDialog from "../../components/board/AddDialog";
import BoardMenu from "../../components/board/BoardMenu";
import BoardPicker from "../../components/board/BoardPicker";
import GoalWizard from "../../components/goal/GoalWizard";
import { writeLastBoard } from "../../lib/lastBoard";
import { BOARD_VIEWS, boardPath } from "../../lib/nav";

// Каркас раздела «Цели»: шапка с выбором доски, переключатель вида и сам вид.
// Экран целей здесь — такой же вид, как доска или календарь: цель и проект
// в этой модели одно и то же, и разносить их по разным разделам не за что.

function headerTitle(pathname: string): string {
  if (pathname.startsWith("/goals/all")) return "Все задачи";
  return "Доска";
}

export default function GoalsSection() {
  const { pathname } = useLocation();
  const match = useMatch("/goals/b/:boardId/*");
  const boardId = match?.params.boardId;
  const [picker, setPicker] = useState(false);
  const [menu, setMenu] = useState(false);
  const [adding, setAdding] = useState(false);
  const [newGoal, setNewGoal] = useState(false);
  const qc = useQueryClient();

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
  // Задача из шапки падает в первую колонку доски: это её вход, и на всех
  // трёх видах он один и тот же — на «Списке» и «Календаре» колонок не видно.
  const firstColumn = board.data?.columns[0];

  return (
    <div className="flex min-h-dvh flex-col p-4 md:p-6">
      <div className="mb-3 flex items-center gap-2">
        <button onClick={() => setPicker(true)}
          className="flex min-w-0 items-center gap-1.5 text-lg font-semibold">
          <span className="truncate">{title}</span>
          <span className="shrink-0 text-xs text-dim">▾</span>
        </button>
        {boardId && board.data && (
          <>
            <button onClick={() => setAdding(true)} aria-label="Добавить"
              className="ml-auto flex size-9 shrink-0 items-center justify-center rounded-lg bg-accent-dim text-accent">
              <AppIcon name="plus" className="size-4" />
            </button>
            <button onClick={() => setMenu(true)} aria-label="Меню доски"
              className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-line text-dim">
              <AppIcon name="more" className="size-4" />
            </button>
          </>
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
      {adding && boardId && (
        <AddDialog boardId={boardId} columnId={firstColumn?.id} columnName={firstColumn?.name}
          onGoal={() => { setAdding(false); setNewGoal(true); }}
          onClose={() => setAdding(false)} />
      )}
      {newGoal && (
        <GoalWizard columnId={firstColumn?.id}
          onGoal={() => qc.invalidateQueries({ queryKey: ["board", boardId] })}
          onClose={() => {
            setNewGoal(false);
            qc.invalidateQueries({ queryKey: ["board", boardId] });
            qc.invalidateQueries({ queryKey: ["cards"] });
            qc.invalidateQueries({ queryKey: ["goals"] });
          }} />
      )}
    </div>
  );
}
