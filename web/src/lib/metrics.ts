export type MetricT = {
  id: string; title: string; unit: string; source: "manual" | "finance_auto";
  auto_kind: string | null; my_value: string | null;
  rival_kind: string; rival_label: string; rival_value: string | null;
  direction: "higher_wins" | "lower_wins"; is_green: boolean; hint: string;
};

export function scoreLine(metrics: MetricT[]): { green: number; total: number } {
  return { green: metrics.filter(m => m.is_green).length, total: metrics.length };
}

export function standing(m: MetricT): "впереди" | "догоняешь" | "—" {
  if (m.my_value === null || m.rival_value === null) return "—";
  return m.is_green ? "впереди" : "догоняешь";
}

/** Позиция отметки соперника на шкале 0..100, где 50 — моё значение.
 *  Шкала относительная: важен разрыв, а не абсолютные единицы.
 *
 *  Отметка — это положение РЕАЛЬНОГО числа соперника относительно моего на
 *  оси значений, а не индикатор «кто выигрывает» (для этого есть
 *  standing()/is_green с бэкенда): большее число соперника всегда правее,
 *  меньшее — левее, независимо от direction. direction в сигнатуре — часть
 *  публичного интерфейса метрики (см. §4.2.3), но саму отметку не
 *  переворачивает: у "lower_wins" числа продолжают идти по возрастанию
 *  слева направо, как и везде на шкале, иначе один и тот же разрыв в
 *  единицах метрики визуально «скакал» бы туда-обратно между карточками
 *  разного направления. */
export function rivalMarkPct(
  my: string | null, rival: string | null, _direction: MetricT["direction"],
): number {
  const a = Number(my), b = Number(rival);
  if (my === null || rival === null || !Number.isFinite(a) || !Number.isFinite(b)) return 50;
  const scale = Math.max(Math.abs(a), Math.abs(b));
  if (scale === 0) return 50;
  const lead = ((b - a) / scale) * 50;          // соперник впереди по числу → положительное
  return Math.max(0, Math.min(100, 50 + lead));
}
