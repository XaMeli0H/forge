// Куда именно упала карточка. Вынесено из компонента и покрыто тестами:
// это самое хрупкое место любого канбана, а внутри DnD-обработчика такую
// логику не проверить иначе как руками.
//
// Индекс возвращается в терминах итогового массива — ровно то, что ждут
// moveWithin/moveAcross и серверный /cards/{id}/move.

export type DropColumn = { id: string; cards: { id: string }[] };
export type DropTarget = { columnId: string; index: number };

/** Идентификатор droppable-области пустой колонки. */
export function columnDroppableId(columnId: string): string {
  return `column:${columnId}`;
}

function parseColumnDroppable(id: string): string | null {
  return id.startsWith("column:") ? id.slice("column:".length) : null;
}

/**
 * @param overId id того, над чем отпустили: карточка или тело колонки.
 * Возвращает null, если бросили в пустоту или на саму себя без смысла.
 */
export function resolveCardDrop(
  columns: DropColumn[], activeId: string, overId: string | null,
): DropTarget | null {
  if (!overId || overId === activeId) return null;

  // Бросили на тело колонки — карточка встаёт в конец.
  const emptyTarget = parseColumnDroppable(overId);
  if (emptyTarget !== null) {
    const column = columns.find((c) => c.id === emptyTarget);
    if (!column) return null;
    const already = column.cards.some((c) => c.id === activeId);
    return { columnId: column.id, index: already ? column.cards.length - 1 : column.cards.length };
  }

  // Бросили на другую карточку — встаём на её место.
  for (const column of columns) {
    const index = column.cards.findIndex((c) => c.id === overId);
    if (index !== -1) return { columnId: column.id, index };
  }
  return null;
}

/** Колонка, в которой карточка лежит сейчас. */
export function findCardColumn(columns: DropColumn[], cardId: string): DropColumn | null {
  return columns.find((c) => c.cards.some((x) => x.id === cardId)) ?? null;
}
