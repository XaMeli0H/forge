import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { api, type CardSearchT } from "../../api/client";
import CardModal from "../../components/board/CardModal";
import CardRow from "../../components/board/CardRow";
import { MONTH_NAMES, WEEKDAY_SHORT, monthGrid, shiftMonth } from "../../lib/calendarGrid";
import { buildCardQuery } from "../../lib/cardFilter";
import { localDay } from "../../lib/dueDate";

// Карточки доски по срокам. Карточки без срока показываем отдельным списком
// под сеткой: в календаре им места нет, но и терять их нельзя — именно они
// обычно и оказываются забытыми.
export default function CalendarView() {
  const { boardId = "" } = useParams();
  const today = localDay(new Date());
  const [[year, month], setMonth] = useState<[number, number]>(
    () => [Number(today.slice(0, 4)), Number(today.slice(5, 7))]);
  const [selected, setSelected] = useState<string | null>(today);
  const [openCard, setOpenCard] = useState<string | null>(null);

  const query = buildCardQuery({ boardId });
  const cards = useQuery({
    queryKey: ["cards", query],
    queryFn: () => api.get<CardSearchT[]>(`/cards${query}`),
  });

  const byDay = useMemo(() => {
    const map = new Map<string, CardSearchT[]>();
    for (const c of cards.data ?? []) {
      if (!c.due_date) continue;
      const list = map.get(c.due_date) ?? [];
      list.push(c);
      map.set(c.due_date, list);
    }
    return map;
  }, [cards.data]);

  const undated = (cards.data ?? []).filter((c) => !c.due_date);
  const weeks = monthGrid(year, month);
  const selectedCards = selected ? (byDay.get(selected) ?? []) : [];

  return (
    <div className="md:max-w-2xl">
      <div className="mb-3 flex items-center gap-2">
        <button onClick={() => setMonth(shiftMonth(year, month, -1))}
          aria-label="Предыдущий месяц"
          className="flex size-9 items-center justify-center rounded-lg border border-line text-dim">‹</button>
        <span className="flex-1 text-center text-sm font-medium">
          {MONTH_NAMES[month - 1]} {year}
        </span>
        <button onClick={() => setMonth(shiftMonth(year, month, 1))}
          aria-label="Следующий месяц"
          className="flex size-9 items-center justify-center rounded-lg border border-line text-dim">›</button>
      </div>

      <div className="grid grid-cols-7 gap-1 text-center text-[10px] text-dim">
        {WEEKDAY_SHORT.map((d) => <div key={d}>{d}</div>)}
      </div>
      <div className="mt-1 grid grid-cols-7 gap-1">
        {weeks.flat().map((day) => {
          const items = byDay.get(day.date) ?? [];
          const overdue = items.some((c) => !c.done && day.date < today);
          return (
            <button key={day.date} onClick={() => setSelected(day.date)}
              className={`flex aspect-square flex-col items-center justify-center rounded-lg border text-xs ${
                day.date === selected ? "border-accent bg-accent-dim text-accent"
                  : day.date === today ? "border-accent/40 text-ink"
                  : "border-line"
              } ${day.inMonth ? "" : "opacity-35"}`}>
              <span>{Number(day.date.slice(8, 10))}</span>
              {items.length > 0 && (
                <span className={`mt-0.5 size-1.5 rounded-full ${overdue ? "bg-neg" : "bg-accent/70"}`} />
              )}
            </button>
          );
        })}
      </div>

      {selected && (
        <div className="mt-4">
          <div className="mb-2 text-xs text-dim">срок {selected}</div>
          <div className="flex flex-col gap-2">
            {selectedCards.map((c) => (
              <CardRow key={c.id} card={c} showPath={false} onOpen={() => setOpenCard(c.id)} />
            ))}
            {selectedCards.length === 0 && <p className="text-sm text-dim">на этот день ничего</p>}
          </div>
        </div>
      )}

      {undated.length > 0 && (
        <div className="mt-4">
          <div className="mb-2 text-xs text-dim">без срока — {undated.length}</div>
          <div className="flex flex-col gap-2">
            {undated.map((c) => (
              <CardRow key={c.id} card={c} showPath={false} onOpen={() => setOpenCard(c.id)} />
            ))}
          </div>
        </div>
      )}

      {openCard && (
        <CardModal cardId={openCard} boardKey={["board", boardId]}
          onClose={() => setOpenCard(null)} />
      )}
    </div>
  );
}
