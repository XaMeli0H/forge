import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type AttachmentT } from "../../api/client";
import { AppIcon } from "../AppIcon";
import { errText } from "../../lib/errText";

// Вложения карточки. Файлы лежат на диске сервера и приходят на телефон через
// тот же API, что и остальные данные, — отдельного облака для этого не нужно.

const INLINE_EXT = ["png", "jpg", "jpeg", "gif", "webp"];

function isImage(name: string): boolean {
  const ext = name.split(".").pop()?.toLowerCase() ?? "";
  return INLINE_EXT.includes(ext);
}

function humanSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} Б`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} КБ`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} МБ`;
}

export default function CardAttachments({ cardId, onChanged }: {
  cardId: string; onChanged: () => void;
}) {
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [err, setErr] = useState("");

  const key = ["card-attachments", cardId];
  const items = useQuery({
    queryKey: key,
    queryFn: () => api.get<AttachmentT[]>(`/cards/${cardId}/attachments`),
  });

  const refresh = () => { qc.invalidateQueries({ queryKey: key }); onChanged(); };
  const fail = (e: Error) => setErr(errText(e.message));

  const upload = useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return api.post(`/cards/${cardId}/attachments`, form);
    },
    onSuccess: () => { setErr(""); refresh(); }, onError: fail,
  });
  const remove = useMutation({
    mutationFn: (id: string) => api.del(`/attachments/${id}`),
    onSuccess: refresh, onError: fail,
  });

  return (
    <div className="rounded-lg border border-line p-3">
      <div className="mb-2 text-xs font-medium text-dim">Вложения</div>

      <div className="flex flex-col gap-2">
        {(items.data ?? []).map((a) => (
          <div key={a.id} className="flex items-center gap-2">
            {isImage(a.filename) ? (
              <img src={`/api/attachments/${a.id}`} alt={a.filename}
                className="size-10 shrink-0 rounded-lg border border-line object-cover" />
            ) : (
              <span className="flex size-10 shrink-0 items-center justify-center rounded-lg border border-line text-dim">
                📄
              </span>
            )}
            <a href={`/api/attachments/${a.id}`} target="_blank" rel="noreferrer"
              className="min-w-0 flex-1 truncate text-sm text-ink hover:text-accent">
              {a.filename}
              <span className="ml-2 text-xs text-dim">{humanSize(a.size_bytes)}</span>
            </a>
            <button onClick={() => remove.mutate(a.id)} aria-label={`Удалить ${a.filename}`}
              className="shrink-0 px-2 text-sm text-dim hover:text-neg">×</button>
          </div>
        ))}
      </div>

      {err && <div className="mt-1 text-sm text-neg">{err}</div>}

      <input ref={input} type="file" className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) upload.mutate(file);
          // Сбрасываем значение, иначе повторный выбор того же файла не
          // вызовет change и загрузка молча не произойдёт.
          e.target.value = "";
        }} />
      <button onClick={() => input.current?.click()} disabled={upload.isPending}
        className="mt-2 flex min-h-11 w-full items-center gap-1.5 rounded-lg border border-dashed border-line px-3 text-sm text-dim disabled:opacity-40">
        <AppIcon name="plus" className="size-4" />
        {upload.isPending ? "Загружаю…" : "Добавить файл"}
      </button>
    </div>
  );
}
