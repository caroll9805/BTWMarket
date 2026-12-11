"use client";

import { useI18n } from "@/lib/i18n";
import uz, { type AgentMessages } from "./uz";
import ru from "./ru";
import en from "./en";

const DICTS = { uz, ru, en } as const;

/** Agent-first strings (conversation, Deal panel, recommendation, architecture) plus the shared ones. */
export function useAgentT(): { g: AgentMessages } & ReturnType<typeof useI18n> {
  const i = useI18n();
  return { g: DICTS[i.locale], ...i };
}

export type { AgentMessages };
