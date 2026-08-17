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
 *  Полоса рядом (в MetricCard) закрашена по is_green — то есть уже читается
 *  в системе координат «кто выигрывает». Отметка соперника обязана жить в
 *  той же системе координат, иначе один виджет говорит две противоположные
 *  вещи одновременно: зелёная полоса «я впереди» и отметка соперника у
 *  правого края «на самом деле нет». Поэтому направление разворачивается
 *  по direction: для lower_wins больший разрыв в сторону «хуже» уводит
 *  отметку влево (в мою, выигрышную, сторону), а не вправо по сырому числу. */
export function rivalMarkPct(
  my: string | null, rival: string | null, direction: MetricT["direction"],
): number {
  const a = Number(my), b = Number(rival);
  if (my === null || rival === null || !Number.isFinite(a) || !Number.isFinite(b)) return 50;
  const scale = Math.max(Math.abs(a), Math.abs(b));
  if (scale === 0) return 50;
  const lead = ((b - a) / scale) * 50;          // соперник впереди по числу → положительное
  const signed = direction === "higher_wins" ? lead : -lead;
  return Math.max(0, Math.min(100, 50 + signed));
}
