"use client";

/**
 * Procurement + supplier hooks. New endpoints (/api/buyer/*) are fully typed from OpenAPI.
 * The older v0.3 endpoints return untyped dicts; their shapes are described here from real responses.
 * TODO(phase-3): add response_model to the legacy routers and drop these hand-written types.
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap, type Schemas } from "./client";

export type Dashboard = Schemas["Dashboard"];
export type RequestRow = Schemas["RequestRow"];
export type OrderRow = Schemas["OrderRow"];

export type SpecAttr = { key: string; value: string | number | boolean | null; type: string; unit: string | null; mandatory: boolean; match_kind: string; source?: string };
export type BriefData = {
  product: string;
  quantity: number;
  quantity_unit: string;
  attributes: SpecAttr[];
  destination_city: string | null;
  destination_country: string;
  required_arrival: string | null;
  budget_amount: string | null;
  budget_currency: string | null;
  additional_conditions: string[];
  language: string;
  [k: string]: unknown;
};
export type ProcRequest = {
  id: string;
  title: string;
  status: string;
  language: string;
  agent_mode: number;
  paused: boolean;
  target_currency: string;
  created_at: string | null;
  selected_quotation_id: string | null;
  brief: { version: number; data: BriefData; extractor: string; approved: boolean };
  agent_policy: Record<string, unknown>;
  messages: { role: "user" | "assistant" | "system"; content: string; meta: Record<string, unknown>; at: string | null }[];
  questions?: string[];
};
export type ConvSummary = {
  id: string;
  supplier_id: string;
  supplier: string;
  country: string | null;
  status: string;
  language: string;
  round: number;
  channel: "platform" | "email" | string;
  autopilot: boolean;
  price_history: { version: number; unit_price: string; currency: string; at: string | null }[];
  first_price: string | null;
  current_price: string | null;
  currency: string | null;
  savings_percent: string | null;
  draft: { id: string; body: string; status: string } | null;
  open_questions: number;
  messages: number;
  last_message: string | null;
};
export type ConvMessage = {
  id: string;
  direction: "inbound" | "outbound";
  subject: string;
  body: string;
  status: string;
  sent_by: string;
  flags: Record<string, unknown>;
  at: string;
};
export type Conversation = { id: string; thread_ref: string; supplier: string; channel: string; messages: ConvMessage[]; quotations: { id: string; version: number; status: string; unit_price: string | null; currency: string | null; moq: number | null; incoterm: string | null }[] };
export type Ranked = {
  position: number;
  quotation_id: string;
  supplier: string;
  eligibility: string;
  landed_total: string;
  arrival: string | null;
  verification_level: string;
  supplier_type: string;
  score: number;
  score_parts: Record<string, number>;
  why: string[];
  warnings: string[];
  labels: string[];
};
export type OfferDetail = {
  supplier: { id: string; name: string; country: string | null; type: string };
  risk: { verification_level: string; reliability: number; risk_level: string; blocked: boolean; signals: { severity: string; code: string; explanation: string }[] };
  eligibility: { eligibility: string; compliance_score: number; failed_mandatory: string[]; matches: { key: string; required: unknown; offered: unknown; status: string }[] };
  landed_cost: { target_currency: string; total_known: string; is_complete: boolean; missing_components: string[] } | null;
  quotation: { unit_price: string | null; currency: string | null; moq: number | null; incoterm: string | null; payment_terms: string | null; valid_until: string | null; estimated_arrival: string | null; version: number };
};
export type Comparison = {
  target_currency: string;
  ranking: { ranked: Ranked[]; highlights: Record<string, string | null>; excluded: { quotation_id: string; supplier: string; reason: string }[]; weights: Record<string, number> };
  details: Record<string, OfferDetail>;
};
export type Supplier = { supplier_id: string; name: string; country: string | null; type: string; website: string | null; status: string; relevance: string; has_email: boolean; conversation_id: string | null; sources: string[] };
export type Question = { id: string; kind: string; text: string; status: string; answer: string | null; conversation_id: string | null; at: string | null };
export type Activity = { agent_actions: { agent: string; action: string; allowed: boolean; reason: string; at: string }[]; timeline: { from: string; to: string; actor: string; at: string }[] };
export type CatalogProduct = {
  id: string;
  title: string;
  category: string;
  description: string;
  attributes: Record<string, string>;
  currency: string;
  list_price: string;
  price_from: string;
  tiers: { min_qty: number; price: string }[];
  moq: number;
  lead_days: number | null;
  incoterm: string;
  ships_from: string | null;
  sponsored: boolean;
  is_active: boolean;
  floor_price?: string | null;
  keywords?: string;
  seller?: { name: string; country: string | null; type: string; verification_level: string };
  for_you?: boolean;
};

const get = <T,>(path: string) =>
  fetchJson<T>(path, { method: "GET" });

async function fetchJson<T>(path: string, init: RequestInit & { json?: unknown }): Promise<T> {
  // Untyped legacy routes go through the same authenticated client as the typed ones.
  const { auth, ApiError } = await import("./client");
  const res = await fetch(path, {
    ...init,
    headers: { ...(init.json !== undefined ? { "content-type": "application/json" } : {}), ...(auth.token ? { Authorization: `Bearer ${auth.token}` } : {}) },
    body: init.json !== undefined ? JSON.stringify(init.json) : init.body,
  });
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, typeof data?.detail === "string" ? data.detail : res.statusText);
  return data as T;
}
const post = <T,>(path: string, json?: unknown) => fetchJson<T>(path, { method: "POST", json: json ?? {} });
const put = <T,>(path: string, json: unknown) => fetchJson<T>(path, { method: "PUT", json });

/* ── buyer (typed) ── */
export const useDashboard = () => useQuery({ queryKey: ["buyer", "dashboard"], queryFn: () => unwrap(api.GET("/api/buyer/dashboard")) });
export const useRequests = () => useQuery({ queryKey: ["buyer", "requests"], queryFn: () => unwrap(api.GET("/api/buyer/requests")) });
export const useOrders = () => useQuery({ queryKey: ["buyer", "orders"], queryFn: () => unwrap(api.GET("/api/buyer/orders")) });
export const useOrg = () => useQuery({ queryKey: ["buyer", "org"], queryFn: () => unwrap(api.GET("/api/buyer/organization")) });
export function useSaveOrg() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Schemas["OrgIn"]) => unwrap(api.PUT("/api/buyer/organization", { body })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["buyer"] }),
  });
}

/* ── request lifecycle (legacy dict routes) ── */
export const useRequest = (id: string) =>
  useQuery({ queryKey: ["req", id], queryFn: () => get<ProcRequest>(`/api/procurements/${id}`), refetchInterval: (q) => (q.state.data?.status === "draft" ? false : 20_000) });
export const useConversations = (id: string, enabled = true) =>
  useQuery({ queryKey: ["req", id, "convs"], queryFn: () => get<ConvSummary[]>(`/api/procurements/${id}/conversations`), enabled });
export const useConversation = (cid: string | null) =>
  useQuery({ queryKey: ["conv", cid], queryFn: () => get<Conversation>(`/api/conversations/${cid}`), enabled: !!cid });
export const useComparison = (id: string, enabled = true) =>
  useQuery({ queryKey: ["req", id, "comparison"], queryFn: () => get<Comparison>(`/api/procurements/${id}/comparison`), enabled, placeholderData: keepPreviousData });
export const useSuppliers = (id: string, enabled = true) =>
  useQuery({ queryKey: ["req", id, "suppliers"], queryFn: () => get<Supplier[]>(`/api/procurements/${id}/suppliers`), enabled });
export const useQuestions = (id: string, enabled = true) =>
  useQuery({ queryKey: ["req", id, "questions"], queryFn: () => get<Question[]>(`/api/procurements/${id}/questions`), enabled });
export const useActivity = (id: string, enabled = true) =>
  useQuery({ queryKey: ["req", id, "activity"], queryFn: () => get<Activity>(`/api/procurements/${id}/activity`), enabled });

export function useReqMutations(id: string) {
  const qc = useQueryClient();
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["req", id] });
    qc.invalidateQueries({ queryKey: ["buyer"] });
  };
  const useM = <A, R>(fn: (a: A) => Promise<R>) => useMutation<R, Error, A>({ mutationFn: fn, onSuccess: refresh });
  return {
    chat: useM((text: string) => post<ProcRequest>(`/api/procurements/${id}/chat`, { text })),
    editBrief: useM((brief: BriefData) => put<ProcRequest>(`/api/procurements/${id}/brief`, brief)),
    approve: useM(() => post<ProcRequest>(`/api/procurements/${id}/approve-brief`)),
    policy: useM((body: Record<string, unknown>) => put(`/api/procurements/${id}/policy`, body)),
    negotiateAll: useM((send: boolean) => post(`/api/procurements/${id}/negotiate-all?send=${send}`)),
    bafo: useM(() => post(`/api/procurements/${id}/bafo`)),
    select: useM((quotation_id: string) => post(`/api/procurements/${id}/select`, { quotation_id })),
    marketplace: useM(() => post<{ offers: unknown[] }>(`/api/procurements/${id}/marketplace`)),
    discover: useM(() => post<{ status: string; detail?: string }>(`/api/procurements/${id}/discover`)),
    addSupplier: useM((body: Record<string, unknown>) => post(`/api/procurements/${id}/suppliers`, body)),
    lifecycle: useM((action: "pause" | "resume" | "cancel") => post(`/api/procurements/${id}/lifecycle/${action}`)),
    sendDraft: useM(({ cid, mid, body }: { cid: string; mid: string; body?: string }) => post(`/api/conversations/${cid}/messages/${mid}/send`, { body })),
    discardDraft: useM(({ cid, mid }: { cid: string; mid: string }) => post(`/api/conversations/${cid}/messages/${mid}/discard`)),
    answer: useM(({ qid, answer, dismiss }: { qid: string; answer: string; dismiss?: boolean }) => post(`/api/questions/${qid}`, { answer, dismiss: !!dismiss })),
  };
}

export function useCreateRequest() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (text: string) => post<ProcRequest>("/api/procurements", { text, target_currency: "UZS" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["buyer"] }),
  });
}

export const useRecommended = () => useQuery({ queryKey: ["catalog", "recommended"], queryFn: () => get<CatalogProduct[]>("/api/catalog/recommended?limit=6") });
export function useRequestFromProduct() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ pid, quantity, city }: { pid: string; quantity: number; city: string }) =>
      post<{ id: string }>(`/api/catalog/products/${pid}/request`, { quantity, destination_city: city }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["buyer"] }),
  });
}

export const useTelegramLink = () => useMutation({ mutationFn: () => post<{ code: string; url: string | null; configured: boolean }>("/api/me/telegram-link") });

/* ── supplier (legacy dict routes) ── */
export type SellerMe = { supplier_id: string; name: string; country: string | null; website: string | null; address: string | null; supplier_type: string; about: string; rules: Record<string, unknown>; verification: { verification_level: string }; telegram_linked: boolean };
export type InboxItem = {
  id: string;
  status: string;
  round: number;
  buyer: string;
  request: { product: string; quantity: number; unit: string; city: string | null; needed_by: string | null; specs: Record<string, unknown> };
  product: string | null;
  current_price: string | null;
  currency: string | null;
  buyer_offer: string | null;
  selected: boolean;
  updated: string | null;
  tactic?: "anchor" | "volume" | "payment" | "bafo" | null;
  deposit_offer?: string | null;
  fast_payment?: boolean;
  ai_buyer?: boolean;
  closed?: boolean;
  messages?: { from: "buyer" | "seller" | "seller_agent"; body: string; at: string | null }[];
  price_history?: { version: number; unit_price: string; by: string }[];
};
export const useSellerMe = () => useQuery({ queryKey: ["seller", "me"], queryFn: () => get<SellerMe>("/api/seller/me") });
export const useSellerStats = () => useQuery({ queryKey: ["seller", "stats"], queryFn: () => get<{ requests: number; active: number; won: number; products: number }>("/api/seller/stats") });
export const useInbox = () => useQuery({ queryKey: ["seller", "inbox"], queryFn: () => get<InboxItem[]>("/api/seller/inbox") });
export const useInboxItem = (cid: string) => useQuery({ queryKey: ["seller", "conv", cid], queryFn: () => get<InboxItem>(`/api/seller/conversations/${cid}`) });
export type ReplyTemplate = { title: string; text: string };
export const useReplyTemplates = () => useQuery({ queryKey: ["seller", "templates"], queryFn: () => get<ReplyTemplate[]>("/api/seller/templates") });
export const useMyProducts = () => useQuery({ queryKey: ["seller", "products"], queryFn: () => get<CatalogProduct[]>("/api/seller/products") });

export function useSellerMutations() {
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ["seller"] });
  return {
    respond: useMutation({
      mutationFn: ({ cid, action, price, note }: { cid: string; action: "accept" | "counter" | "decline"; price?: number; note?: string }) =>
        post(`/api/seller/conversations/${cid}/respond`, { action, price, note: note ?? "" }),
      onSuccess: refresh,
    }),
    reply: useMutation({
      mutationFn: ({ cid, text }: { cid: string; text: string }) =>
        post<{ status: string; understood: { action: "accept" | "counter" | "decline"; price: string | null; deposit_percent: string | null } }>(
          `/api/seller/conversations/${cid}/reply`,
          { text },
        ),
      onSuccess: refresh,
    }),
    templates: useMutation({ mutationFn: (body: ReplyTemplate[]) => put<ReplyTemplate[]>("/api/seller/templates", body), onSuccess: refresh }),
    saveProduct: useMutation({
      mutationFn: ({ id, body }: { id?: string; body: Record<string, unknown> }) => (id ? put(`/api/seller/products/${id}`, body) : post("/api/seller/products", body)),
      onSuccess: refresh,
    }),
    hideProduct: useMutation({ mutationFn: (id: string) => fetchJson(`/api/seller/products/${id}`, { method: "DELETE" }), onSuccess: refresh }),
    profile: useMutation({ mutationFn: (body: Record<string, unknown>) => put("/api/seller/profile", body), onSuccess: refresh }),
    rules: useMutation({ mutationFn: (body: Record<string, unknown>) => put("/api/seller/rules", body), onSuccess: refresh }),
  };
}

export async function register(body: { email: string; password: string; full_name: string; organization_name: string; account_type: "buyer" | "seller"; locale: string }) {
  return post<{ token: string; organization_id: string }>("/api/auth/register", body);
}
