/**
 * The Deal as the buyer sees it, built from a stream of agent events. The same reducer will consume the
 * backend's Server-Sent Events (GET /api/deals/{id}/events); the style page feeds it a scripted demo.
 */

export const DEAL_STAGES = [
  "draft",
  "clarifying",
  "sourcing",
  "contacting",
  "negotiating",
  "offers_ready",
  "awaiting_approval",
  "ordered",
  "delivering",
  "done",
] as const;
export type DealStage = (typeof DEAL_STAGES)[number] | "cancelled";

export type Channel = "telegram" | "email" | "platform";

export type SupplierInfo = {
  id: string;
  name: string;
  city: string;
  country: string; // ISO-2
  at: [number, number]; // lat, lon
  channel: Channel;
  lang: string; // ISO-639-1 of the supplier's messages
  reliability: number; // 0..5
  preferred?: boolean; // the buyer marked this supplier as preferred
  track?: { orders: number; delivered: number; on_time: number; disputes: number; score: number | null }; // real deals on the platform
};

export type SupplierStatus = "contacted" | "replied" | "negotiating" | "declined" | "outside";

export type SupplierRow = SupplierInfo & {
  status: SupplierStatus;
  unitPrice?: number;
  firstPrice?: number;
  days?: number;
  payment?: string; // payment-term code (demo) or the supplier's own wording (live)
  deposit?: number | null;
  original?: string; // price in the supplier's currency, when converted
  origCurrency?: string;
  quotationId?: string;
  note?: string;
  pulse: number; // increments on every reply, drives the globe pulse
};

export type ChatMsg = { id: string; role: "user" | "agent"; text: string; chips?: string[]; spec?: string[][] };

export type TimelineItem = { id: string; supplierId: string; from: "agent" | "supplier"; text: string; original?: string; lang: string; tactic?: string };

export type Recommendation = {
  best: string;
  alternatives: string[];
  risks: string[];
  reason?: string; // plain-language "why this one", in the buyer's language
  scores?: Record<string, { total: number; parts: Record<string, number> }>; // price, speed, reliability, local, deposit, preferred (0..1)
};

/** A manufacturer or dealer the agent found on the web. Not on BTWMarket and not verified: contacted only on request. */
export type WebLead = {
  supplier_id: string;
  name: string;
  website: string | null;
  country: string | null;
  type: string; // manufacturer | distributor | unknown
  snippet: string;
  url: string;
  why?: string;
  relevance: number;
  email: string | null;
  phone: string | null;
  verified: boolean;
  contacted?: boolean;
};

export type DealLimitsView = {
  max_unit_price?: number | string | null;
  currency?: string;
  latest_delivery?: string | null;
  allowed_countries?: string[];
  max_deposit_percent?: number | string | null;
};

type OfferFields = { original?: string; currency?: string; deposit?: number | null; quotationId?: string; outside?: string | null };

export type DealEvent =
  | { type: "stage"; stage: DealStage }
  | { type: "message"; msg: ChatMsg }
  | { type: "search"; suppliers: number; countries: number }
  | { type: "contacted"; supplier: SupplierInfo }
  | ({ type: "offer"; supplierId: string; unitPrice: number | null; days?: number | null; payment?: string | null } & OfferFields)
  | { type: "decline"; supplierId: string; note: string }
  | ({ type: "price"; supplierId: string; unitPrice: number | null } & OfferFields)
  | { type: "timeline"; item: TimelineItem }
  | { type: "recommendation"; rec: Recommendation }
  | { type: "approved"; supplierId?: string }
  | { type: "limits"; limits: DealLimitsView; quantity?: number; unit?: string }
  | { type: "paused"; paused: boolean }
  | { type: "web_leads"; leads: WebLead[] }
  | { type: "lead_contacted"; supplierId: string; conversationId: string };

export type DealState = {
  stage: DealStage;
  messages: ChatMsg[];
  searched: { suppliers: number; countries: number } | null;
  suppliers: SupplierRow[];
  timeline: TimelineItem[];
  rec: Recommendation | null;
  approved: boolean;
  approvedId: string | null;
  paused: boolean;
  budgetUnit: number;
  quantity: number;
  unit: string;
  currency: string;
  limits: DealLimitsView | null;
  leads: WebLead[];
};

export function initialDeal(budgetUnit: number, quantity: number, currency = "UZS", unit = "bag"): DealState {
  return {
    stage: "draft",
    messages: [],
    searched: null,
    suppliers: [],
    timeline: [],
    rec: null,
    approved: false,
    approvedId: null,
    paused: false,
    budgetUnit,
    quantity,
    unit,
    currency,
    limits: null,
    leads: [],
  };
}

const offerExtras = (e: OfferFields) => ({
  ...(e.original != null && { original: e.original, origCurrency: e.currency }),
  ...(e.deposit !== undefined && { deposit: e.deposit }),
  ...(e.quotationId && { quotationId: e.quotationId }),
});

export function reduceDeal(s: DealState, e: DealEvent): DealState {
  const patch = (id: string, f: (r: SupplierRow) => Partial<SupplierRow>) => ({
    ...s,
    suppliers: s.suppliers.map((r) => (r.id === id ? { ...r, ...f(r) } : r)),
  });
  switch (e.type) {
    case "stage":
      return { ...s, stage: e.stage };
    case "message":
      return { ...s, messages: [...s.messages, e.msg] };
    case "search":
      return { ...s, searched: { suppliers: e.suppliers, countries: e.countries } };
    case "contacted":
      return s.suppliers.some((r) => r.id === e.supplier.id) ? s : { ...s, suppliers: [...s.suppliers, { ...e.supplier, status: "contacted", pulse: 0 }] };
    case "offer":
      return patch(e.supplierId, (r) => ({
        status: e.outside || e.unitPrice == null ? "outside" : "replied",
        unitPrice: e.unitPrice ?? undefined,
        firstPrice: r.firstPrice ?? e.unitPrice ?? undefined,
        days: e.days ?? undefined,
        payment: e.payment ?? undefined,
        note: e.outside ?? undefined,
        pulse: r.pulse + 1,
        ...offerExtras(e),
      }));
    case "decline":
      return patch(e.supplierId, (r) => ({ status: "declined", note: e.note || r.note, pulse: r.pulse + 1 }));
    case "price":
      // Mid-negotiation a price may still be above the cap: keep negotiating, show why it is not eligible yet.
      return patch(e.supplierId, (r) => ({
        status: "negotiating",
        unitPrice: e.unitPrice ?? r.unitPrice,
        note: e.outside ?? undefined,
        pulse: r.pulse + 1,
        ...offerExtras(e),
      }));
    case "timeline":
      return { ...s, timeline: [...s.timeline, e.item] };
    case "recommendation":
      return {
        ...s,
        rec: e.rec,
        suppliers: s.suppliers.map((r) => (r.status === "negotiating" ? { ...r, status: r.note ? "outside" : "replied" } : r)),
      };
    case "approved":
      return { ...s, approved: true, approvedId: e.supplierId ?? s.rec?.best ?? null, stage: "ordered" };
    case "limits": {
      const cap = e.limits.max_unit_price != null ? Number(e.limits.max_unit_price) : s.budgetUnit;
      return {
        ...s,
        limits: e.limits,
        budgetUnit: Number.isFinite(cap) ? cap : s.budgetUnit,
        currency: e.limits.currency ?? s.currency,
        quantity: e.quantity ?? s.quantity,
        unit: e.unit ?? s.unit,
      };
    }
    case "paused":
      return { ...s, paused: e.paused };
    case "web_leads": {
      const known = new Set(s.leads.map((l) => l.supplier_id));
      return { ...s, leads: [...s.leads, ...e.leads.filter((l) => !known.has(l.supplier_id))] };
    }
    case "lead_contacted":
      return { ...s, leads: s.leads.map((l) => (l.supplier_id === e.supplierId ? { ...l, contacted: true } : l)) };
    default:
      return s;
  }
}

/** Offers inside the buyer's limits, cheapest first. */
export function eligibleOffers(s: DealState) {
  return s.suppliers.filter((r) => (r.status === "replied" || r.status === "negotiating") && !r.note && r.unitPrice != null).sort((a, b) => a.unitPrice! - b.unitPrice!);
}

export function bestPrice(s: DealState): number | null {
  const o = eligibleOffers(s);
  return o.length ? o[0].unitPrice! : null;
}

/** Savings against the buyer's own budget (max price × quantity), never against an invented "market" price. */
export function savings(s: DealState): number {
  const rec = s.rec && s.suppliers.find((r) => r.id === s.rec!.best);
  const b = rec?.unitPrice ?? bestPrice(s);
  if (!s.budgetUnit) return 0;
  return b == null ? 0 : Math.max(0, (s.budgetUnit - b) * s.quantity);
}

export function offerCount(s: DealState) {
  return s.suppliers.filter((r) => r.unitPrice != null).length;
}
