import { useEffect } from "react";

/** Закрыть по Escape. Модалку карточки открывают десятки раз в день, и
 *  тянуться мышью к крестику каждый раз — лишнее движение.
 *  Обработчик висит на документе: фокус может быть в любом поле формы. */
export function useEscape(onClose: () => void): void {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);
}
