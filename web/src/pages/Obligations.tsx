import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type ObligationsT, type ObligationT } from "../api/client";
import { errText } from "../lib/errText";
import { parseOverloadConflict, type ObligationConflict } from "../lib/obligationConflict";

const FIELD = "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60 disabled:opacity-50";

// Диалог перегруза хранит не только тело 409, но и «что переделать» после
// того, как слот освободится — без этого пришлось бы протаскивать через
// стейт отдельно тип действия (add/restore) и его аргументы.
type Conflict = { data: ObligationConflict; retry: (force: boolean) => void };

function ObligationRow({ o, action, actionLabel, pending }: {
  o: ObligationT; action: () => void; actionLabel: string; pending: boolean;
}) {
  return (
    <div className="flex items-center justify-between gap-2 rounded-xl border border-line bg-srf px-4 py-3">
      <span className="text-sm">{o.title}</span>
      <button className="shrink-0 rounded-lg border border-line px-2.5 py-1.5 text-xs text-dim disabled:opacity-40"
        disabled={pending} onClick={action}>{actionLabel}</button>
    </div>
  );
}

function ConflictDialog({ conflict, pending, onPickRelease, onOverride, onCancel }: {
  conflict: ObligationConflict; pending: boolean;
  onPickRelease: (id: string) => void; onOverride: () => void; onCancel: () => void;
}) {
  const [picked, setPicked] = useState("");
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" onClick={onCancel}>
      <div className="w-full max-w-sm rounded-2xl border border-line bg-srf-over p-4" onClick={e => e.stopPropagation()}>
        <h2 className="mb-3 text-base font-semibold">{conflict.message}</h2>
        <div className="flex flex-col gap-1.5">
          {conflict.active.map(a => (
            <label key={a.id} className="flex items-center gap-2 rounded-lg border border-line px-3 py-2 text-sm">
              <input type="radio" name="release-pick" checked={picked === a.id} onChange={() => setPicked(a.id)} />
              {a.title}
            </label>
          ))}
        </div>
        <div className="mt-4 flex flex-wrap justify-end gap-2">
          <button className="rounded-lg border border-line px-3 py-2 text-sm text-dim" onClick={onCancel}>Отмена</button>
          <button className="rounded-lg border border-neg/40 px-3 py-2 text-sm text-neg disabled:opacity-40"
            disabled={pending} onClick={onOverride}>Беру осознанно</button>
          <button className="rounded-lg bg-accent-dim px-3 py-2 text-sm font-semibold text-accent disabled:opacity-40"
            disabled={!picked || pending} onClick={() => onPickRelease(picked)}>Снять это</button>
        </div>
      </div>
    </div>
  );
}

export default function Obligations() {
  const qc = useQueryClient();
  const obligations = useQuery({ queryKey: ["obligations"], queryFn: () => api.get<ObligationsT>("/obligations") });
  const [title, setTitle] = useState("");
  const [err, setErr] = useState("");
  const [conflict, setConflict] = useState<Conflict | null>(null);

  // Ключ "obligations" общий с Пультом (см. Pult.tsx) — снятие/добавление
  // здесь сразу обновит счётчик там при следующем переходе.
  const invalidate = () => qc.invalidateQueries({ queryKey: ["obligations"] });

  const add = useMutation({
    mutationFn: (body: { title: string; force: boolean }) => api.post<ObligationT>("/obligations", body),
    onSuccess: () => { setTitle(""); setErr(""); setConflict(null); invalidate(); },
    onError: (e: Error, vars) => {
      const c = parseOverloadConflict(e.message);
      if (c) { setConflict({ data: c, retry: force => add.mutate({ title: vars.title, force }) }); return; }
      setErr(errText(e.message));
    },
  });
  const restore = useMutation({
    mutationFn: (vars: { id: string; force: boolean }) =>
      api.post<ObligationT>(`/obligations/${vars.id}/restore${vars.force ? "?force=true" : ""}`),
    onSuccess: () => { setErr(""); setConflict(null); invalidate(); },
    onError: (e: Error, vars) => {
      const c = parseOverloadConflict(e.message);
      if (c) { setConflict({ data: c, retry: force => restore.mutate({ id: vars.id, force }) }); return; }
      setErr(errText(e.message));
    },
  });
  const release = useMutation({
    mutationFn: (id: string) => api.post<ObligationT>(`/obligations/${id}/release`),
    onSuccess: invalidate,
    onError: (e: Error) => setErr(errText(e.message)),
  });

  const canAdd = !!title.trim() && !add.isPending;
  const data = obligations.data;
  const busy = add.isPending || restore.isPending || release.isPending;

  return (
    <div className="p-4 md:p-6">
      <div className="mb-4 flex items-center justify-between md:max-w-xl">
        <h1 className="text-lg font-semibold">Обязательства</h1>
        <span className={`text-sm font-semibold ${data?.over_limit ? "text-neg" : ""}`}>
          {data?.count ?? 0} / {data?.limit ?? 5}
        </span>
      </div>
      {data?.over_limit && (
        <p className="mb-3 text-sm text-neg md:max-w-xl">перегруз — что снимешь?</p>
      )}

      <div className="mb-5 flex flex-wrap gap-2 md:max-w-xl">
        <input className={`${FIELD} min-w-36 flex-1`} placeholder="Новое обязательство" value={title}
          onChange={e => setTitle(e.target.value)}
          onKeyDown={e => { if (e.key === "Enter" && canAdd) add.mutate({ title: title.trim(), force: false }); }} />
        <button onClick={() => add.mutate({ title: title.trim(), force: false })} disabled={!canAdd}
          className="rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40">Взять</button>
      </div>
      {err && <div className="mb-3 text-sm text-neg md:max-w-xl">{err}</div>}

      <div className="flex flex-col gap-5 md:max-w-xl">
        <section>
          <h2 className="mb-2 text-xs uppercase tracking-wider text-dim">Активные</h2>
          <div className="flex flex-col gap-2">
            {(data?.active ?? []).map(o => (
              <ObligationRow key={o.id} o={o} actionLabel="✓ снять" pending={busy}
                action={() => release.mutate(o.id)} />
            ))}
            {data && data.active.length === 0 && <p className="text-sm text-dim">пусто</p>}
          </div>
        </section>
        {data && data.released.length > 0 && (
          <section>
            <h2 className="mb-2 text-xs uppercase tracking-wider text-dim">Снятые</h2>
            <div className="flex flex-col gap-2">
              {data.released.map(o => (
                <ObligationRow key={o.id} o={o} actionLabel="вернуть" pending={busy}
                  action={() => restore.mutate({ id: o.id, force: false })} />
              ))}
            </div>
          </section>
        )}
      </div>

      {conflict && (
        <ConflictDialog key={conflict.data.active.map(a => a.id).join(",")} conflict={conflict.data} pending={busy}
          onCancel={() => setConflict(null)}
          onOverride={() => conflict.retry(true)}
          // Ретрай после «снять это» — с force, а не без него. Причина: если
          // счётчик был выше лимита не на 1 (напр. 6/5 — до этого уже
          // проходили через «Беру осознанно»), снятие одного даёт 5, что всё
          // ещё не строго меньше лимита — сервер откажет опять, и тот же
          // диалог откроется заново с тем же (устаревшим) выбором радио: тихо
          // потраченное снятие, которое пользователь не может объяснить
          // (баг-репорт №4). Выбор снять именно этот пункт — уже осознанное
          // решение освободить место под новое, так что вместо повторного
          // раунда без force сразу форсируем: результат идентичен обычному
          // пути, когда снятия хватило, и предсказуемо завершает диалог,
          // когда не хватило (тот же исход, что дал бы явный «Беру
          // осознанно» после снятия).
          onPickRelease={id => release.mutate(id, { onSuccess: () => conflict.retry(true) })} />
      )}
    </div>
  );
}
