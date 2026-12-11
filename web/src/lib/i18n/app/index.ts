"use client";

import { useI18n } from "@/lib/i18n";
import uz, { type AppMessages } from "./uz";
import ru from "./ru";
import en from "./en";

const DICTS = { uz, ru, en } as const;

/** Procurement-workspace strings for the current locale, plus the shared ones from useI18n(). */
export function useAppT(): { a: AppMessages } & ReturnType<typeof useI18n> {
  const i = useI18n();
  return { a: DICTS[i.locale], ...i };
}

export type { AppMessages };
