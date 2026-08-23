import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type CardT, type LabelT } from "../../api/client";
import { AppIcon } from "../AppIcon";

// Метки глобальные — один набор на всё приложение. Заводить их отдельно для
// каждой цели незачем: пользователь один, а доски без цели иначе остались бы
// вообще без меток.

const PALETTE = ["#58e0c8", "#7aa2f7", "#e0af68", "#f7768e", "#9ece6a", "#bb9af7"];

export default function LabelPicker({ card, onChanged }: {
  card: CardT; onChanged: (card: CardT) => void;
}) {
  const qc = useQueryClient();
  const labels = useQuery({ queryKey: ["labels"], queryFn: () => api.get<LabelT[]>("/labels") });
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState("");
  const [color, setColor] = useState(PALETTE[0]);

  const attached = new Set(card.labels.map((l) => l.id));

  const toggle = useMutation({
    mutationFn: (label: LabelT) => attached.has(label.id)
      ? api.del<CardT>(`/cards/${card.id}/labels/${label.id}`)
      : api.post<CardT>(`/cards/${card.id}/labels/${label.id}`),
    onSuccess: onChanged,
  });

  const create = useMutation({
    mutationFn: () => api.post<LabelT>("/labels", { name: name.trim(), color }),
    onSuccess: async (label) => {
      setName("");
      setAdding(false);
      qc.invalidateQueries({ queryKey: ["labels"] });
      onChanged(await api.post<CardT>(`/cards/${card.id}/labels/${label.id}`));
    },
  });

  return (
    <div className="rounded-lg border border-line p-3">
      <div className="mb-2 text-xs font-medium text-dim">Метки</div>
      <div className="flex flex-wrap gap-1.5">
        {(labels.data ?? []).map((l) => {
          const on = attached.has(l.id);
          return (
            <button key={l.id} onClick={() => toggle.mutate(l)}
              className={`flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs ${
                on ? "border-accent/50 text-ink" : "border-line text-dim"}`}>
              <span className="size-2 rounded-full" style={{ background: l.color || "var(--dim)" }} />
              {l.name}
            </button>
          );
        })}
        {!adding && (
          <button onClick={() => setAdding(true)}
            className="flex items-center gap-1 rounded-full border border-dashed border-line px-2.5 py-1 text-xs text-dim">
            <AppIcon name="plus" className="size-3" /> метка
          </button>
        )}
      </div>

      {adding && (
        <div className="mt-2 flex flex-col gap-2">
          <input autoFocus value={name} onChange={(e) => setName(e.target.value)}
            placeholder="Название метки"
            onKeyDown={(e) => { if (e.key === "Enter" && name.trim()) create.mutate(); }}
            className="w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60" />
          <div className="flex items-center gap-2">
            {PALETTE.map((c) => (
              <button key={c} aria-label={`Цвет ${c}`} onClick={() => setColor(c)}
                className={`size-6 rounded-full border ${color === c ? "border-accent" : "border-line"}`}
                style={{ background: c }} />
            ))}
            <button className="ml-auto rounded-lg border border-line px-3 py-1.5 text-xs text-dim"
              onClick={() => setAdding(false)}>Отмена</button>
            <button disabled={!name.trim() || create.isPending}
              className="rounded-lg bg-accent-dim px-3 py-1.5 text-xs font-semibold text-accent disabled:opacity-40"
              onClick={() => create.mutate()}>Создать</button>
          </div>
        </div>
      )}
    </div>
  );
}
