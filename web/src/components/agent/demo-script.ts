import type { AgentMessages } from "@/lib/i18n/agent";
import type { DealEvent, SupplierInfo } from "./deal-model";

/** Fictional suppliers for the offline demo. Prices are sum per 50 kg bag, delivered to Tashkent. */
export const DEMO_SUPPLIERS: SupplierInfo[] = [
  { id: "kst", name: "Kostanay Grain Mill", city: "Kostanay", country: "KZ", at: [53.21, 63.62], channel: "email", lang: "ru", reliability: 4.6 },
  { id: "qqn", name: "Qoʻqon Don Mahsulotlari", city: "Qoʻqon", country: "UZ", at: [40.53, 70.94], channel: "telegram", lang: "uz", reliability: 4.4 },
  { id: "zht", name: "Zhetisu Flour", city: "Almaty", country: "KZ", at: [43.22, 76.85], channel: "platform", lang: "ru", reliability: 4.5 },
  { id: "smq", name: "Samarqand Tegirmon", city: "Samarqand", country: "UZ", at: [39.65, 66.96], channel: "platform", lang: "uz", reliability: 4.2 },
  { id: "and", name: "Anadolu Un Sanayi", city: "Mersin", country: "TR", at: [36.8, 34.63], channel: "email", lang: "tr", reliability: 4.3 },
  { id: "sib", name: "Sibirskaya Melnitsa", city: "Novosibirsk", country: "RU", at: [55.03, 82.92], channel: "email", lang: "ru", reliability: 4.1 },
];

export const DEMO_BUDGET = 380_000;
export const DEMO_QTY = 200;

const ORIGINAL: Record<string, string> = {
  k1: "Здравствуйте! Я ИИ-ассистент BTWMarket и действую от имени покупателя. Нужно 200 мешков муки в/с (50 кг) в Ташкент до 12 декабря. Какая ваша лучшая цена с доставкой?",
  k2: "362 000 сум за мешок с доставкой, 9 дней, предоплата 30%.",
  k3: "При объёме 200 мешков и оплате остатка сразу по прибытии сможете 345 000?",
  k4: "345 не можем. 349 000 — последняя цена.",
  k5: "Спасибо, зафиксировал. Окончательное решение принимает покупатель.",
};

export type Scheduled = { at: number; e: DealEvent };

/** A ~22 second end-to-end run: request → clarifying → sourcing → contacting → offers → negotiation → recommendation. */
export function demoScript(g: AgentMessages): Scheduled[] {
  const [kst, qqn, zht, smq, and, sib] = DEMO_SUPPLIERS;
  const tl = (key: string, from: "agent" | "supplier"): DealEvent => ({
    type: "timeline",
    item: { id: key, supplierId: "kst", from, text: g.demo.lines[key], original: ORIGINAL[key], lang: "ru" },
  });
  return [
    { at: 200, e: { type: "message", msg: { id: "u1", role: "user", text: g.demo.request } } },
    { at: 900, e: { type: "stage", stage: "clarifying" } },
    { at: 1300, e: { type: "message", msg: { id: "a1", role: "agent", text: g.demo.understood, spec: g.demo.spec, chips: g.demo.chips } } },
    { at: 4200, e: { type: "message", msg: { id: "u2", role: "user", text: g.demo.answer } } },
    { at: 4700, e: { type: "message", msg: { id: "a2", role: "agent", text: g.demo.limits } } },
    { at: 5000, e: { type: "stage", stage: "sourcing" } },
    { at: 5200, e: { type: "search", suppliers: 47, countries: 6 } },
    { at: 7400, e: { type: "stage", stage: "contacting" } },
    ...[kst, qqn, zht, smq, and, sib].map((s, i) => ({ at: 7500 + i * 220, e: { type: "contacted", supplier: s } as DealEvent })),
    { at: 8000, e: tl("k1", "agent") },
    { at: 8300, e: { type: "message", msg: { id: "a3", role: "agent", text: g.demo.contacting } } },
    { at: 9600, e: { type: "offer", supplierId: "qqn", unitPrice: 371_000, days: 3, payment: "onDelivery" } },
    { at: 10500, e: { type: "offer", supplierId: "kst", unitPrice: 362_000, days: 9, payment: "prepay30" } },
    { at: 10600, e: tl("k2", "supplier") },
    { at: 11300, e: { type: "offer", supplierId: "zht", unitPrice: 366_000, days: 7, payment: "prepay30" } },
    { at: 12000, e: { type: "decline", supplierId: "sib", note: g.demo.decline } },
    { at: 12600, e: { type: "offer", supplierId: "and", unitPrice: 398_000, days: 14, payment: "prepay50", outside: g.demo.outside } },
    { at: 13100, e: { type: "offer", supplierId: "smq", unitPrice: 375_000, days: 2, payment: "onDelivery" } },
    { at: 13600, e: { type: "stage", stage: "negotiating" } },
    { at: 13800, e: { type: "message", msg: { id: "a4", role: "agent", text: g.demo.negotiating } } },
    { at: 14400, e: tl("k3", "agent") },
    { at: 15200, e: { type: "price", supplierId: "zht", unitPrice: 361_000 } },
    { at: 15900, e: { type: "price", supplierId: "qqn", unitPrice: 364_000 } },
    { at: 16600, e: { type: "price", supplierId: "kst", unitPrice: 355_000 } },
    { at: 17000, e: tl("k4", "supplier") },
    { at: 17200, e: { type: "price", supplierId: "kst", unitPrice: 349_000 } },
    { at: 17900, e: { type: "price", supplierId: "zht", unitPrice: 358_000 } },
    { at: 18300, e: tl("k5", "agent") },
    { at: 19000, e: { type: "stage", stage: "offers_ready" } },
    { at: 19800, e: { type: "recommendation", rec: { best: "kst", alternatives: ["zht", "qqn"], risks: g.demo.risks } } },
    { at: 20000, e: { type: "stage", stage: "awaiting_approval" } },
    { at: 20200, e: { type: "message", msg: { id: "a5", role: "agent", text: g.demo.ready } } },
  ];
}
