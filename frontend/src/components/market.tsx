import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useT } from "../lib/i18n";
import { ErrorText, Field, Tag } from "./ui";

const TONES = ["#E3E9F3", "#DDF0EE", "#FBF0D9", "#EDE7F3", "#E6EEE4"];

export function ProductVisual({ p, className = "" }: { p: any; className?: string }) {
  const [broken, setBroken] = useState(false);
  if (p.image_url && !broken) {
    return <img src={p.image_url} alt="" loading="lazy" onError={() => setBroken(true)} className={`h-full w-full object-cover ${className}`} />;
  }
  const tone = TONES[(p.title?.charCodeAt(0) || 0) % TONES.length];
  return (
    <div className={`flex h-full w-full items-end p-4 ${className}`} style={{ background: tone }}>
      <span className="text-[44px] font-bold leading-none tracking-tight text-lapis/80">{(p.category || p.title || "?").slice(0, 2)}</span>
    </div>
  );
}

export function ProductCard({ p, onOpen }: { p: any; onOpen: () => void }) {
  const t = useT();
  return (
    <button type="button" onClick={onOpen} className="card-lift group flex flex-col overflow-hidden rounded-panel border border-line bg-white text-left">
      <div className="relative aspect-[4/3] overflow-hidden">
        <ProductVisual p={p} className="transition-transform duration-300 group-hover:scale-[1.03]" />
        <div className="absolute left-3 top-3 flex gap-1.5">
          {p.sponsored && <span className="rounded bg-white/90 px-2 py-0.5 text-[12px] font-medium text-ink-soft">{t("sponsored")}</span>}
          {p.for_you && <span className="rounded bg-saffron px-2 py-0.5 text-[12px] font-medium text-ink">{t("matchForYou")}</span>}
        </div>
      </div>
      <div className="flex flex-1 flex-col p-4">
        <div className="line-clamp-2 font-medium leading-snug">{p.title}</div>
        <div className="mt-1 text-[13px] text-ink-soft">{[p.seller?.name, p.seller?.country].filter(Boolean).join(", ")}</div>
        <div className="mt-auto flex items-end justify-between pt-4">
          <div>
            <span className="text-[19px] font-bold">{p.price_from}</span>
            <span className="ml-1 text-sm text-ink-soft">{p.currency} / {t("perUnit")}</span>
          </div>
          <div className="text-right text-[12px] leading-tight text-ink-soft">
            <div>MOQ {p.moq}</div>
            {p.lead_days != null && <div>{p.lead_days} {t("daysShort")}</div>}
          </div>
        </div>
      </div>
    </button>
  );
}

export function ProductModal({ id, onClose }: { id: string; onClose: () => void }) {
  const t = useT();
  const nav = useNavigate();
  const q = useQuery({ queryKey: ["product", id], queryFn: () => api(`/api/catalog/products/${id}`) });
  const [f, setF] = useState({ quantity: "", destination_city: "Toshkent", required_arrival: "" });
  const buy = useMutation({
    mutationFn: () => api(`/api/catalog/products/${id}/request`, { body: { quantity: Number(f.quantity), destination_city: f.destination_city, required_arrival: f.required_arrival || null } }),
    onSuccess: (r: any) => nav(`/p/${r.id}`),
  });
  const p = q.data;
  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-ink/40 p-0 md:items-center md:p-6" onClick={onClose} role="dialog" aria-modal="true">
      <div className="max-h-[92vh] w-full max-w-4xl overflow-y-auto rounded-t-2xl bg-white md:rounded-2xl" onClick={(e) => e.stopPropagation()}>
        {!p ? <div className="p-10 text-ink-soft">{t("loading")}</div> : (
          <div className="grid md:grid-cols-[1fr_1.1fr]">
            <div className="aspect-square md:aspect-auto md:min-h-full"><ProductVisual p={p} /></div>
            <div className="p-6 md:p-8">
              <div className="flex items-start justify-between gap-4">
                <h2 className="text-[22px] font-bold leading-tight">{p.title}</h2>
                <button className="btn-quiet -mr-2 -mt-1" onClick={onClose} aria-label={t("close")}>✕</button>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-ink-soft">
                <span>{p.seller?.name}</span>{p.seller?.country && <span>· {p.seller.country}</span>}
                <Tag tone={p.seller?.verification_level === "unverified" ? "warn" : "good"}>{t(`v_${p.seller?.verification_level}`)}</Tag>
              </div>
              <div className="mt-5 flex items-baseline gap-2">
                <span className="text-[30px] font-bold">{p.price_from}</span><span className="text-ink-soft">{p.currency} / {t("perUnit")} ({t("from")})</span>
              </div>
              {p.tiers.length > 0 && (
                <div className="mt-4">
                  <div className="mb-1.5 text-sm font-medium text-ink-soft">{t("priceTiers")}</div>
                  <div className="flex flex-wrap gap-2">
                    <span className="rounded-md bg-mineral px-3 py-1.5 text-sm">{t("fromQty", { n: p.moq })}: <b>{p.list_price}</b></span>
                    {p.tiers.map((x: any) => <span key={x.min_qty} className="rounded-md bg-mineral px-3 py-1.5 text-sm">{t("fromQty", { n: x.min_qty })}: <b>{x.price}</b></span>)}
                  </div>
                </div>
              )}
              <dl className="mt-5 grid grid-cols-3 gap-3 text-sm">
                <div><dt className="text-ink-soft">MOQ</dt><dd className="font-medium">{p.moq}</dd></div>
                <div><dt className="text-ink-soft">{t("leadDays")}</dt><dd className="font-medium">{p.lead_days ?? "—"}</dd></div>
                <div><dt className="text-ink-soft">{t("incoterm")}</dt><dd className="font-medium">{p.incoterm}{p.ships_from ? `, ${p.ships_from}` : ""}</dd></div>
              </dl>
              {Object.keys(p.attributes || {}).length > 0 && (
                <table className="tbl mt-5 w-full text-sm"><tbody>
                  {Object.entries(p.attributes).map(([k, v]) => <tr key={k}><td className="text-ink-soft">{k.replaceAll("_", " ")}</td><td>{String(v)}</td></tr>)}
                </tbody></table>
              )}
              {p.description && <p className="mt-4 whitespace-pre-wrap text-[15px] text-ink">{p.description}</p>}

              <div className="mt-6 rounded-xl bg-mineral p-4">
                <div className="grid gap-3 sm:grid-cols-3">
                  <Field label={t("quantity")} type="number" value={f.quantity} onChange={(v) => setF({ ...f, quantity: v })} placeholder={String(p.moq)} />
                  <Field label={t("city")} value={f.destination_city} onChange={(v) => setF({ ...f, destination_city: v })} />
                  <Field label={t("arriveBy")} type="date" value={f.required_arrival} onChange={(v) => setF({ ...f, required_arrival: v })} />
                </div>
                <button className="btn-main mt-3 w-full" disabled={!Number(f.quantity) || !f.destination_city || buy.isPending} onClick={() => buy.mutate()}>{t("buyThis")}</button>
                <p className="mt-2 text-[13px] text-ink-soft">{t("buyHint")}</p>
                <div className="mt-2"><ErrorText error={buy.error} /></div>
              </div>
              {p.seller_about && <div className="mt-5"><div className="mb-1 text-sm font-medium text-ink-soft">{t("aboutSeller")}</div><p className="text-sm">{p.seller_about}</p></div>}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export function Recommendations() {
  const t = useT();
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const cats = useQuery({ queryKey: ["cats"], queryFn: () => api<any[]>("/api/catalog/categories") });
  const searching = q.trim().length > 1 || cat;
  const list = useQuery({
    queryKey: ["catalog", q, cat],
    queryFn: () => searching ? api<any[]>(`/api/catalog/search?q=${encodeURIComponent(q)}&category=${encodeURIComponent(cat)}`) : api<any[]>("/api/catalog/recommended?limit=12"),
  });
  return (
    <section>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-[24px] font-bold">{t("forYou")}</h2>
          <p className="mt-1 max-w-2xl text-ink-soft">{t("forYouHint")}</p>
        </div>
        <input className="field max-w-xs" placeholder={t("searchCatalog")} value={q} onChange={(e) => setQ(e.target.value)} aria-label={t("searchCatalog")} />
      </div>
      {(cats.data || []).length > 0 && (
        <div className="mt-4 flex flex-wrap gap-2">
          {[{ name: "", count: 0 }, ...(cats.data || [])].map((c) => (
            <button key={c.name || "all"} type="button" onClick={() => setCat(c.name)} aria-pressed={cat === c.name}
              className={`rounded-full border px-3.5 py-1.5 text-sm ${cat === c.name ? "border-lapis bg-lapis text-white" : "border-line bg-white hover:border-ink-faint"}`}>
              {c.name || t("allCats")}
            </button>
          ))}
        </div>
      )}
      <div className="mt-5">
        {(list.data || []).length === 0 ? (
          <p className="rounded-panel border border-dashed border-line bg-white px-6 py-10 text-center text-ink-soft">{list.isLoading ? t("loading") : t("noProducts")}</p>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{list.data!.map((p) => <ProductCard key={p.id} p={p} onOpen={() => setOpen(p.id)} />)}</div>
        )}
      </div>
      {open && <ProductModal id={open} onClose={() => setOpen(null)} />}
    </section>
  );
}

export function TelegramConnect({ linked }: { linked: boolean }) {
  const t = useT();
  const link = useMutation({ mutationFn: () => api("/api/me/telegram-link", { method: "POST" }) });
  if (linked) return <Tag tone="good">{t("tgConnected")}</Tag>;
  return (
    <div className="space-y-3">
      <p className="hint">{t("tgHint")}</p>
      {!link.data ? <button className="btn-plain" onClick={() => link.mutate()}>{t("tgConnect")}</button> : (
        <div className="space-y-2">
          {!link.data.configured && <p className="text-sm text-saffron-ink">{t("tgNotConfigured")}</p>}
          {link.data.url && <a className="btn-main" href={link.data.url} target="_blank" rel="noreferrer">{t("tgOpen")}</a>}
          <p className="text-sm text-ink-soft">{t("tgCode")} <code className="rounded bg-mineral px-2 py-0.5">/start {link.data.code}</code></p>
        </div>
      )}
      <ErrorText error={link.error} />
    </div>
  );
}

export function Notifications() {
  const t = useT();
  const [open, setOpen] = useState(false);
  const q = useQuery({ queryKey: ["notes"], queryFn: () => api<any[]>("/api/me/notifications"), refetchInterval: 30_000 });
  const n = (q.data || []).filter((x) => !x.read).length;
  return (
    <div className="relative">
      <button type="button" className="btn-quiet relative" onClick={() => setOpen(!open)} aria-label={t("notifications")} aria-expanded={open}>
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true"><path d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15L6 16Z" /><path d="M10 20a2 2 0 0 0 4 0" /></svg>
        {n > 0 && <span className="absolute right-0.5 top-0.5 h-2 w-2 rounded-full bg-saffron" />}
      </button>
      {open && (
        <div className="absolute right-0 z-30 mt-2 w-80 rounded-panel border border-line bg-white p-2 shadow-[0_16px_40px_-18px_rgba(19,42,79,0.45)]">
          {(q.data || []).length === 0 ? <p className="p-3 text-sm text-ink-soft">{t("noNotifications")}</p> : (
            <ul className="max-h-96 divide-y divide-line overflow-y-auto">
              {q.data!.map((x) => (
                <li key={x.id}>
                  <a href={x.link ? new URL(x.link, window.location.origin).pathname + new URL(x.link, window.location.origin).search : "#"} className="block rounded-md p-3 text-sm hover:bg-mineral">
                    {x.text}<span className="mt-1 block text-[12px] text-ink-faint">{x.at ? new Date(x.at).toLocaleString() : ""}</span>
                  </a>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
