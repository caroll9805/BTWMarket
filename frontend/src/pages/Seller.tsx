import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useT } from "../lib/i18n";
import { Empty, ErrorText, Field, Note, Panel, Tag, Toggle } from "../components/ui";
import { ProductVisual, TelegramConnect } from "../components/market";

type Tab = "inbox" | "catalog" | "rules" | "profile";

export default function Seller() {
  const t = useT();
  const [params, setParams] = useSearchParams();
  const tab = (params.get("tab") as Tab) || "inbox";
  const me = useQuery({ queryKey: ["seller-me"], queryFn: () => api("/api/seller/me") });
  const stats = useQuery({ queryKey: ["seller-stats"], queryFn: () => api("/api/seller/stats"), refetchInterval: 30_000 });
  const tabs: [Tab, string][] = [["inbox", t("s_inbox")], ["catalog", t("s_catalog")], ["rules", t("s_rules")], ["profile", t("s_profile")]];
  if (me.error) return <ErrorText error={me.error} />;
  return (
    <div className="space-y-6">
      <section className="girih rounded-[22px] px-6 py-8 text-white md:px-10">
        <div className="flex flex-wrap items-end justify-between gap-6">
          <div>
            <div className="text-sm text-white/60">{t("sellerCabinet")}</div>
            <h1 className="mt-1 text-[30px] font-bold tracking-[-0.02em]">{me.data?.name || "…"}</h1>
          </div>
          <dl className="grid grid-cols-4 gap-8">
            {[["st_requests", stats.data?.requests], ["st_active", stats.data?.active], ["st_won", stats.data?.won], ["st_products", stats.data?.products]].map(([k, v]) => (
              <div key={k as string}><dt className="text-[13px] text-white/60">{t(k as string)}</dt><dd className="text-[26px] font-bold">{v ?? "—"}</dd></div>
            ))}
          </dl>
        </div>
      </section>
      <div className="flex gap-1 border-b border-line" role="tablist">
        {tabs.map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setParams({ tab: k }, { replace: true })}
            className={`-mb-px border-b-2 px-4 py-2.5 text-[15px] ${tab === k ? "border-lapis font-semibold text-ink" : "border-transparent text-ink-soft hover:text-ink"}`}>{label}</button>
        ))}
      </div>
      {tab === "inbox" && <Inbox />}
      {tab === "catalog" && <Catalog />}
      {tab === "rules" && me.data && <Rules me={me.data} />}
      {tab === "profile" && me.data && <Profile me={me.data} />}
    </div>
  );
}

/* ---------------------------------------------------------------- inbox */
function Inbox() {
  const t = useT();
  const list = useQuery({ queryKey: ["seller-inbox"], queryFn: () => api<any[]>("/api/seller/inbox"), refetchInterval: 15_000 });
  const [sel, setSel] = useState<string | null>(null);
  const rows = list.data || [];
  useEffect(() => { if (!sel && rows.length) setSel(rows[0].id); }, [rows.length]); // eslint-disable-line react-hooks/exhaustive-deps
  if (list.isLoading) return <Empty>{t("loading")}</Empty>;
  if (!rows.length) return <Empty>{t("inboxEmpty")}</Empty>;
  return (
    <div className="grid gap-6 lg:grid-cols-[380px_1fr]">
      <ul className="sheet max-h-[720px] divide-y divide-line overflow-y-auto">
        {rows.map((r) => {
          const waiting = r.status === "awaiting_supplier";
          return (
            <li key={r.id}>
              <button type="button" onClick={() => setSel(r.id)} className={`block w-full px-4 py-3.5 text-left ${sel === r.id ? "bg-lapis-soft" : "hover:bg-mineral/60"}`}>
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-medium">{r.request.quantity} × {r.request.product}</span>
                  {waiting && <span className="h-2.5 w-2.5 shrink-0 rounded-full bg-saffron" aria-label={t("needsYourAnswer")} />}
                </div>
                <div className="mt-0.5 flex justify-between text-sm text-ink-soft">
                  <span>{r.buyer}{r.request.city ? `, ${r.request.city}` : ""}</span>
                  <span className="font-medium text-ink">{r.current_price ? `${Number(r.current_price)} ${r.currency}` : "—"}</span>
                </div>
              </button>
            </li>
          );
        })}
      </ul>
      {sel && <InboxDetail id={sel} />}
    </div>
  );
}

function InboxDetail({ id }: { id: string }) {
  const t = useT();
  const qc = useQueryClient();
  const d = useQuery({ queryKey: ["seller-conv", id], queryFn: () => api(`/api/seller/conversations/${id}`), refetchInterval: 15_000 });
  const [price, setPrice] = useState("");
  const [note, setNote] = useState("");
  const answer = useMutation({
    mutationFn: (action: string) => api(`/api/seller/conversations/${id}/respond`, { body: { action, price: action === "counter" ? price : null, note } }),
    onSuccess: () => { setPrice(""); setNote(""); ["seller-conv", "seller-inbox", "seller-stats"].forEach((k) => qc.invalidateQueries({ queryKey: [k] })); },
  });
  if (!d.data) return <Empty>{t("loading")}</Empty>;
  const c = d.data;
  const waiting = c.status === "awaiting_supplier";
  return (
    <div className="space-y-5">
      <Panel title={`${c.request.quantity} ${c.request.unit} — ${c.request.product}`} aside={<Tag tone={waiting ? "warn" : c.status === "declined" ? "bad" : "info"}>{waiting ? t("needsYourAnswer") : t(`cs_${c.status}`)}</Tag>}>
        <dl className="grid grid-cols-2 gap-4 text-sm md:grid-cols-4">
          <div><dt className="text-ink-soft">{c.buyer}</dt><dd className="font-medium">{c.request.city || "—"}</dd></div>
          <div><dt className="text-ink-soft">{t("arriveBy")}</dt><dd className="font-medium">{c.request.needed_by || "—"}</dd></div>
          <div><dt className="text-ink-soft">{t("yourPrice")}</dt><dd className="text-[18px] font-bold">{c.current_price ? Number(c.current_price) : "—"} {c.currency}</dd></div>
          <div><dt className="text-ink-soft">{t("buyerOffer")}</dt><dd className="text-[18px] font-bold text-lapis">{c.buyer_offer ? `${c.buyer_offer} ${c.currency}` : "—"}</dd></div>
        </dl>
        {Object.keys(c.request.specs || {}).length > 0 && (
          <div className="mt-4 flex flex-wrap gap-2">{Object.entries(c.request.specs).map(([k, v]) => <span key={k} className="rounded-md bg-mineral px-2.5 py-1 text-sm">{k.replaceAll("_", " ")}: <b>{String(v)}</b></span>)}</div>
        )}
        {!["declined", "closed"].includes(c.status) && !c.selected && (
          <div className="mt-6 rounded-xl border border-line p-4">
            <div className="flex flex-wrap items-end gap-3">
              <button className="btn-main" disabled={answer.isPending || !c.buyer_offer} onClick={() => answer.mutate("accept")}>{t("accept")}{c.buyer_offer ? ` ${c.buyer_offer}` : ""}</button>
              <div className="flex items-end gap-2">
                <div className="w-32"><Field label={t("yourPrice")} value={price} onChange={setPrice} placeholder={c.current_price ? String(Number(c.current_price)) : ""} /></div>
                <button className="btn-plain" disabled={!Number(price) || answer.isPending} onClick={() => answer.mutate("counter")}>{t("counter")}</button>
              </div>
              <button className="btn-danger ml-auto" disabled={answer.isPending} onClick={() => window.confirm(t("decline") + "?") && answer.mutate("decline")}>{t("decline")}</button>
            </div>
            <div className="mt-3"><Field label={t("noteOptional")} value={note} onChange={setNote} /></div>
            <div className="mt-2"><ErrorText error={answer.error} /></div>
          </div>
        )}
      </Panel>
      <Panel title={t("dialogue")}>
        <PriceSteps steps={(c.price_history || []).map((x: any) => ({ price: Number(x.unit_price), who: x.by }))} currency={c.currency} />
        <div className="mt-5 space-y-3">
          {(c.messages || []).map((m: any, i: number) => (
            <div key={i} className={`flex ${m.from === "buyer" ? "justify-start" : "justify-end"}`}>
              <div className={`max-w-[80%] rounded-2xl px-4 py-3 text-[14px] ${m.from === "buyer" ? "rounded-bl-md bg-mineral" : "rounded-br-md bg-lapis text-white"}`}>
                <div className={`mb-1 text-[12px] ${m.from === "buyer" ? "text-ink-soft" : "text-white/70"}`}>{m.from === "buyer" ? c.buyer : m.from === "seller_agent" ? t("sellerAgent") : t("sellerHuman")}</div>
                <div className="whitespace-pre-wrap">{m.body}</div>
              </div>
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}

export function PriceSteps({ steps, currency }: { steps: { price: number; who?: string }[]; currency?: string }) {
  if (steps.length < 1) return null;
  const max = Math.max(...steps.map((s) => s.price));
  const min = Math.min(...steps.map((s) => s.price));
  const span = max - min || 1;
  return (
    <div className="flex items-end gap-2" aria-label="price history">
      {steps.map((s, i) => (
        <div key={i} className="flex min-w-[56px] flex-1 flex-col items-center gap-1.5">
          <span className={`text-[13px] font-semibold ${i === steps.length - 1 ? "text-tile" : "text-ink-soft"}`}>{s.price}</span>
          <div className={`w-full rounded-t-md ${i === steps.length - 1 ? "bg-tile" : "bg-lapis/25"}`} style={{ height: `${24 + ((s.price - min) / span) * 56}px` }} />
        </div>
      ))}
      {currency && <span className="pb-1 text-[13px] text-ink-faint">{currency}</span>}
    </div>
  );
}

/* ---------------------------------------------------------------- catalog */
const EMPTY = { title: "", category: "", description: "", keywords: "", attrs: "", image_url: "", currency: "USD", list_price: "", floor_price: "", tiers: [] as { min_qty: string; price: string }[],
  moq: "1", stock: "", lead_days: "", incoterm: "EXW", ships_from: "", is_active: true };

function Catalog() {
  const t = useT();
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["seller-products"], queryFn: () => api<any[]>("/api/seller/products") });
  const [edit, setEdit] = useState<any>(null);
  const hide = useMutation({ mutationFn: (pid: string) => api(`/api/seller/products/${pid}`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["seller-products"] }) });
  if (edit) return <ProductForm initial={edit} onDone={() => { setEdit(null); qc.invalidateQueries({ queryKey: ["seller-products"] }); qc.invalidateQueries({ queryKey: ["seller-stats"] }); }} />;
  const rows = (list.data || []).filter((p) => p.is_active);
  return (
    <div className="space-y-4">
      <div className="flex justify-end"><button className="btn-main" onClick={() => setEdit({ ...EMPTY })}>+ {t("addProduct")}</button></div>
      {!rows.length ? <Empty>{t("noProducts")}</Empty> : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {rows.map((p) => (
            <div key={p.id} className="sheet overflow-hidden">
              <div className="aspect-[16/9]"><ProductVisual p={p} /></div>
              <div className="p-4">
                <div className="font-medium">{p.title}</div>
                <div className="mt-1 text-sm text-ink-soft">{p.category}</div>
                <div className="mt-3 flex items-baseline justify-between">
                  <span><b className="text-[18px]">{Number(p.list_price)}</b> <span className="text-sm text-ink-soft">{p.currency}</span></span>
                  {p.floor_price && <span className="text-[13px] text-ink-soft">min {Number(p.floor_price)}</span>}
                </div>
                <div className="mt-3 flex gap-2">
                  <button className="btn-plain flex-1" onClick={() => setEdit({ ...EMPTY, ...p, list_price: String(Number(p.list_price)), floor_price: p.floor_price ? String(Number(p.floor_price)) : "",
                    moq: String(p.moq), stock: p.stock ?? "", lead_days: p.lead_days ?? "", ships_from: p.ships_from || "", image_url: p.image_url || "",
                    attrs: Object.entries(p.attributes || {}).map(([k, v]) => `${k} = ${v}`).join("\n"), tiers: p.tiers.map((x: any) => ({ min_qty: String(x.min_qty), price: String(x.price) })) })}>{t("editProduct")}</button>
                  <button className="btn-quiet" onClick={() => hide.mutate(p.id)}>{t("hideProduct")}</button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function ProductForm({ initial, onDone }: { initial: any; onDone: () => void }) {
  const t = useT();
  const [f, setF] = useState<any>(initial);
  const set = (k: string, v: any) => setF({ ...f, [k]: v });
  const save = useMutation({
    mutationFn: () => {
      const attributes: Record<string, string> = {};
      for (const line of String(f.attrs || "").split("\n")) {
        const [k, ...rest] = line.split("=");
        if (k?.trim() && rest.join("=").trim()) attributes[k.trim().toLowerCase().replace(/\s+/g, "_")] = rest.join("=").trim();
      }
      const body = {
        title: f.title, category: f.category, description: f.description, keywords: f.keywords, attributes, image_url: f.image_url || null,
        currency: f.currency, list_price: f.list_price, floor_price: f.floor_price || null, moq: Number(f.moq) || 1, stock: f.stock === "" ? null : Number(f.stock),
        lead_days: f.lead_days === "" ? null : Number(f.lead_days), incoterm: f.incoterm, ships_from: f.ships_from || null, is_active: true,
        tiers: f.tiers.filter((x: any) => Number(x.min_qty) && Number(x.price)).map((x: any) => ({ min_qty: Number(x.min_qty), price: x.price })),
      };
      return f.id ? api(`/api/seller/products/${f.id}`, { method: "PUT", body }) : api("/api/seller/products", { body });
    },
    onSuccess: onDone,
  });
  return (
    <Panel title={f.id ? t("editProduct") : t("addProduct")} aside={<button className="btn-quiet" onClick={onDone}>{t("cancel")}</button>}>
      <div className="grid gap-4 md:grid-cols-2">
        <div className="md:col-span-2"><Field label={t("title")} value={f.title} onChange={(v) => set("title", v)} /></div>
        <Field label={t("category")} value={f.category} onChange={(v) => set("category", v)} />
        <Field label={t("imageUrl")} value={f.image_url} onChange={(v) => set("image_url", v)} placeholder="https://" />
        <div className="grid grid-cols-[1fr_1fr_90px] gap-3 md:col-span-2">
          <Field label={t("listPrice")} value={f.list_price} onChange={(v) => set("list_price", v)} />
          <Field label={t("floorPrice")} value={f.floor_price} onChange={(v) => set("floor_price", v)} hint={t("floorHint")} />
          <Field label={t("currency")} value={f.currency} onChange={(v) => set("currency", v.toUpperCase().slice(0, 3))} />
        </div>
        <div className="md:col-span-2">
          <span className="field-label">{t("tiersLabel")}</span>
          <div className="space-y-2">
            {f.tiers.map((x: any, i: number) => (
              <div key={i} className="flex items-center gap-2">
                <input className="field max-w-[160px]" placeholder={t("minQty")} aria-label={t("minQty")} value={x.min_qty} onChange={(e) => set("tiers", f.tiers.map((y: any, j: number) => j === i ? { ...y, min_qty: e.target.value } : y))} />
                <input className="field max-w-[160px]" placeholder={t("listPrice")} aria-label={t("listPrice")} value={x.price} onChange={(e) => set("tiers", f.tiers.map((y: any, j: number) => j === i ? { ...y, price: e.target.value } : y))} />
                <button className="btn-quiet" aria-label={t("remove")} onClick={() => set("tiers", f.tiers.filter((_: any, j: number) => j !== i))}>✕</button>
              </div>
            ))}
          </div>
          <button className="btn-quiet mt-1 text-lapis" onClick={() => set("tiers", [...f.tiers, { min_qty: "", price: "" }])}>+ {t("addTier")}</button>
        </div>
        <div className="grid grid-cols-2 gap-3 md:col-span-2 md:grid-cols-5">
          <Field label="MOQ" value={f.moq} onChange={(v) => set("moq", v)} />
          <Field label={t("stock")} value={f.stock} onChange={(v) => set("stock", v)} />
          <Field label={t("leadDays")} value={f.lead_days} onChange={(v) => set("lead_days", v)} />
          <label className="block"><span className="field-label">{t("incoterm")}</span>
            <select className="field" value={f.incoterm} onChange={(e) => set("incoterm", e.target.value)}>{["EXW", "FCA", "FOB", "CIF", "CPT", "DAP", "DDP"].map((x) => <option key={x}>{x}</option>)}</select></label>
          <Field label={t("shipsFrom")} value={f.ships_from} onChange={(v) => set("ships_from", v.toUpperCase().slice(0, 2))} />
        </div>
        <label className="block md:col-span-2"><span className="field-label">{t("attrs")}</span>
          <textarea className="field min-h-[90px]" value={f.attrs} onChange={(e) => set("attrs", e.target.value)} placeholder={"page_count = 48\nbinding = metal spiral"} /></label>
        <label className="block"><span className="field-label">{t("description")}</span><textarea className="field min-h-[90px]" value={f.description} onChange={(e) => set("description", e.target.value)} /></label>
        <label className="block"><span className="field-label">{t("keywords")}</span><textarea className="field min-h-[90px]" value={f.keywords} onChange={(e) => set("keywords", e.target.value)} placeholder="daftar, тетрадь, notebook" /></label>
      </div>
      <div className="mt-5 flex gap-2"><button className="btn-main" disabled={!f.title || !Number(f.list_price) || save.isPending} onClick={() => save.mutate()}>{t("save")}</button></div>
      <div className="mt-2"><ErrorText error={save.error} /></div>
    </Panel>
  );
}

/* ---------------------------------------------------------------- rules & profile */
function Rules({ me }: any) {
  const t = useT();
  const qc = useQueryClient();
  const [r, setR] = useState<any>(me.rules);
  const save = useMutation({ mutationFn: () => api("/api/seller/rules", { method: "PUT", body: r }), onSuccess: () => qc.invalidateQueries({ queryKey: ["seller-me"] }) });
  return (
    <Panel title={t("s_rules")}>
      <Note>{t("rulesHint")}</Note>
      <div className="mt-5 space-y-5">
        <Toggle checked={!!r.auto_negotiate} onChange={(v) => setR({ ...r, auto_negotiate: v })} label={t("autoNeg")} hint={t("autoNegHint")} />
        <div className="grid gap-4 md:grid-cols-3">
          <Field label={t("maxDiscount")} value={r.max_discount_percent} onChange={(v) => setR({ ...r, max_discount_percent: v })} />
          <Field label={t("minDeposit")} value={r.min_deposit_percent} onChange={(v) => setR({ ...r, min_deposit_percent: v })} />
          <Field label={t("validDays")} type="number" value={r.quote_valid_days} onChange={(v) => setR({ ...r, quote_valid_days: Number(v) })} />
        </div>
        <Field label={t("payTerms")} value={r.payment_terms} onChange={(v) => setR({ ...r, payment_terms: v })} />
        <Toggle checked={!!r.allow_below_moq} onChange={(v) => setR({ ...r, allow_below_moq: v })} label={t("belowMoq")} />
        <div className="flex items-center gap-3"><button className="btn-main" onClick={() => save.mutate()} disabled={save.isPending}>{t("save")}</button>{save.isSuccess && <span className="text-sm text-tile">{t("saved")}</span>}</div>
        <ErrorText error={save.error} />
      </div>
    </Panel>
  );
}

function Profile({ me }: any) {
  const t = useT();
  const qc = useQueryClient();
  const [p, setP] = useState<any>({ name: me.name, country: me.country || "", website: me.website || "", address: me.address || "", supplier_type: me.supplier_type === "unknown" ? "manufacturer" : me.supplier_type, about: me.about || "" });
  const save = useMutation({ mutationFn: () => api("/api/seller/profile", { method: "PUT", body: { ...p, country: p.country || null } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["seller-me"] }) });
  return (
    <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
      <Panel title={t("s_profile")}>
        <div className="grid gap-4 md:grid-cols-2">
          <div className="md:col-span-2"><Field label={t("company")} value={p.name} onChange={(v) => setP({ ...p, name: v })} /></div>
          <label className="block"><span className="field-label">{t("sellerType")}</span>
            <select className="field" value={p.supplier_type} onChange={(e) => setP({ ...p, supplier_type: e.target.value })}>
              {["manufacturer", "authorized_distributor", "distributor", "wholesaler", "trading_company"].map((x) => <option key={x} value={x}>{t(`t_${x}`)}</option>)}
            </select></label>
          <Field label={t("country")} value={p.country} onChange={(v) => setP({ ...p, country: v.toUpperCase().slice(0, 2) })} />
          <Field label={t("website2")} value={p.website} onChange={(v) => setP({ ...p, website: v })} />
          <Field label={t("address")} value={p.address} onChange={(v) => setP({ ...p, address: v })} />
          <label className="block md:col-span-2"><span className="field-label">{t("about")}</span><textarea className="field min-h-[110px]" value={p.about} onChange={(e) => setP({ ...p, about: e.target.value })} /></label>
        </div>
        <div className="mt-4 flex items-center gap-3"><button className="btn-main" onClick={() => save.mutate()} disabled={save.isPending}>{t("save")}</button>{save.isSuccess && <span className="text-sm text-tile">{t("saved")}</span>}</div>
        <ErrorText error={save.error} />
      </Panel>
      <div className="space-y-6">
        <Panel title={t("telegram")}><TelegramConnect linked={!!me.telegram_linked} /></Panel>
        <Panel title={t("riskTitle")}>
          <Tag tone={me.verification.verification_level === "unverified" ? "warn" : "good"}>{t(`v_${me.verification.verification_level}`)}</Tag>
          <ul className="mt-3 space-y-1 text-sm text-ink-soft">{me.verification.signals.map((s: any, i: number) => <li key={i}>{s.explanation}</li>)}</ul>
        </Panel>
      </div>
    </div>
  );
}
