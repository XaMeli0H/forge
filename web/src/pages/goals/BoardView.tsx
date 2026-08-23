import { useState } from "react";
import {
  DndContext, DragOverlay, KeyboardSensor, PointerSensor, TouchSensor,
  closestCorners, useSensor, useSensors,
  type DragEndEvent, type DragStartEvent,
} from "@dnd-kit/core";
import {
  SortableContext, horizontalListSortingStrategy, sortableKeyboardCoordinates,
} from "@dnd-kit/sortable";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams, useSearchParams } from "react-router-dom";
import { api, type BoardFullT, type CardBriefT, type ColumnT } from "../../api/client";
import CardModal from "../../components/board/CardModal";
import GoalWizard from "../../components/goal/GoalWizard";
import Column, { ColumnGhost } from "../../components/board/Column";
import ColumnMenu from "../../components/board/ColumnMenu";
import { CardGhost } from "../../components/board/CardTile";
import { findCardColumn, resolveCardDrop } from "../../lib/boardDrop";
import { applyCardMove, mergeColumns } from "../../lib/boardOptimistic";
import { moveWithin } from "../../lib/boardOrder";
import { errText } from "../../lib/errText";

type Dragging = { type: "card"; card: CardBriefT } | { type: "column"; column: ColumnT } | null;

export default function BoardView() {
  const { boardId = "" } = useParams();
  const qc = useQueryClient();
  const key = ["board", boardId];
  const board = useQuery({
    queryKey: key, queryFn: () => api.get<BoardFullT>(`/boards/${boardId}/full`),
  });
  // ?card= приходит с глубокой ссылки: открываем карточку сразу.
  const [params, setParams] = useSearchParams();
  const [openCard, setOpenCard] = useState<string | null>(params.get("card"));
  const [menuColumn, setMenuColumn] = useState<ColumnT | null>(null);
  const [newGoal, setNewGoal] = useState(false);
  const [dragging, setDragging] = useState<Dragging>(null);
  const [err, setErr] = useState("");

  // Доска скроллится горизонтально, колонка вертикально. Без задержки у
  // тач-сенсора каждый свайп-скролл превращался бы в перетаскивание, и
  // доской было бы невозможно пользоваться на телефоне.
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 8 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 200, tolerance: 5 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

  const columns = board.data?.columns ?? [];
  const setColumns = (next: ColumnT[]) =>
    qc.setQueryData<BoardFullT>(key, (old) => (old ? { ...old, columns: next } : old));

  const moveCard = useMutation({
    mutationFn: (v: { cardId: string; toColumnId: string; toIndex: number }) =>
      api.post<ColumnT[]>(`/cards/${v.cardId}/move`,
        { to_column_id: v.toColumnId, to_index: v.toIndex }),
    onMutate: async (v) => {
      await qc.cancelQueries({ queryKey: key });
      const snapshot = qc.getQueryData<BoardFullT>(key);
      if (snapshot) {
        setColumns(applyCardMove(snapshot.columns, v.cardId, v.toColumnId, v.toIndex));
      }
      return { snapshot };
    },
    onError: (e: Error, _v, ctx) => {
      // Откатываем ровно к снимку перед переносом: карточка возвращается на
      // место, а не остаётся висеть там, куда её на самом деле не положили.
      if (ctx?.snapshot) qc.setQueryData(key, ctx.snapshot);
      setErr(errText(e.message));
    },
    onSuccess: (fresh) => {
      const old = qc.getQueryData<BoardFullT>(key);
      if (old) setColumns(mergeColumns(old.columns, fresh));
    },
    onSettled: () => qc.invalidateQueries({ queryKey: key }),
  });

  const moveColumn = useMutation({
    mutationFn: (v: { columnId: string; toIndex: number }) =>
      api.post<ColumnT[]>(`/columns/${v.columnId}/move`, { to_index: v.toIndex }),
    onMutate: async (v) => {
      await qc.cancelQueries({ queryKey: key });
      const snapshot = qc.getQueryData<BoardFullT>(key);
      if (snapshot) {
        const order = moveWithin(snapshot.columns.map((c) => c.id), v.columnId, v.toIndex);
        const byId = new Map(snapshot.columns.map((c) => [c.id, c]));
        setColumns(order.map((id) => byId.get(id)!));
      }
      return { snapshot };
    },
    onError: (e: Error, _v, ctx) => {
      if (ctx?.snapshot) qc.setQueryData(key, ctx.snapshot);
      setErr(errText(e.message));
    },
    onSettled: () => qc.invalidateQueries({ queryKey: key }),
  });

  const addCard = useMutation({
    mutationFn: (v: { columnId: string; title: string }) =>
      api.post("/cards", { column_id: v.columnId, title: v.title }),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
    onError: (e: Error) => setErr(errText(e.message)),
  });

  const onDragStart = (e: DragStartEvent) => {
    setErr("");
    const id = String(e.active.id);
    if (e.active.data.current?.type === "column") {
      const column = columns.find((c) => c.id === id);
      setDragging(column ? { type: "column", column } : null);
      return;
    }
    const card = columns.flatMap((c) => c.cards).find((c) => c.id === id);
    setDragging(card ? { type: "card", card } : null);
  };

  const onDragEnd = (e: DragEndEvent) => {
    const active = dragging;
    setDragging(null);
    if (!active || !e.over) return;
    const activeId = String(e.active.id);
    const overId = String(e.over.id);

    if (active.type === "column") {
      const toIndex = columns.findIndex((c) => c.id === overId);
      if (toIndex === -1 || columns[toIndex].id === activeId) return;
      moveColumn.mutate({ columnId: activeId, toIndex });
      return;
    }

    const target = resolveCardDrop(columns, activeId, overId);
    if (!target) return;
    const from = findCardColumn(columns, activeId);
    // Отпустили там же, откуда взяли, — на сервер не ходим вовсе.
    if (from?.id === target.columnId
      && from.cards.findIndex((c) => c.id === activeId) === target.index) return;
    moveCard.mutate({ cardId: activeId, toColumnId: target.columnId, toIndex: target.index });
  };

  if (board.isPending) return <p className="text-sm text-dim">…</p>;
  if (board.isError) return <p className="text-sm text-neg">{errText(String(board.error))}</p>;

  return (
    <div className="flex min-h-0 flex-col">
      <div className="mb-2 flex items-center gap-2">
        {/* Цель заводится здесь же, где живут карточки: она и есть карточка,
            просто с проработкой внутри. */}
        <button onClick={() => setNewGoal(true)}
          className="rounded-lg bg-accent-dim px-3 py-1.5 text-sm font-semibold text-accent">
          + Цель
        </button>
        {err && <span className="text-sm text-neg">{err}</span>}
      </div>
      <DndContext sensors={sensors} collisionDetection={closestCorners}
        onDragStart={onDragStart} onDragEnd={onDragEnd} onDragCancel={() => setDragging(null)}>
        <div className="-mx-4 flex snap-x snap-mandatory gap-3 overflow-x-auto px-4 pb-4 md:mx-0 md:snap-none md:px-0">
          <SortableContext items={columns.map((c) => c.id)} strategy={horizontalListSortingStrategy}>
            {columns.map((column) => (
              <Column key={column.id} column={column}
                onOpenCard={setOpenCard}
                onAddCard={(columnId, title) => addCard.mutate({ columnId, title })}
                onMenu={setMenuColumn} />
            ))}
          </SortableContext>
          {columns.length === 0 && (
            <p className="text-sm text-dim">
              На доске нет колонок — добавь первую через меню доски.
            </p>
          )}
        </div>

        {/* Карточка под пальцем рисуется отдельным слоем: иначе её обрежет
            липкая шапка колонки и overflow горизонтального скролла. */}
        <DragOverlay dropAnimation={null}>
          {dragging?.type === "card" && <CardGhost card={dragging.card} />}
          {dragging?.type === "column" && <ColumnGhost column={dragging.column} />}
        </DragOverlay>
      </DndContext>

      {openCard && (
        <CardModal cardId={openCard} boardKey={key} onClose={() => {
          setOpenCard(null);
          if (params.has("card")) setParams({}, { replace: true });
        }} />
      )}
      {menuColumn && (
        <ColumnMenu column={menuColumn} boardId={boardId} onClose={() => setMenuColumn(null)} />
      )}
      {newGoal && (
        <GoalWizard columnId={columns[0]?.id}
          onGoal={() => qc.invalidateQueries({ queryKey: key })}
          onClose={() => {
            setNewGoal(false);
            qc.invalidateQueries({ queryKey: key });
            qc.invalidateQueries({ queryKey: ["goals"] });
          }} />
      )}
    </div>
  );
}
