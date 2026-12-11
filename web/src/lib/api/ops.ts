"use client";

/**
 * Phase 3 hooks: order execution (contract → signatures → payment → logistics → delivery), international RFQs,
 * negotiation controls, billing and admin queues. Billing/admin queue routes are typed from OpenAPI; the older
 * execution routes are described here from their responses.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, api, auth, unwrap, type Schemas } from "./client";

async function call<T>(path: string, init: { method?: string; json?: unknown; form?: FormData; headers?: Record<string, string> } = {}): Promise<T> {
  const res = await fetch(path, {
    method: init.method ?? "GET",
    headers: {
      ...(init.json !== undefined ? { "content-type": "application/json" } : {}),
      ...(auth.token ? { Authorization: `Bearer ${auth.token}` } : {}),
      ...(init.headers ?? {}),
    },
    body: init.form ?? (init.json !== undefined ? JSON.stringify(init.json) : undefined),
  });
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, typeof data?.detail === "string" ? data.detail : res.statusText);
  return data as T;
}
const fileForm = (file: File) => {
  const f = new FormData();
  f.append("file", file);
  return f;
};

/* ── shapes of the execution routes ── */
export type Contract = {
  contract_id: string;
  status: "draft" | "buyer_approved" | "supplier_accepted" | "signed" | "void" | string;
  versions: { version: number; sha256: string; content_md: string; created_by: string }[];
  signatures: { party: "buyer" | "supplier"; method: string; status: string }[];
};
export type Breakdown = { rows: { item: string; amount: string | null; currency?: string; status?: string }[]; estimated_payable: string; currency: string; complete: boolean; note?: string };
export type Payment = { payment_id: string; status: string; amount: string; currency: string; breakdown: Breakdown; instructions: string | null; proof_uploaded: boolean };
export type LogisticsQuote = {
  id: string;
  option: string;
  partner: string | null;
  mode: string;
  transit_days: number | null;
  components: { component: string; amount: string; currency: string; status: string }[];
  totals_by_currency: Record<string, string>;
  has_estimates: boolean;
  insurance: string;
  customs: string;
  selected: boolean;
};
export type Shipment = { id: string; status: string; carrier: string | null; tracking_number: string | null; events: { status: string; location: string | null; note: string; at: string }[] } | null;
export type Rfq = { rfq_id: string; reference?: string; subject: string; body: string; language: string; approved?: boolean; recipients?: { supplier_id: string; status: string; reason: string | null }[] } | null;

const on = (status: string | undefined, set: string[]) => !!status && set.includes(status);
const AFTER_SELECT = ["contract_preparation", "awaiting_signature", "awaiting_payment", "payment_confirmed", "production", "ready_for_shipment", "in_transit", "customs_processing", "out_for_delivery", "delivered", "inspection", "completed", "disputed"];
const AFTER_SIGN = AFTER_SELECT.slice(2);

export function useOrder(rid: string, status: string | undefined) {
  const contract = useQuery({
    queryKey: ["order", rid, "contract"],
    queryFn: () => call<Contract>(`/api/procurements/${rid}/contract`).catch((e) => (e instanceof ApiError && e.status === 404 ? null : Promise.reject(e))),
    enabled: on(status, AFTER_SELECT),
  });
  const contacts = useQuery({ queryKey: ["order", rid, "contacts"], queryFn: () => unwrap(api.GET("/api/procurements/{rid}/supplier-contacts", { params: { path: { rid } } })), enabled: on(status, AFTER_SELECT) });
  const breakdown = useQuery({ queryKey: ["order", rid, "breakdown"], queryFn: () => call<Breakdown>(`/api/procurements/${rid}/payment-breakdown`), enabled: on(status, AFTER_SELECT) });
  const payments = useQuery({ queryKey: ["order", rid, "payments"], queryFn: () => call<Payment[]>(`/api/procurements/${rid}/payments`), enabled: on(status, AFTER_SIGN) });
  const options = useQuery({ queryKey: ["billing", "payment-options"], queryFn: () => unwrap(api.GET("/api/billing/payment-options")), enabled: on(status, AFTER_SIGN) });
  const logistics = useQuery({ queryKey: ["order", rid, "logistics"], queryFn: () => call<LogisticsQuote[]>(`/api/procurements/${rid}/logistics-quotes`), enabled: on(status, AFTER_SIGN) });
  const shipment = useQuery({ queryKey: ["order", rid, "shipment"], queryFn: () => call<Shipment>(`/api/procurements/${rid}/shipment`), enabled: on(status, AFTER_SIGN), refetchInterval: 30_000 });
  return { contract, contacts, breakdown, payments, options, logistics, shipment };
}

export function useOrderMutations(rid: string) {
  const qc = useQueryClient();
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["order", rid] });
    qc.invalidateQueries({ queryKey: ["req", rid] });
    qc.invalidateQueries({ queryKey: ["buyer"] });
  };
  const useM = <A, R>(fn: (a: A) => Promise<R>) => useMutation<R, Error, A>({ mutationFn: fn, onSuccess: refresh });
  return {
    draft: useM(() => call<{ contract_id: string }>(`/api/procurements/${rid}/contract`, { method: "POST", json: {} })),
    approve: useM((cid: string) => call(`/api/contracts/${cid}/approve`, { method: "POST" })),
    sign: useM(({ cid, party, file }: { cid: string; party: "buyer" | "supplier"; file: File }) => call(`/api/contracts/${cid}/signatures/${party}`, { method: "POST", form: fileForm(file) })),
    pay: useM(() => call<Payment>(`/api/procurements/${rid}/payments`, { method: "POST", headers: { "Idempotency-Key": `pay-${rid}` } })),
    proof: useM(({ pid, file }: { pid: string; file: File }) => call(`/api/payments/${pid}/proof`, { method: "POST", form: fileForm(file) })),
    addQuote: useM((body: Record<string, unknown>) => call(`/api/procurements/${rid}/logistics-quotes`, { method: "POST", json: body })),
    selectQuote: useM((lid: string) => call(`/api/logistics-quotes/${lid}/select`, { method: "POST" })),
    deliver: useM((body: { accepted: boolean; quantity_received?: number; note?: string }) => call(`/api/procurements/${rid}/delivery-confirmation`, { method: "POST", json: body })),
  };
}

/* ── international RFQ & negotiation controls ── */
export const useRfq = (rid: string, enabled: boolean) => useQuery({ queryKey: ["req", rid, "rfq"], queryFn: () => call<Rfq>(`/api/procurements/${rid}/rfq`), enabled });

export function useRfqMutations(rid: string) {
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ["req", rid] });
  const useM = <A, R>(fn: (a: A) => Promise<R>) => useMutation<R, Error, A>({ mutationFn: fn, onSuccess: refresh });
  return {
    create: useM(() => call<Rfq>(`/api/procurements/${rid}/rfq`, { method: "POST" })),
    send: useM(({ rfqId, supplier_ids, subject, body }: { rfqId: string; supplier_ids: string[]; subject: string; body: string }) =>
      call<{ results: { supplier_id: string; status: string; reason: string | null }[] }>(`/api/procurements/${rid}/rfq/${rfqId}/send`, { method: "POST", json: { supplier_ids, subject, body } }),
    ),
    inbound: useM(({ cid, body }: { cid: string; body: string }) => call(`/api/conversations/${cid}/inbound`, { method: "POST", json: { body } })),
    nextMove: useM((cid: string) => call(`/api/conversations/${cid}/negotiate?send=false`, { method: "POST" })),
    autopilot: useM(({ cid, enabled }: { cid: string; enabled: boolean }) => call(`/api/conversations/${cid}/autopilot`, { method: "PUT", json: { enabled } })),
    negotiateAll: useM((send: boolean) => call<{ results: { sent: boolean }[] }>(`/api/procurements/${rid}/negotiate-all?send=${send}`, { method: "POST" })),
    bafo: useM(() => call<{ results: { supplier: string; sent: boolean; error: string | null }[] }>(`/api/procurements/${rid}/bafo`, { method: "POST" })),
  };
}

/* ── billing ── */
export const usePlans = () => useQuery({ queryKey: ["billing", "plans"], queryFn: () => unwrap(api.GET("/api/billing/plans")) });
export const useSubscription = () => useQuery({ queryKey: ["billing", "sub"], queryFn: () => unwrap(api.GET("/api/billing/subscription")) });
export function useBillingMutations() {
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ["billing"] });
  return {
    change: useMutation({ mutationFn: (body: Schemas["ChangeIn"]) => unwrap(api.POST("/api/billing/subscription", { body })), onSuccess: refresh }),
    cancel: useMutation({ mutationFn: () => unwrap(api.DELETE("/api/billing/subscription/pending")), onSuccess: refresh }),
  };
}
export function usePromote() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ pid, promoted }: { pid: string; promoted: boolean }) => call(`/api/seller/products/${pid}/promote`, { method: "PUT", json: { promoted } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["seller"] }),
  });
}

/* ── supplier side of the order ── */
export const useSellerContracts = () => useQuery({ queryKey: ["seller", "contracts"], queryFn: () => unwrap(api.GET("/api/seller/contracts")) });
export function useSellerSign() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ cid, file }: { cid: string; file: File }) => call(`/api/seller/contracts/${cid}/signature`, { method: "POST", form: fileForm(file) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["seller"] }),
  });
}

/* ── admin ── */
export type AdminUser = { id: string; email: string; full_name: string; platform_role: string | null; active: boolean };
export type AdminPayment = { id: string; request_id: string; amount: string; currency: string; status: string; provider: string };
export type AdminShipment = { id: string; request_id: string; status: string; carrier: string | null; tracking: string | null };
export type Integration = { name?: string; provider?: string; configured: boolean; operational?: boolean; detail?: string; model?: string };

export const useAdminStats = (enabled: boolean) =>
  useQuery({ queryKey: ["admin", "stats"], queryFn: () => call<{ requests_by_status: Record<string, number>; organizations: number; suppliers: number; recognized_commission: Record<string, string> }>("/api/admin/stats"), enabled });
export const useIntegrations = (enabled: boolean) => useQuery({ queryKey: ["admin", "integrations"], queryFn: () => call<Record<string, Integration>>("/api/admin/integrations"), enabled });
export const useAdminUsers = (enabled: boolean) => useQuery({ queryKey: ["admin", "users"], queryFn: () => call<AdminUser[]>("/api/admin/users"), enabled });
export const useAdminPayments = (enabled: boolean) => useQuery({ queryKey: ["admin", "payments"], queryFn: () => call<AdminPayment[]>("/api/admin/payments"), enabled });
export const useAdminShipments = (enabled: boolean) => useQuery({ queryKey: ["admin", "shipments"], queryFn: () => call<AdminShipment[]>("/api/admin/shipments"), enabled });
export const usePendingSignatures = (enabled: boolean) => useQuery({ queryKey: ["admin", "signatures"], queryFn: () => unwrap(api.GET("/api/admin/contracts/pending-signatures")), enabled });
export const usePendingSubscriptions = (enabled: boolean) => useQuery({ queryKey: ["admin", "subs"], queryFn: () => unwrap(api.GET("/api/admin/billing/pending")), enabled });

export function useAdminMutations() {
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ["admin"] });
  const useM = <A, R>(fn: (a: A) => Promise<R>) => useMutation<R, Error, A>({ mutationFn: fn, onSuccess: refresh });
  return {
    role: useM(({ uid, role }: { uid: string; role: string | null }) => call(`/api/admin/users/${uid}/role`, { method: "PUT", json: { platform_role: role } })),
    verify: useM((cid: string) => call(`/api/admin/contracts/${cid}/verify-signatures`, { method: "POST" })),
    confirmPayment: useM(({ pid, bank_reference, amount_received }: { pid: string; bank_reference: string; amount_received: string }) =>
      call(`/api/admin/payments/${pid}/confirm`, { method: "POST", json: { bank_reference, amount_received } }),
    ),
    confirmSub: useM((sid: string) => call(`/api/admin/billing/${sid}/confirm`, { method: "POST" })),
    shipmentEvent: useM(({ sid, ...body }: { sid: string; status: string; location?: string; carrier?: string; tracking_number?: string }) =>
      call(`/api/admin/shipments/${sid}/events`, { method: "POST", json: body }),
    ),
  };
}

export const ADMIN_ROLE_SET = new Set(["super_admin", "finance_admin", "supplier_verification_admin", "procurement_ops_admin", "logistics_admin", "support_admin"]);
