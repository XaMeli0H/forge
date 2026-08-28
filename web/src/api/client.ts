import { Unauthorized } from "../lib/auth";

export type AccountT = {
  id: string; name: string; currency: string; kind: string; is_active: boolean;
  parent_account_id: string | null; target_minor: number | null;
};
// kind: expense | income | transfer — под какой тумблер формы операции
// показывать категорию; transfer служебная, руками не выбирается.
export type CategoryT = {
  id: string; name: string; icon: string; parent_id: string | null; kind: string;
};
export type Tx = {
  id: string; account_id: string; amount_minor: number; currency: string;
  amount_base_minor: number; occurred_at: string; merchant: string; note: string;
  category_id: string | null; source: string; status: string; kind: string; debt_id: string | null;
  offsets_transaction_id: string | null; role: string | null;
};
export type PocketT = { id: string; name: string; balance_minor: number; target_minor: number | null };
export type DebtT = {
  id: string; direction: string; counterparty: string; amount_minor: number; currency: string;
  issued_at: string; due_date: string | null; status: string; note: string; repaid_minor: number;
  closed_manually: boolean; account_id: string | null; account_name: string | null;
};
export type Investment = {
  id: string; kind: string; name: string; currency: string; ticker: string | null;
  quantity: number | null; cost_minor: number; unit_price_minor: number | null;
  value_minor: number; price_source: string; last_priced_at: string | null;
  alert_price_minor: number | null; is_active: boolean; note: string;
};
// Пункт проработки цели: один из 17, задаёт эффективность.
export type GoalChecklistItemT = { key: string; done: boolean; note: string };
// Пункт свободного чек-листа карточки — как в Trello.
export type ChecklistItemT = {
  id: string; text: string; done: boolean; sort_order: number;
  generated_card_id: string | null;
};
export type ChecklistT = {
  id: string; name: string; sort_order: number;
  done: number; total: number; items: ChecklistItemT[];
};
export type GoalT = {
  id: string; title: string; target_minor: number | null; currency: string;
  due_date: string | null; pocket_id: string | null; pocket_name: string | null;
  saved_minor: number; status: string; note: string;
  pct: number | null; remaining_minor: number | null; days_left: number | null;
  sphere: string; year_vision: string; quarter_milestone: string; week_target: string;
  alt_paths: string[]; out_of_filter: boolean; stale: boolean;
  // Поштучные ответы фильтра 4 вопросов — форма редактирования заполняет ими
  // тумблеры; out_of_filter выше остаётся агрегатом для карточки.
  filter_has_score: boolean; filter_long_horizon: boolean; filter_matches_values: boolean;
  filter_uses_top_talents: boolean; filter_override_conscious: boolean;
  // Проработка цели по 17 пунктам. Прогресс приходит с сервера: авто-условия
  // смотрят в поля цели, и клиент их даже не знает.
  // Привязанная метрика: её счёт показывает пункт «Measurable» в проработке.
  metric_id: string | null; metric_title: string | null;
  start_date: string | null; pinned: boolean;
  review_rule: string | null; review_next_on: string | null; review_due: boolean;
  review_until: string | null;
  // Эффективность цели = качество её заполнения по 17 пунктам.
  card_id: string | null;
  effectiveness_done: number; effectiveness_total: number; effectiveness_pct: number;
  effectiveness: GoalChecklistItemT[];
};
export type NoteT = {
  id: string; title: string; body: string; created_at: string; updated_at: string;
};
export type VisitT = { date: string; streak_days: number; record_days: number };
export type MoveT = {
  id: string; date: string; goal_id: string; goal_title: string;
  goal_week_target: string; goal_year_vision: string;
  title: string; done: boolean; done_at: string | null;
  // Ход, выбранный из карточки доски: «Сделано» на Пульте закроет и её.
  card_id: string | null;
};
export type ObligationT = { id: string; title: string; taken_at: string; released_at: string | null };
export type ObligationsT = {
  active: ObligationT[]; released: ObligationT[];
  count: number; limit: number; over_limit: boolean;
};
export type Summary = {
  balance_base_minor: number;
  accounts: { id: string; name: string; currency: string; balance_minor: number; balance_base_minor: number }[];
  month: { spent_base_minor: number; prev_spent_base_minor: number };
  pockets: { total_minor: number; items: PocketT[] };
  debts: {
    lent_open_minor: number; borrowed_open_minor: number; overdue_count: number;
    next_due: { counterparty: string; due_date: string; direction: string } | null;
  };
  investments: { cost_base_minor: number; value_base_minor: number; count: number };
};
export type SeriesPoint = { at: string; value_base_minor: number; cost_base_minor?: number };
export type ManualMatch = { id: string; occurred_at: string; amount_minor: number; merchant: string };
export type ImportPreview = {
  rows: { booked: string; amount_minor: number; merchant: string; purpose: string;
          c24_category: string | null; category_id: string | null; category_name: string | null;
          needs_category: boolean; ask_always: boolean; external_id: string | null; duplicate: boolean;
          kind: string; manual_match: ManualMatch | null }[];
  total: number; duplicates: number; needs_category: number; unmapped: string[];
};
export type MerchantRuleT = {
  id: string; merchant_norm: string; category_id: string; category_name: string; created_at: string;
};

// --- Канбан-доски ---
// Иерархия: Цель → Доска → Колонка → Карточка (+подзадачи). Цель на карточке
// не хранится — она выводится по цепочке и приезжает уже развёрнутой в CardT.
export type LabelT = { id: string; name: string; color: string };
export type CardBriefT = {
  id: string; column_id: string; title: string;
  due_date: string | null; start_date: string | null; priority: string;
  done: boolean; sort_order: number; repeats: boolean; labels: LabelT[];
  checklist_done: number; checklist_total: number;
  comment_count: number; attachment_count: number;
  // Какой цели карточка служит (goal_id), какой целью является сама
  // (own_goal_id) и её эффективность.
  goal_id: string | null; goal_title: string | null;
  is_goal: boolean; own_goal_id: string | null; effectiveness_pct: number | null;
};
export type ColumnT = {
  id: string; board_id: string; name: string; color: string; sort_order: number;
  wip_limit: number | null; is_done: boolean; archived: boolean;
  card_count: number; over_limit: boolean; cards: CardBriefT[];
};
export type BoardT = {
  id: string; goal_id: string | null; goal_title: string | null;
  name: string; sort_order: number; archived: boolean;
};
export type BoardFullT = BoardT & { columns: ColumnT[] };
// Карточка в плоском списке — к бейджам доски добавлен путь: доска, цель и
// колонка. Без него в общем списке непонятно, откуда карточка взялась.
export type CardSearchT = CardBriefT & {
  board_id: string; board_name: string;
  column_name: string; archived: boolean;
};
export type CommentT = {
  id: string; card_id: string; body: string; created_at: string; updated_at: string;
};
export type CardEventT = {
  id: string; kind: string; payload: Record<string, string | null>; created_at: string;
};
export type CardActivityT = { comments: CommentT[]; events: CardEventT[] };
export type AttachmentT = {
  id: string; card_id: string; filename: string; mime: string;
  size_bytes: number; created_at: string;
};
export type CardT = {
  id: string; column_id: string;
  // goal_id — какой цели карточка служит; own_goal_id — какой целью она
  // является. Разные вопросы, поэтому разные поля.
  goal_id: string | null; own_goal_id: string | null; is_goal: boolean;
  board_id: string | null; board_name: string | null;
  goal_title: string | null;
  title: string; description: string; priority: string;
  start_date: string | null; due_date: string | null;
  done: boolean; done_at: string | null; sort_order: number;
  repeat_rule: string | null; repeat_until: string | null; archived: boolean;
  labels: LabelT[]; checklists: ChecklistT[];
  comment_count: number; attachment_count: number;
  created_at: string; updated_at: string;
};

const BASE = "/api";

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, headers: {}, credentials: "include" };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) {
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify(body);
  }
  const r = await fetch(BASE + path, init);
  if (r.status === 401) throw new Unauthorized((await r.text()) || r.statusText);
  if (!r.ok) throw new Error((await r.text()) || r.statusText);
  return r.status === 204 ? (undefined as T) : r.json();
}

export const api = {
  get: <T>(p: string) => req<T>("GET", p),
  post: <T>(p: string, b?: unknown) => req<T>("POST", p, b),
  patch: <T>(p: string, b?: unknown) => req<T>("PATCH", p, b),
  del: <T = void>(p: string) => req<T>("DELETE", p),
};
