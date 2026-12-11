/**
 * Type-safe API client generated from the backend's OpenAPI schema.
 * Regenerate after backend changes:  npm run gen:api   (backend must be running on :8001)
 */
import createClient, { type Middleware } from "openapi-fetch";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];

const TOKEN_KEY = "btw_token";

export const auth = {
  get token(): string | null {
    if (typeof window === "undefined") return null;
    try {
      return localStorage.getItem(TOKEN_KEY);
    } catch {
      return null;
    }
  },
  set(token: string) {
    try {
      localStorage.setItem(TOKEN_KEY, token);
    } catch {
      /* private mode: session-only */
    }
  },
  clear() {
    try {
      localStorage.removeItem(TOKEN_KEY);
    } catch {
      /* ignore */
    }
  },
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

const authMiddleware: Middleware = {
  onRequest({ request }) {
    const t = auth.token;
    if (t) request.headers.set("Authorization", `Bearer ${t}`);
    return request;
  },
};

// Same-origin: Next.js proxies /api/* to the FastAPI backend (src/app/api/[...path]/route.ts).
export const api = createClient<paths>({ baseUrl: typeof window === "undefined" ? (process.env.API_URL ?? "http://localhost:8001") : "" });
api.use(authMiddleware);

/** Unwrap an openapi-fetch result or throw ApiError (used inside React Query functions). */
export async function unwrap<T>(p: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  const { data, error, response } = await p;
  if (error !== undefined || data === undefined) {
    const detail = (error as { detail?: unknown })?.detail;
    throw new ApiError(response.status, typeof detail === "string" ? detail : response.statusText || "Request failed");
  }
  return data;
}

/** Authenticated file download (PDF / Excel). */
export async function download(path: string, fallbackName: string) {
  const res = await fetch(path, { headers: auth.token ? { Authorization: `Bearer ${auth.token}` } : {} });
  if (!res.ok) throw new ApiError(res.status, res.statusText);
  const blob = await res.blob();
  const cd = res.headers.get("content-disposition") ?? "";
  const name = /filename="?([^"]+)"?/.exec(cd)?.[1] ?? fallbackName;
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
