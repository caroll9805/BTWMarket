"use client";

/**
 * Agent deals (/api/deals). A deal page is a fold of the backend's event stream through the same reducer the
 * style page demo uses, so a reload replays exactly what the buyer saw live.
 */
import * as React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { initialDeal, reduceDeal, type DealEvent, type DealState } from "@/components/agent/deal-model";
import { ApiError, api, auth, unwrap, type Schemas } from "./client";

export type DealSummary = Schemas["DealSummary"];
export type DealOut = Schemas["DealOut"];
export type LimitsIn = Schemas["LimitsModel-Input"];
type RawEvent = { seq: number; type: string; [k: string]: unknown };

export function useDeals() {
  return useQuery({ queryKey: ["deals"], queryFn: () => unwrap(api.GET("/api/deals")), refetchInterval: 8000 });
}

export function useCreateDeal() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (text: string) => unwrap(api.POST("/api/deals", { body: { text, currency: "UZS" } })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["deals"] }),
  });
}

function fold(events: RawEvent[]): DealState {
  return events.reduce((s, e) => reduceDeal(s, e as unknown as DealEvent), initialDeal(0, 0));
}

/**
 * Live deal: the snapshot from GET /api/deals/{id}, then new events from the SSE stream (read with fetch so the
 * bearer token is sent). If streaming is unavailable, it falls back to polling /events every 1.5 s.
 */
export function useLiveDeal(id: string) {
  const qc = useQueryClient();
  const [events, setEvents] = React.useState<RawEvent[]>([]);
  const [meta, setMeta] = React.useState<DealOut | null>(null);
  const [error, setError] = React.useState<ApiError | null>(null);
  const [reconnecting, setReconnecting] = React.useState(false);
  const last = React.useRef(0);

  const push = React.useCallback((rows: RawEvent[]) => {
    const fresh = rows.filter((r) => r.seq > last.current);
    if (!fresh.length) return;
    last.current = fresh[fresh.length - 1].seq;
    setEvents((prev) => [...prev, ...fresh]);
  }, []);

  /** Apply a DealOut returned by an action (message, approve, pause…) without waiting for the stream. */
  const absorb = React.useCallback(
    (d: DealOut) => {
      setMeta(d);
      push(d.events as unknown as RawEvent[]);
      qc.invalidateQueries({ queryKey: ["deals"] });
    },
    [push, qc],
  );

  React.useEffect(() => {
    let alive = true;
    const ctrl = new AbortController();
    last.current = 0;
    setEvents([]);
    setMeta(null);
    setError(null);

    const poll = async () => {
      while (alive) {
        try {
          const rows = await unwrap(api.GET("/api/deals/{rid}/events", { params: { path: { rid: id }, query: { after: last.current } } }));
          push(rows as unknown as RawEvent[]);
          setReconnecting(false);
        } catch {
          setReconnecting(true);
        }
        await new Promise((r) => setTimeout(r, 1500));
      }
    };

    const stream = async () => {
      let failures = 0;
      while (alive) {
        try {
          const res = await fetch(`/api/deals/${id}/stream?after=${last.current}`, {
            headers: { Accept: "text/event-stream", ...(auth.token ? { Authorization: `Bearer ${auth.token}` } : {}) },
            signal: ctrl.signal,
            cache: "no-store",
          });
          if (!res.ok || !res.body) throw new Error(String(res.status));
          setReconnecting(false);
          failures = 0;
          const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
          let buf = "";
          for (;;) {
            const { value, done } = await reader.read();
            if (done) break;
            buf += value;
            let i: number;
            while ((i = buf.indexOf("\n\n")) >= 0) {
              const chunk = buf.slice(0, i);
              buf = buf.slice(i + 2);
              const data = chunk
                .split("\n")
                .filter((l) => l.startsWith("data:"))
                .map((l) => l.slice(5).trim())
                .join("");
              if (data) {
                try {
                  push([JSON.parse(data) as RawEvent]);
                } catch {
                  /* partial or malformed line: skip */
                }
              }
            }
          }
        } catch {
          if (!alive) return;
          failures += 1;
          setReconnecting(true);
          if (failures >= 3) return poll(); // proxies that buffer SSE: polling still shows every event
          await new Promise((r) => setTimeout(r, 1000 * failures));
        }
      }
    };

    unwrap(api.GET("/api/deals/{rid}", { params: { path: { rid: id } } }))
      .then((d) => {
        if (!alive) return;
        setMeta(d);
        push(d.events as unknown as RawEvent[]);
        stream();
      })
      .catch((e) => alive && setError(e instanceof ApiError ? e : new ApiError(0, String(e))));

    return () => {
      alive = false;
      ctrl.abort();
    };
  }, [id, push]);

  const deal = React.useMemo(() => fold(events), [events]);
  return { deal, meta, error, reconnecting, absorb, loaded: meta !== null };
}

export function useDealActions(id: string, absorb: (d: DealOut) => void) {
  const path = { params: { path: { rid: id } } };
  const message = useMutation({
    mutationFn: (text: string) => unwrap(api.POST("/api/deals/{rid}/messages", { ...path, body: { text } })),
    onSuccess: absorb,
  });
  const approve = useMutation({
    mutationFn: (supplier_id: string) => unwrap(api.POST("/api/deals/{rid}/approve", { ...path, body: { supplier_id } })),
    onSuccess: absorb,
  });
  const pause = useMutation({
    mutationFn: (paused: boolean) => unwrap(paused ? api.POST("/api/deals/{rid}/pause", path) : api.POST("/api/deals/{rid}/resume", path)),
    onSuccess: absorb,
  });
  const cancel = useMutation({ mutationFn: () => unwrap(api.POST("/api/deals/{rid}/cancel", path)), onSuccess: absorb });
  const limits = useMutation({ mutationFn: (body: LimitsIn) => unwrap(api.PUT("/api/deals/{rid}/limits", { ...path, body })), onSuccess: absorb });
  const contactLead = useMutation({
    mutationFn: (sid: string) => unwrap(api.POST("/api/deals/{rid}/leads/{sid}/contact", { params: { path: { rid: id, sid } } })),
    onSuccess: absorb,
  });
  return { message, approve, pause, cancel, limits, contactLead };
}
