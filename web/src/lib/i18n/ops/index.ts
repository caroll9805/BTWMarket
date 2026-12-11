"use client";

import { useAppT } from "@/lib/i18n/app";
import uz, { type OpsMessages } from "./uz";
import ru from "./ru";
import en from "./en";

const DICTS = { uz, ru, en } as const;

/** Phase 3 strings (order execution, RFQ, billing, admin) plus everything from useAppT(). */
export function useOpsT(): { o: OpsMessages } & ReturnType<typeof useAppT> {
  const t = useAppT();
  return { o: DICTS[t.locale], ...t };
}
