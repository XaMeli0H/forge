import { useEffect } from "react";

const DURATION_MS = 1400; // §4.6: короче полутора секунд

// Плашка победы: показывается после закрытия хода дня и исчезает сама —
// onDone вызывается ровно один раз по таймеру, родитель убирает компонент
// из дерева (условный рендер), а не сам компонент прячет себя стилями.
export default function Celebration({ text, onDone }: { text: string; onDone: () => void }) {
  useEffect(() => {
    const t = setTimeout(onDone, DURATION_MS);
    return () => clearTimeout(t);
  }, [onDone]);
  return (
    <div role="status" aria-live="polite"
      className="fixed inset-x-0 bottom-24 z-50 flex justify-center px-4">
      {/* motion-safe: держит анимацию под prefers-reduced-motion — при
          «уменьшить движение» класс animate-[…] не применяется вовсе и
          плашка остаётся статичной, но видимой и читаемой (§4.6). */}
      <div className="rounded-xl border border-accent/50 bg-accent-dim px-4 py-2 text-sm font-semibold text-accent motion-safe:animate-[celebrate_1.4s_ease-out]">
        {text}
      </div>
    </div>
  );
}
