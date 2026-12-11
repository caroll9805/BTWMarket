"use client";

import * as React from "react";
import uz, { type Messages } from "./uz";
import ru from "./ru";
import en from "./en";

import { LOCALES, DEFAULT_LOCALE, isLocale, type Locale } from "./config";

export { LOCALES, DEFAULT_LOCALE, isLocale, type Locale };
const DICTS: Record<Locale, Messages> = { uz, ru, en };

type Ctx = { locale: Locale; m: Messages; setLocale: (l: Locale) => void };
const I18nContext = React.createContext<Ctx | null>(null);

/** Locale comes from the `locale` cookie (read on the server for the first paint) and is changed client-side. */
export function I18nProvider({ initial, children }: { initial: Locale; children: React.ReactNode }) {
  const [locale, setLocaleState] = React.useState<Locale>(initial);
  const setLocale = React.useCallback((l: Locale) => {
    setLocaleState(l);
    document.cookie = `locale=${l}; path=/; max-age=31536000; samesite=lax`;
    document.documentElement.lang = l;
  }, []);
  const value = React.useMemo(() => ({ locale, m: DICTS[locale], setLocale }), [locale, setLocale]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n() {
  const ctx = React.useContext(I18nContext);
  if (!ctx) throw new Error("useI18n outside I18nProvider");
  return ctx;
}

/** Pick the localized variant of an API object that has name_uz / name_ru / name_en (or title_*, summary_*). */
export function pick<T extends Record<string, unknown>>(obj: T, field: string, locale: Locale): string {
  return String(obj[`${field}_${locale}`] ?? obj[`${field}_uz`] ?? "");
}

const INTL: Record<Locale, string> = { uz: "uz-Latn-UZ", ru: "ru-RU", en: "en-GB" };
const UZ_MONTHS = ["yan", "fev", "mar", "apr", "may", "iyn", "iyl", "avg", "sen", "okt", "noy", "dek"];

export function fmtDate(iso: string | Date, locale: Locale, opts: { year?: boolean; time?: boolean } = {}) {
  const d = typeof iso === "string" ? new Date(iso.length === 10 ? iso + "T00:00:00Z" : iso) : iso;
  if (locale === "uz") {
    // Intl's uz short months render as "M09"; spell them out
    const base = `${d.getUTCDate()} ${UZ_MONTHS[d.getUTCMonth()]}${opts.year ? ` ${d.getUTCFullYear()}` : ""}`;
    return opts.time ? `${base}, ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}` : base;
  }
  return new Intl.DateTimeFormat(INTL[locale], {
    day: "numeric",
    month: "short",
    ...(opts.year ? { year: "numeric" } : {}),
    ...(opts.time ? { hour: "2-digit", minute: "2-digit" } : { timeZone: "UTC" }),
  }).format(d);
}

/** 1 245 000 — narrow no-break space grouping, same in every locale. */
export function fmtNum(v: number, digits = 0) {
  const fixed = Math.abs(v).toFixed(digits);
  const [int, dec] = fixed.split(".");
  const grouped = int.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  return `${v < 0 ? "−" : ""}${grouped}${dec ? `,${dec}` : ""}`;
}

export function fmtPct(v: number | null | undefined, digits = 1) {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const sign = v > 0 ? "+" : v < 0 ? "−" : "";
  return `${sign}${Math.abs(v).toFixed(digits).replace(".", ",")}%`;
}
