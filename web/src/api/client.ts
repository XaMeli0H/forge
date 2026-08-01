export type AccountT = { id: string; name: string; currency: string; kind: string; is_active: boolean };
export type CategoryT = { id: string; name: string; icon: string; parent_id: string | null };
export type Tx = {
  id: string; account_id: string; amount_minor: number; currency: string;
  amount_base_minor: number; occurred_at: string; merchant: string; note: string;
  category_id: string | null; source: string; status: string;
};
export type Summary = {
  balance_base_minor: number;
  accounts: { id: string; name: string; currency: string; balance_minor: number; balance_base_minor: number }[];
  month: { spent_base_minor: number; prev_spent_base_minor: number };
};
export type ImportPreview = {
  rows: { booked: string; amount_minor: number; merchant: string; purpose: string;
          c24_category: string | null; category_name: string | null; duplicate: boolean }[];
  total: number; duplicates: number; unmapped: string[];
};

const BASE = "/api";

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, headers: {} };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) {
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify(body);
  }
  const r = await fetch(BASE + path, init);
  if (!r.ok) throw new Error((await r.text()) || r.statusText);
  return r.status === 204 ? (undefined as T) : r.json();
}

export const api = {
  get: <T>(p: string) => req<T>("GET", p),
  post: <T>(p: string, b?: unknown) => req<T>("POST", p, b),
  patch: <T>(p: string, b?: unknown) => req<T>("PATCH", p, b),
  del: (p: string) => req<void>("DELETE", p),
};
