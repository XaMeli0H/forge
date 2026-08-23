import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type CardActivityT } from "../../api/client";
import { errText } from "../../lib/errText";
import { eventText, eventTime } from "../../lib/eventText";
import { localDay } from "../../lib/dueDate";

// Комментарии и журнал грузятся по требованию — раскрытием секции. Тянуть
// историю при каждом открытии карточки незачем: смотрят её редко, а
// задержка через Tailscale заметна.

export default function CardActivity({ cardId, onCommented }: {
  cardId: string; onCommented: () => void;
}) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [body, setBody] = useState("");
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [err, setErr] = useState("");
  const today = localDay(new Date());

  const key = ["card-activity", cardId];
  const activity = useQuery({
    queryKey: key,
    queryFn: () => api.get<CardActivityT>(`/cards/${cardId}/activity`),
    enabled: open,
  });

  const refresh = () => { qc.invalidateQueries({ queryKey: key }); onCommented(); };
  const fail = (e: Error) => setErr(errText(e.message));

  const add = useMutation({
    mutationFn: () => api.post(`/cards/${cardId}/comments`, { body: body.trim() }),
    onSuccess: () => { setBody(""); refresh(); }, onError: fail,
  });
  const edit = useMutation({
    mutationFn: (id: string) => api.patch(`/comments/${id}`, { body: draft.trim() }),
    onSuccess: () => { setEditing(null); refresh(); }, onError: fail,
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.del(`/comments/${id}`),
    onSuccess: refresh, onError: fail,
  });

  if (!open) {
    return (
      <button onClick={() => setOpen(true)}
        className="rounded-lg border border-line px-3 py-2 text-sm text-dim">
        Комментарии и история
      </button>
    );
  }

  return (
    <div className="rounded-lg border border-line p-3">
      <div className="mb-2 flex items-center justify-between text-xs font-medium text-dim">
        <span>Комментарии и история</span>
        <button onClick={() => setOpen(false)}>свернуть</button>
      </div>

      {activity.isPending && <p className="text-sm text-dim">…</p>}

      <div className="flex flex-col gap-2">
        {(activity.data?.comments ?? []).map((c) => (
          <div key={c.id} className="rounded-lg bg-srf2 p-2.5">
            {editing === c.id ? (
              <>
                <textarea autoFocus value={draft} onChange={(e) => setDraft(e.target.value)}
                  className="w-full resize-y rounded-lg border border-line bg-srf px-2 py-1.5 text-sm outline-none focus:border-accent/60" />
                <div className="mt-1 flex gap-2 text-xs">
                  <button className="text-dim" onClick={() => setEditing(null)}>отмена</button>
                  <button className="ml-auto text-accent" disabled={!draft.trim()}
                    onClick={() => edit.mutate(c.id)}>сохранить</button>
                </div>
              </>
            ) : (
              <>
                <div className="whitespace-pre-wrap text-sm">{c.body}</div>
                <div className="mt-1 flex items-center gap-2 text-xs text-dim">
                  <span>{eventTime(c.created_at, today)}</span>
                  <button onClick={() => { setEditing(c.id); setDraft(c.body); }}>править</button>
                  <button className="hover:text-neg" onClick={() => remove.mutate(c.id)}>удалить</button>
                </div>
              </>
            )}
          </div>
        ))}
      </div>

      <textarea value={body} onChange={(e) => setBody(e.target.value)} rows={2}
        placeholder="Комментарий"
        className="mt-2 w-full resize-y rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60" />
      {err && <div className="mt-1 text-sm text-neg">{err}</div>}
      <button disabled={!body.trim() || add.isPending} onClick={() => add.mutate()}
        className="mt-1 rounded-lg bg-accent-dim px-3 py-1.5 text-xs font-semibold text-accent disabled:opacity-40">
        Добавить
      </button>

      {(activity.data?.events.length ?? 0) > 0 && (
        <div className="mt-3 border-t border-line pt-2">
          <div className="mb-1 text-xs text-dim">История</div>
          <div className="flex flex-col gap-0.5 text-xs text-dim">
            {activity.data!.events.map((e) => (
              <div key={e.id} className="flex gap-2">
                <span className="shrink-0 tabular-nums">{eventTime(e.created_at, today)}</span>
                <span className="min-w-0 flex-1">{eventText(e)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
