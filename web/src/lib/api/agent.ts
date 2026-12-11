"use client";

/**
 * The agent's memory of this buyer (usual products, reorders, preferred suppliers), the buyer's standing
 * preferences, and inputs other than text: voice (/transcribe), photos and Excel/CSV lists (/extract).
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, api, auth, unwrap, type Schemas } from "./client";

export type AgentMemory = Schemas["MemoryOut"];
export type UsualProduct = Schemas["UsualProduct"];
export type Preferences = Schemas["PreferencesIO-Output"];
export type PreferencesIn = Schemas["PreferencesIO-Input"];
export type Extracted = Schemas["ExtractOut"];

export function useMemory() {
  return useQuery({ queryKey: ["agent", "memory"], queryFn: () => unwrap(api.GET("/api/agent/memory")) });
}

export function usePreferences() {
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ["agent"] });
  return {
    save: useMutation({ mutationFn: (body: PreferencesIn) => unwrap(api.PUT("/api/agent/preferences", { body })), onSuccess: refresh }),
    forget: useMutation({ mutationFn: (key: string) => unwrap(api.POST("/api/agent/memory/forget", { body: { key } })), onSuccess: refresh }),
  };
}

export function useStartFromMemory() {
  const qc = useQueryClient();
  const done = () => {
    qc.invalidateQueries({ queryKey: ["deals"] });
    qc.invalidateQueries({ queryKey: ["agent"] });
  };
  return {
    reorder: useMutation({ mutationFn: (key: string) => unwrap(api.POST("/api/deals/reorder", { body: { key } })), onSuccess: done }),
    repeat: useMutation({ mutationFn: (rid: string) => unwrap(api.POST("/api/deals/{rid}/repeat", { params: { path: { rid } } })), onSuccess: done }),
    bulk: useMutation({ mutationFn: (lines: string[]) => unwrap(api.POST("/api/deals/bulk", { body: { lines } })), onSuccess: done }),
  };
}

async function upload<T>(path: string, file: Blob, name: string): Promise<T> {
  const form = new FormData();
  form.append("file", file, name);
  const res = await fetch(path, { method: "POST", headers: auth.token ? { Authorization: `Bearer ${auth.token}` } : {}, body: form });
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, typeof data?.detail === "string" ? data.detail : res.statusText);
  return data as T;
}

/** Recorded audio → text (server-side Whisper). 503 when no speech provider is configured. */
export const transcribe = (audio: Blob, language: string) =>
  upload<{ text: string; provider: string }>(`/api/agent/transcribe?language=${encodeURIComponent(language)}`, audio, "voice.webm");

/** A photo → one request sentence; an Excel/CSV list → one request per row. 503 for photos without a vision provider. */
export const extract = (file: File, language: string) => upload<Extracted>(`/api/agent/extract?language=${encodeURIComponent(language)}`, file, file.name);
