import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** Prices in so'm: "1 245 000" style grouping (thin no-break space), no decimals. */
export function formatUZS(value: number) {
  // Small non-integer amounts are foreign-currency unit prices (e.g. 5.40 USD): keep the cents.
  const cents = Math.abs(value) < 1000 && !Number.isInteger(value);
  return new Intl.NumberFormat("uz-UZ", { minimumFractionDigits: cents ? 2 : 0, maximumFractionDigits: cents ? 2 : 0 })
    .format(cents ? value : Math.round(value))
    .replace(/[  ,]/g, " ");
}

export function formatPct(value: number, digits = 1) {
  const sign = value > 0 ? "+" : value < 0 ? "−" : "";
  return `${sign}${Math.abs(value).toFixed(digits)}%`;
}
