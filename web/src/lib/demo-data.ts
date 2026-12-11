/**
 * Deterministic demo data for the style page.
 * TODO(phase-1): replace with the Monitor API (/api/monitor/*) once the data engine is seeded.
 */

function mulberry32(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export type IndexPoint = { date: string; value: number };

/** 90 days of a Laspeyres-type index (base = 100), with a spike in the final week. */
export function indexSeries(days = 90, seed = 7): IndexPoint[] {
  const rnd = mulberry32(seed);
  const out: IndexPoint[] = [];
  let v = 100;
  const start = new Date("2026-09-01T00:00:00Z");
  for (let i = 0; i < days; i++) {
    v += (rnd() - 0.46) * 0.55;
    if (i > days - 8) v += 0.9 + rnd() * 0.6; // the anomaly the Monitor will flag
    const d = new Date(start);
    d.setUTCDate(start.getUTCDate() + i);
    out.push({ date: d.toISOString().slice(0, 10), value: +v.toFixed(2) });
  }
  return out;
}

export function sparkSeries(seed: number, n = 24, drift = 0): number[] {
  const rnd = mulberry32(seed);
  let v = 50;
  return Array.from({ length: n }, () => (v += (rnd() - 0.5) * 4 + drift));
}

export type ProductRow = {
  id: string;
  name: string;
  nameRu: string;
  unit: string;
  price: number;
  change7d: number;
  sellers: number;
  spark: number[];
  status: "ok" | "watch" | "alert";
};

export const PRODUCTS: ProductRow[] = [
  { id: "flour", name: "Un, oliy nav", nameRu: "Мука в/с", unit: "50 kg", price: 365_000, change7d: 24.6, sellers: 38, spark: sparkSeries(3, 24, 0.9), status: "alert" },
  { id: "oil", name: "Kungaboqar yogʻi", nameRu: "Масло подсолнечное", unit: "5 l", price: 92_500, change7d: 3.1, sellers: 51, spark: sparkSeries(11, 24, 0.25), status: "watch" },
  { id: "beef", name: "Mol goʻshti", nameRu: "Говядина", unit: "1 kg", price: 112_000, change7d: 0.8, sellers: 64, spark: sparkSeries(5, 24, 0.05), status: "ok" },
  { id: "sugar", name: "Shakar", nameRu: "Сахар", unit: "50 kg", price: 615_000, change7d: -2.4, sellers: 29, spark: sparkSeries(17, 24, -0.2), status: "ok" },
  { id: "cement", name: "Sement M400", nameRu: "Цемент М400", unit: "50 kg", price: 54_000, change7d: 7.9, sellers: 22, spark: sparkSeries(23, 24, 0.4), status: "watch" },
];

/** Uzbekistan regions on a tile grid (col ≈ longitude, row ≈ latitude). gap = % vs national median. */
export type RegionTile = { id: string; name: string; short: string; col: number; row: number; gap: number };

export const REGIONS: RegionTile[] = [
  { id: "qr", name: "Qoraqalpogʻiston", short: "QQR", col: 0, row: 0, gap: 6.8 },
  { id: "nv", name: "Navoiy", short: "NAV", col: 2, row: 0, gap: 1.9 },
  { id: "tk", name: "Toshkent sh.", short: "TSH", col: 5, row: 0, gap: 3.2 },
  { id: "tv", name: "Toshkent vil.", short: "TOV", col: 6, row: 0, gap: 0.6 },
  { id: "nm", name: "Namangan", short: "NAM", col: 7, row: 0, gap: -3.4 },
  { id: "an", name: "Andijon", short: "AND", col: 8, row: 0, gap: -4.9 },
  { id: "xo", name: "Xorazm", short: "XOR", col: 1, row: 1, gap: 4.1 },
  { id: "bu", name: "Buxoro", short: "BUX", col: 2, row: 1, gap: -1.2 },
  { id: "sa", name: "Samarqand", short: "SAM", col: 3, row: 1, gap: 9.7 },
  { id: "ji", name: "Jizzax", short: "JIZ", col: 4, row: 1, gap: 2.4 },
  { id: "si", name: "Sirdaryo", short: "SIR", col: 5, row: 1, gap: -0.4 },
  { id: "fa", name: "Fargʻona", short: "FAR", col: 7, row: 1, gap: -2.7 },
  { id: "qa", name: "Qashqadaryo", short: "QAS", col: 3, row: 2, gap: 1.1 },
  { id: "su", name: "Surxondaryo", short: "SUR", col: 4, row: 2, gap: 5.3 },
];

export const DEALS = [
  { route: "Yiwu → Toshkent", item: "LED panel 60×60", saved: 12.4 },
  { route: "Istanbul → Toshkent", item: "Paxta mato, 2 400 m", saved: 8.1 },
  { route: "Moskva → Toshkent", item: "Konditer yogʻi, 20 t", saved: 5.6 },
  { route: "Hamburg → Toshkent", item: "Nasos stansiyasi", saved: 14.9 },
  { route: "Guangzhou → Toshkent", item: "Telefon g‘iloflari, 12 000 dona", saved: 21.3 },
  { route: "Almaty → Toshkent", item: "Un, 1-nav, 60 t", saved: 4.2 },
  { route: "Milan → Toshkent", item: "Kafel 60×120, 1 800 m²", saved: 9.8 },
];
