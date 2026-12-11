/** Static mirror of backend/app/monitor/catalog.py REGIONS (names only), for labels before data loads. */
import type { Locale } from "@/lib/i18n";

export const REGION_NAMES: Record<string, { uz: string; ru: string; en: string }> = {
  UZ: { uz: "Butun mamlakat", ru: "Вся страна", en: "Nationwide" },
  "UZ-QR": { uz: "Qoraqalpogʻiston", ru: "Каракалпакстан", en: "Karakalpakstan" },
  "UZ-NW": { uz: "Navoiy", ru: "Навои", en: "Navoiy" },
  "UZ-TK": { uz: "Toshkent shahri", ru: "г. Ташкент", en: "Tashkent city" },
  "UZ-TO": { uz: "Toshkent viloyati", ru: "Ташкентская обл.", en: "Tashkent region" },
  "UZ-NG": { uz: "Namangan", ru: "Наманган", en: "Namangan" },
  "UZ-AN": { uz: "Andijon", ru: "Андижан", en: "Andijan" },
  "UZ-XO": { uz: "Xorazm", ru: "Хорезм", en: "Khorezm" },
  "UZ-BU": { uz: "Buxoro", ru: "Бухара", en: "Bukhara" },
  "UZ-SA": { uz: "Samarqand", ru: "Самарканд", en: "Samarkand" },
  "UZ-JI": { uz: "Jizzax", ru: "Джизак", en: "Jizzakh" },
  "UZ-SI": { uz: "Sirdaryo", ru: "Сырдарья", en: "Syrdarya" },
  "UZ-FA": { uz: "Fargʻona", ru: "Фергана", en: "Fergana" },
  "UZ-QA": { uz: "Qashqadaryo", ru: "Кашкадарья", en: "Kashkadarya" },
  "UZ-SU": { uz: "Surxondaryo", ru: "Сурхандарья", en: "Surkhandarya" },
};

export const regionName = (code: string | null | undefined, locale: Locale) => (code ? (REGION_NAMES[code]?.[locale] ?? code) : "");
export const REGION_CODES = Object.keys(REGION_NAMES).filter((c) => c !== "UZ");
