import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, type CardT, type ChecklistItemT, type ChecklistT } from "../../api/client";
import { AppIcon } from "../AppIcon";
import { errText } from "../../lib/errText";

// Именованные чек-листы карточки — как в Trello: их сколько угодно, у каждого
// имя и свой процент. Из пункта кнопкой рождается карточка на доске, и связь
// двусторонняя: закрыл задачу — пункт отметился, снял пункт — задача вернулась
// в работу.

const FIELD =
  "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60";

function Item({ item, onChanged, onError }: {
  item: ChecklistItemT;
  onChanged: () => Promise<void>;
  onError: (e: Error) => void;
}) {
  const toggle = useMutation({
    mutationFn: () => api.patch(`/items/${item.id}`, { done: !item.done }),
    onSuccess: onChanged, onError,
  });
  const convert = useMutation({
    mutationFn: () => api.post(`/items/${item.id}/card`),
    onSuccess: onChanged, onError,
  });
  const remove = useMutation({
    mutationFn: () => api.del(`/items/${item.id}`),
    onSuccess: onChanged, onError,
  });

  return (
    <div className="group flex items-start gap-1">
      <button onClick={() => toggle.mutate()} disabled={toggle.isPending}
        aria-label={item.done ? "Снять отметку" : "Отметить"}
        className="flex size-9 shrink-0 items-center justify-center">
        <span className={`flex size-4 items-center justify-center rounded border ${
          item.done ? "border-accent/40 bg-accent-dim" : "border-line"}`}>
          {item.done && <AppIcon name="check" className="size-3 text-accent" />}
        </span>
      </button>
      <span className={`min-w-0 flex-1 py-2 text-sm ${item.done ? "text-dim line-through" : ""}`}>
        {item.text}
      </span>
      {item.generated_card_id ? (
        <span className="shrink-0 py-2 text-[10px] text-dim" title="из пункта сделана карточка">
          в задаче
        </span>
      ) : (
        <button onClick={() => convert.mutate()} disabled={convert.isPending}
          className="shrink-0 rounded-full border border-accent/40 px-2 py-0.5 text-[10px] text-accent">
          → в карточку
        </button>
      )}
      <button onClick={() => remove.mutate()} aria-label={`Удалить «${item.text}»`}
        className="shrink-0 px-2 py-2 text-sm text-dim hover:text-neg">×</button>
    </div>
  );
}

function Checklist({ list, onChanged, onError }: {
  list: ChecklistT;
  onChanged: () => Promise<void>;
  onError: (e: Error) => void;
}) {
  const [text, setText] = useState("");
  const add = useMutation({
    mutationFn: () => api.post(`/checklists/${list.id}/items`, { text: text.trim() }),
    onSuccess: async () => { setText(""); await onChanged(); }, onError,
  });
  const remove = useMutation({
    mutationFn: () => api.del(`/checklists/${list.id}`),
    onSuccess: onChanged, onError,
  });
  const pct = list.total ? Math.round((list.done / list.total) * 100) : 0;

  return (
    <div className="rounded-lg border border-line p-3">
      <div className="flex items-center gap-2 text-sm font-medium">
        <span className="min-w-0 flex-1 truncate">{list.name}</span>
        <span className="shrink-0 text-xs text-dim">{list.done}/{list.total}</span>
        <button onClick={() => {
          if (confirm(`Удалить чек-лист «${list.name}» со всеми пунктами?`)) remove.mutate();
        }} className="shrink-0 text-xs text-dim hover:text-neg">удалить</button>
      </div>
      <div className="mt-1.5 h-1 overflow-hidden rounded bg-srf2">
        <div className="h-full bg-accent/70" style={{ width: `${pct}%` }} />
      </div>

      <div className="mt-1 flex flex-col">
        {list.items.map((i) => (
          <Item key={i.id} item={i} onChanged={onChanged} onError={onError} />
        ))}
      </div>

      <input value={text} onChange={(e) => setText(e.target.value)}
        placeholder="Добавить элемент, Enter"
        onKeyDown={(e) => { if (e.key === "Enter" && text.trim()) add.mutate(); }}
        className={`${FIELD} mt-1.5`} />
    </div>
  );
}

export default function CardChecklists({ card, onChanged }: {
  card: CardT; onChanged: () => Promise<void>;
}) {
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [err, setErr] = useState("");
  const fail = (e: Error) => setErr(errText(e.message));

  const create = useMutation({
    mutationFn: () => api.post(`/cards/${card.id}/checklists`, { name: name.trim() }),
    onSuccess: async () => { setName(""); setAdding(false); await onChanged(); },
    onError: fail,
  });

  return (
    <div className="flex flex-col gap-2.5">
      {card.checklists.map((list) => (
        <Checklist key={list.id} list={list} onChanged={onChanged} onError={fail} />
      ))}

      {adding ? (
        <div className="flex gap-2">
          <input autoFocus className={`${FIELD} flex-1 min-w-0`} value={name}
            placeholder="Название, напр. SMART"
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && name.trim()) create.mutate(); }} />
          <button className="shrink-0 rounded-lg border border-line px-3 text-sm text-dim"
            onClick={() => setAdding(false)}>Отмена</button>
        </div>
      ) : (
        <button onClick={() => setAdding(true)}
          className="flex items-center gap-1.5 self-start rounded-lg border border-dashed border-line px-3 py-2 text-sm text-dim hover:text-ink">
          <AppIcon name="plus" className="size-4" /> Чек-лист
        </button>
      )}

      {err && <div className="text-sm text-neg">{err}</div>}
    </div>
  );
}
