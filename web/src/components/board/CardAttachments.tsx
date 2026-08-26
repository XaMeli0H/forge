import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type AttachmentT } from "../../api/client";
import { AppIcon } from "../AppIcon";
import { errText } from "../../lib/errText";
import { pastedName } from "../../lib/pastedName";

// Вложения карточки. Файлы лежат на диске сервера и приходят на телефон через
// тот же API, что и остальные данные, — отдельного облака для этого не нужно.
//
// Картинки показываются миниатюрами, а не строкой с именем: вложение к задаче
// почти всегда скриншот, и по имени файла его не узнать — нужно видеть, что
// внутри. Открывается такая миниатюра просмотром поверх карточки, а не
// вкладкой браузера: уходить из карточки, чтобы взглянуть на скриншот, —
// потерять место, где работал.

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

/** Картинка на весь экран поверх карточки. */
function ImageViewer({ attachment, onClose }: { attachment: AttachmentT; onClose: () => void }) {
  useEffect(() => {
    // Escape ловим на перехвате и глушим остальные обработчики: у модалки
    // карточки свой useEscape на документе, и без этого один Escape закрыл бы
    // заодно и её — выйдя из просмотра, пользователь остался бы без карточки.
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      e.stopImmediatePropagation();
      onClose();
    };
    document.addEventListener("keydown", onKey, true);
    return () => document.removeEventListener("keydown", onKey, true);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/80 p-4"
      onClick={onClose}>
      <button onClick={onClose} aria-label="Закрыть просмотр"
        className="absolute right-4 top-4 flex size-9 items-center justify-center rounded-lg border border-line bg-srf-over text-dim">
        <AppIcon name="close" className="size-4" />
      </button>
      <img src={`/api/attachments/${attachment.id}`} alt={attachment.filename}
        onClick={(e) => e.stopPropagation()}
        className="max-h-[90dvh] max-w-full rounded-lg object-contain" />
    </div>
  );
}

export default function CardAttachments({ cardId, onChanged }: {
  cardId: string; onChanged: () => void;
}) {
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [err, setErr] = useState("");
  const [viewing, setViewing] = useState<AttachmentT | null>(null);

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

  const send = upload.mutate;
  useEffect(() => {
    // Скриншот из буфера — обычный способ приложить к задаче то, что видишь
    // на экране, и лишний круг «сохранить файл → найти его в диалоге» здесь
    // ничего не добавляет. Обработчик висит на документе, потому что карточка
    // открыта одна и вставляют, не целясь: фокус может быть в любом поле.
    const onPaste = (e: ClipboardEvent) => {
      const files = Array.from(e.clipboardData?.files ?? []);
      // Файлов в буфере нет — это вставка текста в описание или комментарий,
      // и перехватывать её нельзя.
      if (!files.length) return;
      e.preventDefault();
      const now = new Date();
      for (const file of files) {
        send(new File([file], pastedName(file.name, file.type, now), { type: file.type }));
      }
    };
    document.addEventListener("paste", onPaste);
    return () => document.removeEventListener("paste", onPaste);
  }, [send]);

  const all = items.data ?? [];
  const images = all.filter((a) => isImage(a.filename));
  const files = all.filter((a) => !isImage(a.filename));

  return (
    <div className="rounded-lg border border-line p-3">
      <div className="mb-2 text-xs font-medium text-dim">Вложения</div>

      {images.length > 0 && (
        <div className="mb-2 grid grid-cols-2 gap-2">
          {images.map((a) => (
            <div key={a.id} className="relative">
              <button onClick={() => setViewing(a)} className="block w-full"
                aria-label={`Открыть ${a.filename}`}>
                <img src={`/api/attachments/${a.id}`} alt={a.filename}
                  className="h-28 w-full rounded-lg border border-line object-cover" />
              </button>
              <button onClick={() => remove.mutate(a.id)} aria-label={`Удалить ${a.filename}`}
                className="absolute right-1 top-1 flex size-7 items-center justify-center rounded-lg bg-black/60 text-sm text-dim hover:text-neg">
                ×
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-col gap-2">
        {files.map((a) => (
          <div key={a.id} className="flex items-center gap-2">
            <span className="flex size-10 shrink-0 items-center justify-center rounded-lg border border-line text-dim">
              📄
            </span>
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
      <p className="mt-1 hidden text-xs text-dim md:block">
        Скриншот из буфера — ⌘V прямо здесь.
      </p>

      {viewing && <ImageViewer attachment={viewing} onClose={() => setViewing(null)} />}
    </div>
  );
}
