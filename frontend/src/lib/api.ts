const TOKEN_KEY = "btw_token";

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY) ?? localStorage.getItem("procura_token");
  } catch {
    return null;
  }
}
export function setToken(t: string | null) {
  try {
    localStorage.removeItem("procura_token");
    if (t) localStorage.setItem(TOKEN_KEY, t);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable */
  }
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown; headers?: Record<string, string>; form?: FormData } = {}): Promise<T> {
  const headers: Record<string, string> = { ...(opts.headers || {}) };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  let res: Response;
  try {
    res = await fetch(path, { method: opts.method || (body ? "POST" : "GET"), headers, body });
  } catch {
    throw new ApiError(0, "network");
  }
  // Only a rejected token logs the user out — never a temporary server error.
  if (res.status === 401 && token && !path.startsWith("/api/auth/login")) {
    setToken(null);
    window.location.assign("/login");
  }
  const text = await res.text();
  let data: any = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    // nginx returns HTML (502/504) while the API container is starting
    throw new ApiError(res.status, res.status >= 500 ? "server_starting" : text.slice(0, 200));
  }
  if (!res.ok) {
    const detail = data?.detail;
    const msg = typeof detail === "string" ? detail : Array.isArray(detail) ? detail.map((d: any) => d.msg).join("; ") : res.statusText;
    throw new ApiError(res.status, msg);
  }
  return data as T;
}

export type Stage = "request" | "suppliers" | "offers" | "contract" | "payment" | "delivery";
export const STAGES: Stage[] = ["request", "suppliers", "offers", "contract", "payment", "delivery"];

export const STAGE_OF: Record<string, Stage> = {
  draft: "request",
  requirements_approved: "suppliers",
  sourcing: "suppliers",
  supplier_contacted: "offers",
  negotiation: "offers",
  quotations_received: "offers",
  awaiting_buyer_selection: "offers",
  contract_preparation: "contract",
  awaiting_signature: "contract",
  awaiting_payment: "payment",
  payment_confirmed: "delivery",
  production: "delivery",
  ready_for_shipment: "delivery",
  in_transit: "delivery",
  customs_processing: "delivery",
  out_for_delivery: "delivery",
  delivered: "delivery",
  inspection: "delivery",
  completed: "delivery",
  disputed: "delivery",
  cancelled: "request",
  refunded: "delivery",
};

export const NEEDS_BUYER = new Set(["draft", "requirements_approved", "sourcing", "awaiting_buyer_selection", "contract_preparation", "awaiting_signature", "awaiting_payment", "payment_confirmed", "delivered"]);
export const CLOSED = new Set(["completed", "cancelled", "refunded"]);
