import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams, useSearchParams } from "react-router-dom";
import { api, CLOSED, NEEDS_BUYER, STAGE_OF, STAGES, Stage } from "../lib/api";
import { useT } from "../lib/i18n";
import { Empty, ErrorText, Field, Fold, Note, OrderRoute, Panel, RiskTag, Tag, Toggle } from "../components/ui";
import { PriceSteps } from "./Seller";

const LIVE = new Set(["sourcing", "supplier_contacted", "negotiation", "quotations_received", "awaiting_buyer_selection", "awaiting_signature",
  "awaiting_payment", "payment_confirmed", "production", "ready_for_shipment", "in_transit", "customs_processing", "out_for_delivery"]);

export default function Workspace() {
  const { id } = useParams();
  const t = useT();
  const qc = useQueryClient();
  const [params, setParams] = useSearchParams();
  const req = useQuery({
    queryKey: ["p", id],
    queryFn: () => api(`/api/procurements/${id}`),
    refetchInterval: (q) => (LIVE.has((q.state.data as any)?.status) ? 20_000 : false),
  });
  const refresh = () => qc.invalidateQueries({ predicate: (q) => JSON.stringify(q.queryKey).includes(String(id)) });

  if (req.isLoading) return <Empty>{t("loading")}</Empty>;
  if (req.error) return <ErrorText error={req.error} />;
  const r = req.data;
  const current: Stage = STAGE_OF[r.status] ?? "request";
  const stepParam = params.get("step") as Stage | null;
  const view: Stage = stepParam && STAGES.includes(stepParam) ? stepParam : current;
  const setView = (s: Stage) => setParams(s === current ? {} : { step: s }, { replace: true });
  const needs = NEEDS_BUYER.has(r.status);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[26px] font-bold leading-tight md:text-[30px]">{r.title}</h1>
          {r.paused && <div className="mt-1"><Tag tone="warn">{t("paused")}</Tag></div>}
        </div>
        <Lifecycle r={r} onChange={refresh} />
      </div>

      <div className="sheet px-5 pb-4 pt-5 md:px-7">
        <OrderRoute status={r.status} active={view} onPick={setView} />
      </div>

      <div className={`flex flex-wrap items-center justify-between gap-3 rounded-panel border px-5 py-4 ${needs ? "border-saffron bg-saffron-soft" : "border-line bg-white"}`}>
        <div className="flex items-center gap-3">
          <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${needs ? "bg-saffron" : CLOSED.has(r.status) ? "bg-tile" : "bg-lapis"}`} />
          <span className="text-[16px] font-medium">{t(`now_${r.status}`)}</span>
        </div>
        {view !== current && <button className="btn-plain" onClick={() => setView(current)}>{t("goThere")}: {t(`st_${current}`)}</button>}
      </div>

      {view === "request" && <RequestStage r={r} onChange={refresh} />}
      {view === "suppliers" && <SuppliersStage r={r} onChange={refresh} />}
      {view === "offers" && <OffersStage r={r} onChange={refresh} />}
      {view === "contract" && <ContractStage r={r} onChange={refresh} />}
      {view === "payment" && <PaymentStage r={r} onChange={refresh} />}
      {view === "delivery" && <DeliveryStage r={r} onChange={refresh} />}

      <div className="sheet px-5 py-3 md:px-6"><Fold title={t("history")}><History r={r} /></Fold></div>
    </div>
  );
}

function Lifecycle({ r, onChange }: any) {
  const t = useT();
  const m = useMutation({ mutationFn: (a: string) => api(`/api/procurements/${r.id}/lifecycle/${a}`, { method: "POST" }), onSuccess: onChange });
  if (CLOSED.has(r.status)) return null;
  return (
    <div className="flex gap-2">
      <button className="btn-plain" onClick={() => m.mutate(r.paused ? "resume" : "pause")}>{r.paused ? t("resume") : t("pause")}</button>
      <button className="btn-danger" onClick={() => window.confirm(t("confirmCancel")) && m.mutate("cancel")}>{t("cancelOrder")}</button>
    </div>
  );
}

/* ------------------------------------------------------------------ request */
function RequestStage({ r, onChange }: any) {
  return (
    <div className="grid gap-6 lg:grid-cols-[360px_1fr]">
      <Chat r={r} onChange={onChange} />
      <BriefEditor r={r} onChange={onChange} />
    </div>
  );
}

function Chat({ r, onChange }: any) {
  const t = useT();
  const [text, setText] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const send = useMutation({ mutationFn: () => api(`/api/procurements/${r.id}/chat`, { body: { text } }), onSuccess: () => { setText(""); onChange(); } });
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [r.messages?.length]);
  return (
    <aside className="sheet flex max-h-[640px] min-h-[420px] flex-col">
      <div className="border-b border-line px-5 py-3.5 font-semibold">{t("assistant")}</div>
      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {r.messages.map((m: any, i: number) => (
          <div key={i} className={`max-w-[92%] whitespace-pre-wrap rounded-lg px-3.5 py-2.5 text-[15px] ${m.role === "user" ? "ml-auto bg-lapis text-white" : "bg-mineral"}`}>
            {m.content}
            {m.meta?.extractor === "heuristic" && <div className="mt-1.5 text-[13px] text-ink-soft">{t("heuristicNote")}</div>}
          </div>
        ))}
        <div ref={end} />
      </div>
      {r.status === "draft" && (
        <div className="border-t border-line p-3">
          <div className="flex gap-2">
            <input className="field" placeholder={t("answerHere")} value={text} onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && text.trim() && !send.isPending && send.mutate()} />
            <button className="btn-main" disabled={!text.trim() || send.isPending} onClick={() => send.mutate()}>{t("send")}</button>
          </div>
          <div className="mt-2"><ErrorText error={send.error} /></div>
        </div>
      )}
    </aside>
  );
}

function BriefEditor({ r, onChange }: any) {
  const t = useT();
  const [b, setB] = useState<any>(r.brief.data);
  useEffect(() => setB(r.brief.data), [r.brief.version]); // eslint-disable-line react-hooks/exhaustive-deps
  const editable = r.status === "draft";
  const save = useMutation({ mutationFn: () => api(`/api/procurements/${r.id}/brief`, { method: "PUT", body: b }), onSuccess: onChange });
  const approve = useMutation({
    mutationFn: async () => { await api(`/api/procurements/${r.id}/brief`, { method: "PUT", body: b }); return api(`/api/procurements/${r.id}/approve-brief`, { method: "POST" }); },
    onSuccess: onChange,
  });
  const set = (k: string, v: any) => setB({ ...b, [k]: v });
  const setAttr = (i: number, k: string, v: any) => set("attributes", b.attributes.map((a: any, j: number) => (j === i ? { ...a, [k]: v } : a)));
  const qtyUnconfirmed = (r.brief.data.additional_conditions || []).includes("QUANTITY NOT YET CONFIRMED");
  const list = (v: string) => v.split(",").map((x) => x.trim()).filter(Boolean);

  return (
    <Panel title={`${t("specTitle")}`} aside={<span className="text-sm text-ink-faint">{t("version")} {r.brief.version}</span>}>
      {!editable && <div className="mb-4"><Note>{t("briefLocked")}</Note></div>}
      {editable && qtyUnconfirmed && <div className="mb-4"><Note tone="warn">{t("qtyUnconfirmed")}</Note></div>}
      <div className="grid gap-4 md:grid-cols-2">
        <div className="md:col-span-2"><Field label={t("product")} value={b.product} onChange={(v) => set("product", v)} disabled={!editable} /></div>
        <div className="grid grid-cols-[1fr_110px] gap-3">
          <Field label={t("quantity")} type="number" value={b.quantity} onChange={(v) => set("quantity", Number(v))} disabled={!editable} />
          <Field label={t("unit")} value={b.quantity_unit} onChange={(v) => set("quantity_unit", v)} disabled={!editable} />
        </div>
        <Field label={t("city")} value={b.destination_city || ""} onChange={(v) => set("destination_city", v || null)} disabled={!editable} />
        <Field label={t("arriveBy")} type="date" value={b.required_arrival || ""} onChange={(v) => set("required_arrival", v || null)} disabled={!editable} />
      </div>

      <h3 className="mb-2 mt-7 font-semibold">{t("features")}</h3>
      <div className="overflow-x-auto">
        <table className="tbl w-full">
          <thead><tr><th>{t("featureName")}</th><th>{t("featureValue")}</th><th className="w-24">{t("unit")}</th><th className="w-24 text-center">{t("mustHave")}</th><th className="w-10" /></tr></thead>
          <tbody>
            {b.attributes.map((a: any, i: number) => (
              <tr key={i}>
                <td><input className="field py-1.5" aria-label={t("featureName")} value={a.key.replaceAll("_", " ")} disabled={!editable} onChange={(e) => setAttr(i, "key", e.target.value.trim().replace(/\W+/g, "_").toLowerCase())} /></td>
                <td><input className="field py-1.5" aria-label={t("featureValue")} value={String(a.value ?? "")} disabled={!editable} onChange={(e) => setAttr(i, "value", e.target.value)} /></td>
                <td><input className="field py-1.5" aria-label={t("unit")} value={a.unit || ""} disabled={!editable} onChange={(e) => setAttr(i, "unit", e.target.value || null)} /></td>
                <td className="text-center"><input type="checkbox" className="mt-2.5 h-4 w-4 accent-lapis" aria-label={t("mustHave")} checked={a.mandatory} disabled={!editable} onChange={(e) => setAttr(i, "mandatory", e.target.checked)} /></td>
                <td>{editable && <button className="btn-quiet" aria-label={t("remove")} title={t("remove")} onClick={() => set("attributes", b.attributes.filter((_: any, j: number) => j !== i))}>✕</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {editable && <button className="btn-quiet mt-2 text-lapis" onClick={() => set("attributes", [...b.attributes, { key: "", value: "", type: "text", unit: null, mandatory: true, match_kind: "equals" }])}>+ {t("addFeature")}</button>}

      <div className="mt-5">
        <Fold title={t("more")}>
          <div className="grid gap-4 md:grid-cols-2">
            <Field label={t("customization")} value={b.customization || ""} onChange={(v) => set("customization", v || null)} disabled={!editable} />
            <Field label={t("packaging")} value={b.packaging || ""} onChange={(v) => set("packaging", v || null)} disabled={!editable} />
            <div className="grid grid-cols-[1fr_100px] gap-3">
              <Field label={t("budget")} value={b.budget_amount || ""} onChange={(v) => set("budget_amount", v || null)} disabled={!editable} />
              <Field label={t("currency")} value={b.budget_currency || ""} onChange={(v) => set("budget_currency", v.toUpperCase() || null)} disabled={!editable} />
            </div>
            <Field label={t("origins")} value={(b.preferred_origins || []).join(", ")} onChange={(v) => set("preferred_origins", list(v).map((x) => x.toUpperCase()))} disabled={!editable} />
            <Field label={t("certs")} value={(b.certifications || []).join(", ")} onChange={(v) => set("certifications", list(v))} disabled={!editable} />
          </div>
        </Fold>
      </div>

      {editable && (
        <div className="mt-6 flex flex-wrap items-center gap-3 border-t border-line pt-5">
          <button className="btn-main" onClick={() => approve.mutate()} disabled={approve.isPending}>{approve.isPending ? t("analysing") : t("approveBriefLive")}</button>
          <button className="btn-plain" onClick={() => save.mutate()} disabled={save.isPending}>{t("saveChanges")}</button>
          {save.isSuccess && <span className="text-sm text-tile">{t("saved")}</span>}
        </div>
      )}
      <div className="mt-3 space-y-2"><ErrorText error={save.error} /><ErrorText error={approve.error} /></div>
    </Panel>
  );
}

/* ------------------------------------------------------------------ policy */
function usePolicy(r: any, onChange: () => void) {
  const [p, setP] = useState<any>(() => ({
    mode: r.agent_mode, max_unit_price: "", target_unit_price: "", currency: "USD", require_approval_for_first_contact: true,
    autopilot: false, max_rounds: 3, max_deposit_percent: "30", acceptable_incoterms: [], preferred_incoterm: "DAP",
    request_samples: false, request_price_tiers: true, reveal_target: true, followup_after_hours: 48, max_followups: 2, ...r.agent_policy,
  }));
  const save = useMutation({
    mutationFn: () => api(`/api/procurements/${r.id}/policy`, { method: "PUT", body: {
      ...p, mode: Number(p.mode), max_unit_price: p.max_unit_price || null, target_unit_price: p.target_unit_price || null,
      max_deposit_percent: p.max_deposit_percent === "" ? null : p.max_deposit_percent, max_rounds: Number(p.max_rounds),
      followup_after_hours: Number(p.followup_after_hours), max_followups: Number(p.max_followups),
    } }),
    onSuccess: onChange,
  });
  return { p, setP, save };
}

function AgentPermissions({ r, onChange }: any) {
  const t = useT();
  const { p, setP, save } = usePolicy(r, onChange);
  return (
    <Panel title={t("agentTitle")} aside={<button className="btn-main" onClick={() => save.mutate()} disabled={save.isPending}>{t("saveSettings")}</button>}>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5" role="radiogroup">
        {[1, 2, 3, 4, 5].map((v) => (
          <button key={v} type="button" role="radio" aria-checked={Number(p.mode) === v} onClick={() => setP({ ...p, mode: v })}
            className={`rounded-lg border-2 p-3.5 text-left transition-colors ${Number(p.mode) === v ? "border-lapis bg-lapis-soft" : "border-line hover:border-ink-faint"}`}>
            <div className="font-medium">{t(`mode${v}`)}</div>
            <div className="mt-1 text-[13px] leading-snug text-ink-soft">{t(`mode${v}d`)}</div>
          </button>
        ))}
      </div>
      <p className="mt-4 text-sm text-ink-soft">{t("agentNever")}</p>
      {save.isSuccess && <p className="mt-2 text-sm text-tile">{t("saved")}</p>}
      <div className="mt-2"><ErrorText error={save.error} /></div>
    </Panel>
  );
}

function NegotiationGoals({ r, onChange }: any) {
  const t = useT();
  const { p, setP, save } = usePolicy(r, onChange);
  const terms = ["EXW", "FOB", "CIF", "CPT", "DAP", "DDP"];
  return (
    <div className="space-y-5">
      <p className="hint">{t("goalsHint")}</p>
      <div className="grid gap-4 md:grid-cols-4">
        <Field label={t("targetPrice")} value={p.target_unit_price ?? ""} onChange={(v) => setP({ ...p, target_unit_price: v })} />
        <Field label={t("maxPrice")} value={p.max_unit_price ?? ""} onChange={(v) => setP({ ...p, max_unit_price: v })} />
        <Field label={t("currency")} value={p.currency} onChange={(v) => setP({ ...p, currency: v.toUpperCase().slice(0, 3) })} />
        <Field label={t("maxDeposit")} value={p.max_deposit_percent ?? ""} onChange={(v) => setP({ ...p, max_deposit_percent: v })} />
        <Field label={t("rounds")} type="number" value={p.max_rounds} onChange={(v) => setP({ ...p, max_rounds: v })} />
        <Field label={t("followups")} type="number" value={p.followup_after_hours} onChange={(v) => setP({ ...p, followup_after_hours: v })} />
      </div>
      <div>
        <span className="field-label">{t("terms")}</span>
        <div className="flex flex-wrap gap-2">
          {terms.map((x) => {
            const on = (p.acceptable_incoterms || []).includes(x);
            return (
              <button key={x} type="button" aria-pressed={on}
                onClick={() => setP({ ...p, acceptable_incoterms: on ? p.acceptable_incoterms.filter((y: string) => y !== x) : [...(p.acceptable_incoterms || []), x] })}
                className={`rounded-md border px-3 py-1.5 text-sm ${on ? "border-lapis bg-lapis text-white" : "border-line bg-white"}`}>{x}</button>
            );
          })}
        </div>
        <p className="mt-1 text-[13px] text-ink-faint">{t("termsHint")}</p>
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <Toggle checked={!!p.autopilot} onChange={(v) => setP({ ...p, autopilot: v })} label={t("autopilot")} hint={t("autopilotHint")} />
        <Toggle checked={!!p.reveal_target} onChange={(v) => setP({ ...p, reveal_target: v })} label={t("revealTarget")} />
        <Toggle checked={!!p.request_price_tiers} onChange={(v) => setP({ ...p, request_price_tiers: v })} label={t("askTiers")} />
        <Toggle checked={!!p.request_samples} onChange={(v) => setP({ ...p, request_samples: v })} label={t("askSamples")} />
      </div>
      <div className="flex items-center gap-3">
        <button className="btn-main" onClick={() => save.mutate()} disabled={save.isPending}>{t("saveSettings")}</button>
        {save.isSuccess && <span className="text-sm text-tile">{t("saved")}</span>}
      </div>
      <ErrorText error={save.error} />
    </div>
  );
}

/* ------------------------------------------------------------------ suppliers */
function SuppliersStage({ r, onChange }: any) {
  const t = useT();
  const qc = useQueryClient();
  const sups = useQuery({ queryKey: ["sups", r.id], queryFn: () => api<any[]>(`/api/procurements/${r.id}/suppliers`), enabled: r.status !== "draft" });
  const reload = () => { qc.invalidateQueries({ queryKey: ["sups", r.id] }); qc.invalidateQueries({ queryKey: ["rfq", r.id] }); onChange(); };
  const discover = useMutation({ mutationFn: () => api(`/api/procurements/${r.id}/discover`, { method: "POST" }), onSuccess: reload });
  const [picked, setPicked] = useState<string[]>([]);
  if (r.status === "draft") return <Empty>{t("now_draft")}</Empty>;
  const rows = sups.data || [];
  return (
    <div className="space-y-6">
      <AgentPermissions r={r} onChange={onChange} />
      <Panel title={t("st_suppliers")} aside={<button className="btn-plain" onClick={() => discover.mutate()} disabled={discover.isPending}>{discover.isPending ? t("searching") : t("findSuppliers")}</button>}>
        <div className="space-y-2">
          {discover.data?.status === "unavailable" && <Note tone="warn">{t("searchUnavailable")}</Note>}
          {discover.data?.status === "ok" && <Note tone="good">{t("foundN", { n: discover.data.new_candidates })}</Note>}
          <ErrorText error={discover.error} />
        </div>
        {rows.length === 0 ? <div className="mt-3"><Empty>{t("noSuppliers")}</Empty></div> : (
          <ul className="mt-3 divide-y divide-line">
            {rows.map((s) => (
              <li key={s.supplier_id} className="flex flex-wrap items-start gap-4 py-3.5">
                <input type="checkbox" className="mt-1.5 h-4 w-4 accent-lapis" aria-label={s.name} checked={picked.includes(s.supplier_id)}
                  onChange={(e) => setPicked(e.target.checked ? [...picked, s.supplier_id] : picked.filter((x) => x !== s.supplier_id))} />
                <div className="min-w-0 flex-1">
                  <div className="font-medium">{s.name}</div>
                  <div className="text-sm text-ink-soft">{[s.country, s.website, !s.has_email && t("noEmail")].filter(Boolean).join(", ")}</div>
                  {s.risk.signals.length > 0 && (
                    <ul className="mt-1.5 space-y-0.5 text-[13px] text-ink-soft">{s.risk.signals.slice(0, 3).map((x: any, i: number) => <li key={i}>{x.explanation}</li>)}</ul>
                  )}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <Tag>{t(`t_${s.type}`)}</Tag>
                  <Tag tone={s.risk.verification_level === "unverified" ? "warn" : "good"}>{t(`v_${s.risk.verification_level}`)}</Tag>
                  <RiskTag level={s.risk.risk_level} />
                </div>
              </li>
            ))}
          </ul>
        )}
        <div className="mt-4"><AddSupplier rid={r.id} onDone={reload} /></div>
      </Panel>
      <RfqPanel r={r} picked={picked} onSent={() => { setPicked([]); reload(); }} />
    </div>
  );
}

function AddSupplier({ rid, onDone }: any) {
  const t = useT();
  const blank = { name: "", website: "", email: "", country: "", supplier_type: "unknown", source_url: "" };
  const [f, setF] = useState<any>(blank);
  const m = useMutation({
    mutationFn: () => api(`/api/procurements/${rid}/suppliers`, { body: { ...f, country: f.country || null, website: f.website || null, email: f.email || null } }),
    onSuccess: () => { setF(blank); onDone(); },
  });
  return (
    <Fold title={`+ ${t("addKnown")}`}>
      <div className="grid gap-3 md:grid-cols-3">
        <Field label={t("supName")} value={f.name} onChange={(v) => setF({ ...f, name: v })} />
        <Field label={t("website")} value={f.website} onChange={(v) => setF({ ...f, website: v })} />
        <Field label={t("salesEmail")} value={f.email} onChange={(v) => setF({ ...f, email: v })} />
        <Field label={t("country")} value={f.country} onChange={(v) => setF({ ...f, country: v.toUpperCase().slice(0, 2) })} />
        <label className="block"><span className="field-label">{t("supType")}</span>
          <select className="field" value={f.supplier_type} onChange={(e) => setF({ ...f, supplier_type: e.target.value })}>
            {["unknown", "manufacturer", "authorized_distributor", "wholesaler", "trading_company", "broker"].map((x) => <option key={x} value={x}>{t(`t_${x}`)}</option>)}
          </select>
        </label>
        <Field label={t("source")} value={f.source_url} onChange={(v) => setF({ ...f, source_url: v })} />
      </div>
      <div className="mt-3 flex gap-2"><button className="btn-main" disabled={!f.name || !f.source_url || m.isPending} onClick={() => m.mutate()}>{t("add")}</button></div>
      <div className="mt-2"><ErrorText error={m.error} /></div>
    </Fold>
  );
}

function RfqPanel({ r, picked, onSent }: any) {
  const t = useT();
  const qc = useQueryClient();
  const saved = useQuery({ queryKey: ["rfq", r.id], queryFn: () => api(`/api/procurements/${r.id}/rfq`) });
  const [draft, setDraft] = useState<any>(null);
  useEffect(() => { if (saved.data) setDraft({ subject: saved.data.subject, body: saved.data.body }); }, [saved.data?.rfq_id]); // eslint-disable-line react-hooks/exhaustive-deps
  const make = useMutation({ mutationFn: () => api(`/api/procurements/${r.id}/rfq`, { method: "POST" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["rfq", r.id] }) });
  const send = useMutation({
    mutationFn: () => api(`/api/procurements/${r.id}/rfq/${saved.data.rfq_id}/send`, { body: { supplier_ids: picked, subject: draft.subject, body: draft.body } }),
    onSuccess: onSent,
  });
  const canMake = ["sourcing", "supplier_contacted", "negotiation", "quotations_received", "requirements_approved"].includes(r.status);
  return (
    <Panel title={t("rfqTitle")} aside={canMake && <button className="btn-plain" onClick={() => make.mutate()} disabled={make.isPending}>{saved.data ? t("remakeRfq") : t("makeRfq")}</button>}>
      <p className="hint mb-3">{t("rfqHint")}</p>
      <ErrorText error={make.error} />
      {saved.data && draft && (
        <div className="space-y-3">
          <input className="field" aria-label="subject" value={draft.subject} onChange={(e) => setDraft({ ...draft, subject: e.target.value })} />
          <textarea className="field min-h-[280px] font-[inherit] text-[14px] leading-relaxed" aria-label="letter" value={draft.body} onChange={(e) => setDraft({ ...draft, body: e.target.value })} />
          <div className="flex flex-wrap items-center gap-3">
            <button className="btn-main" disabled={!picked.length || send.isPending} onClick={() => send.mutate()}>{t("sendTo", { n: picked.length })}</button>
            {!picked.length && <span className="hint">{t("pickFirst")}</span>}
          </div>
          {(send.data?.results || saved.data.recipients || []).length > 0 && (
            <ul className="space-y-1 text-sm">
              {(send.data?.results || saved.data.recipients).map((x: any, i: number) => (
                <li key={i} className="flex flex-wrap gap-2"><Tag tone={x.status === "sent" ? "good" : "bad"}>{x.status === "sent" ? t("sent") : t("notSent")}</Tag><span className="text-ink-soft">{x.reason}</span></li>
              ))}
            </ul>
          )}
          <ErrorText error={send.error} />
        </div>
      )}
    </Panel>
  );
}

/* ------------------------------------------------------------------ offers & negotiation */
function OffersStage({ r, onChange }: any) {
  const t = useT();
  const qc = useQueryClient();
  const convs = useQuery({ queryKey: ["convs", r.id], queryFn: () => api<any[]>(`/api/procurements/${r.id}/conversations`), refetchInterval: 20_000 });
  const reload = () => { ["convs", "questions", "cmp"].forEach((k) => qc.invalidateQueries({ queryKey: [k, r.id] })); onChange(); };
  const bafo = useMutation({ mutationFn: () => api(`/api/procurements/${r.id}/bafo`, { method: "POST" }), onSuccess: reload });
  const all = useMutation({ mutationFn: () => api(`/api/procurements/${r.id}/negotiate-all`, { method: "POST" }), onSuccess: reload });
  const market = useMutation({ mutationFn: () => api(`/api/procurements/${r.id}/marketplace`, { method: "POST" }), onSuccess: reload });
  const hasGoals = !!(r.agent_policy?.target_unit_price || r.agent_policy?.max_unit_price);
  const list = convs.data || [];
  return (
    <div className="space-y-6">
      <Questions r={r} onChange={reload} />
      <Panel title={t("negTitle")} aside={<>
        <button className="btn-plain" onClick={() => market.mutate()} disabled={market.isPending}>{market.isPending ? t("searching") : t("rerunMarket")}</button>
        {list.length > 0 && <>
        <button className="btn-plain" onClick={() => all.mutate()} disabled={all.isPending}>{t("negotiateAll")}</button>
        <button className="btn-plain" onClick={() => window.confirm(t("bafoConfirm")) && bafo.mutate()} disabled={bafo.isPending}>{t("bafo")}</button>
        </>}
      </>}>
        <div className="mb-5"><Fold title={t("goalsTitle")} defaultOpen={!hasGoals}><NegotiationGoals r={r} onChange={onChange} /></Fold></div>
        <ErrorText error={bafo.error || all.error || market.error} />
        {market.data?.offers?.length > 0 && <div className="mb-3"><Note tone="good">{t("liveOffers", { n: market.data.offers.length })}</Note></div>}
        {list.length === 0 ? <Empty>{t("negEmpty")}</Empty> : <div className="space-y-4">{list.map((c) => <ConversationCard key={c.id} c={c} onChange={reload} />)}</div>}
      </Panel>
      <Comparison r={r} onChange={onChange} />
    </div>
  );
}

function Questions({ r, onChange }: any) {
  const t = useT();
  const qs = useQuery({ queryKey: ["questions", r.id], queryFn: () => api<any[]>(`/api/procurements/${r.id}/questions`), refetchInterval: 20_000 });
  const open = (qs.data || []).filter((q) => q.status === "open");
  if (!open.length) return null;
  return (
    <Panel title={t("questionsTitle")} className="border-saffron">
      <ul className="divide-y divide-line">{open.map((q) => <QuestionRow key={q.id} q={q} onChange={onChange} />)}</ul>
    </Panel>
  );
}

function QuestionRow({ q, onChange }: any) {
  const t = useT();
  const [a, setA] = useState("");
  const m = useMutation({ mutationFn: (dismiss: boolean) => api(`/api/questions/${q.id}`, { body: { answer: a, dismiss } }), onSuccess: onChange });
  const answerable = q.kind === "supplier_question" || q.kind === "alternative_offered";
  return (
    <li className="py-3.5">
      <div className="mb-1"><Tag tone={q.kind === "recommendation" ? "good" : "warn"}>{t(`q_${q.kind}`)}</Tag></div>
      <p className="whitespace-pre-wrap">{q.text}</p>
      <div className="mt-2 flex flex-wrap gap-2">
        {answerable && <input className="field max-w-xl flex-1" placeholder={t("yourAnswer")} value={a} onChange={(e) => setA(e.target.value)} />}
        {answerable && <button className="btn-main" disabled={!a.trim() || m.isPending} onClick={() => m.mutate(false)}>{t("answerSend")}</button>}
        <button className="btn-quiet" onClick={() => m.mutate(true)}>{t("dismiss")}</button>
      </div>
      {m.data && m.data.sent === false && m.data.error && <div className="mt-2"><Note tone="warn">{t("notSent")}: {m.data.error}</Note></div>}
      <ErrorText error={m.error} />
    </li>
  );
}

function ConversationCard({ c, onChange }: any) {
  const t = useT();
  const platform = c.channel === "platform";
  const [show, setShow] = useState(platform);
  const [paste, setPaste] = useState("");
  const [draftText, setDraftText] = useState<string | null>(null);
  const detail = useQuery({ queryKey: ["conv", c.id, c.round, c.status], queryFn: () => api(`/api/conversations/${c.id}`), enabled: show });
  const done = () => { setDraftText(null); onChange(); detail.refetch(); };
  const step = useMutation({ mutationFn: () => api(`/api/conversations/${c.id}/negotiate`, { method: "POST" }), onSuccess: done });
  const sendDraft = useMutation({ mutationFn: () => api(`/api/conversations/${c.id}/messages/${c.draft.id}/send`, { body: { body: draftText ?? c.draft.body } }), onSuccess: done });
  const discard = useMutation({ mutationFn: () => api(`/api/conversations/${c.id}/messages/${c.draft.id}/discard`, { method: "POST" }), onSuccess: done });
  const inbound = useMutation({ mutationFn: () => api(`/api/conversations/${c.id}/inbound`, { body: { body: paste } }), onSuccess: () => { setPaste(""); done(); } });
  const auto = useMutation({ mutationFn: (enabled: boolean) => api(`/api/conversations/${c.id}/autopilot`, { method: "PUT", body: { enabled } }), onSuccess: onChange });
  const tone = ["draft_ready", "awaiting_buyer"].includes(c.status) ? "warn" : c.status === "recommended" ? "good" : ["declined", "no_response"].includes(c.status) ? "bad" : "info";
  const lastError = sendDraft.data && !sendDraft.data.sent ? sendDraft.data.error : step.data?.error;

  return (
    <article className="rounded-lg border border-line">
      <div className="flex flex-wrap items-start gap-x-8 gap-y-3 p-4">
        <div className="min-w-[200px] flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold">{c.supplier}</span>
            {c.country && <span className="text-sm text-ink-faint">{c.country}</span>}
            <Tag tone={tone as any}>{t(`cs_${c.status}`)}</Tag>
            <Tag tone={platform ? "good" : "plain"}>{platform ? t("instant") : t("viaEmail")}</Tag>
          </div>
          {c.last_message && <p className="mt-1 line-clamp-2 text-sm text-ink-soft">{c.last_message}</p>}
        </div>
        <dl className="grid grid-cols-3 gap-6 text-sm">
          <div><dt className="text-ink-soft">{t("firstPrice")}</dt><dd className="font-medium">{c.first_price ? `${c.first_price} ${c.currency}` : "—"}</dd></div>
          <div><dt className="text-ink-soft">{t("nowPrice")}</dt><dd className="font-semibold">{c.current_price ? `${c.current_price} ${c.currency}` : "—"}</dd></div>
          <div><dt className="text-ink-soft">{t("saving")}</dt><dd className={`font-medium ${Number(c.savings_percent) > 0 ? "text-tile" : ""}`}>{c.savings_percent ? `${c.savings_percent}%` : "—"}</dd></div>
        </dl>
      </div>

      {c.draft && (
        <div className="border-t border-line bg-saffron-soft/50 p-4">
          <div className="mb-2 text-sm font-medium">{t("draftLabel")}</div>
          <textarea className="field min-h-[160px] text-[14px]" value={draftText ?? c.draft.body} onChange={(e) => setDraftText(e.target.value)} />
          <div className="mt-2 flex flex-wrap gap-2">
            <button className="btn-main" disabled={sendDraft.isPending} onClick={() => sendDraft.mutate()}>{t("approveSend")}</button>
            <button className="btn-quiet" onClick={() => discard.mutate()}>{t("discard")}</button>
          </div>
        </div>
      )}
      {lastError && <div className="px-4 pb-3"><Note tone="warn">{t("notSent")}: {lastError}</Note></div>}

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line px-4 py-3">
        {!["declined", "closed"].includes(c.status) && !c.draft && <button className="btn-plain" disabled={step.isPending} onClick={() => step.mutate()}>{t("nextStep")}</button>}
        <button className="btn-quiet" onClick={() => setShow(!show)}>{show ? t("hideLetters") : t("showLetters")} ({c.messages})</button>
        <div className="ml-auto"><Toggle checked={c.autopilot} onChange={(v) => auto.mutate(v)} label={t("autopilot")} /></div>
      </div>
      {step.data?.move && !step.data.move.message_id && <div className="px-4 pb-3"><Note>{step.data.move.reason}</Note></div>}
      <ErrorText error={step.error || sendDraft.error || inbound.error || auto.error} />

      {show && platform && (
        <div className="space-y-4 border-t border-line p-4">
          {c.price_history.length > 0 && <div><div className="mb-2 text-sm font-medium text-ink-soft">{t("priceSteps")}</div>
            <PriceSteps steps={c.price_history.map((x: any) => ({ price: Number(x.unit_price) }))} currency={c.currency} /></div>}
          {(detail.data?.messages || []).filter((m: any) => ["sent", "received"].includes(m.status)).map((m: any) => (
            <div key={m.id} className={`flex ${m.direction === "outbound" ? "justify-end" : "justify-start"}`}>
              <div className={`max-w-[80%] rounded-2xl px-4 py-3 text-[14px] ${m.direction === "outbound" ? "rounded-br-md bg-lapis text-white" : "rounded-bl-md bg-mineral"}`}>
                <div className={`mb-1 text-[12px] ${m.direction === "outbound" ? "text-white/70" : "text-ink-soft"}`}>
                  {m.direction === "outbound" ? t("buyerAgent") : m.sent_by === "seller" ? `${c.supplier} — ${t("sellerHuman")}` : `${c.supplier} — ${t("sellerAgent")}`}
                </div>
                <div className="whitespace-pre-wrap">{m.body}</div>
              </div>
            </div>
          ))}
        </div>
      )}
      {show && !platform && (
        <div className="space-y-3 border-t border-line p-4">
          {(detail.data?.messages || []).map((m: any) => (
            <div key={m.id} className={`rounded-md p-3 text-[14px] ${m.direction === "inbound" ? "bg-mineral" : "border border-line"}`}>
              <div className="mb-1 flex flex-wrap gap-2 text-[13px] text-ink-soft">
                <span>{m.direction === "inbound" ? c.supplier : "BTWMarket"}</span>
                <span>{new Date(m.at).toLocaleString()}</span>
                {m.direction === "outbound" && <Tag tone={m.status === "sent" ? "good" : m.status === "failed" ? "bad" : "plain"}>{m.status === "sent" ? t("sent") : m.status}</Tag>}
              </div>
              <div className="whitespace-pre-wrap">{m.body}</div>
              {m.flags?.injection?.length > 0 && <div className="mt-2"><Note tone="bad">{t("injection")}</Note></div>}
              {(m.flags?.fraud || []).map((f: string, i: number) => <div key={i} className="mt-2"><Note tone="bad">{f}</Note></div>)}
            </div>
          ))}
          <div>
            <label className="field-label">{t("addReply")}</label>
            <p className="mb-2 text-[13px] text-ink-faint">{t("addReplyHint")}</p>
            <textarea className="field min-h-[100px]" value={paste} onChange={(e) => setPaste(e.target.value)} />
            <button className="btn-plain mt-2" disabled={!paste.trim() || inbound.isPending} onClick={() => inbound.mutate()}>{t("analyse")}</button>
          </div>
        </div>
      )}
    </article>
  );
}

function Comparison({ r, onChange }: any) {
  const t = useT();
  const cmp = useQuery({ queryKey: ["cmp", r.id], queryFn: () => api(`/api/procurements/${r.id}/comparison`) });
  const [open, setOpen] = useState<string | null>(null);
  const sel = useMutation({ mutationFn: (qid: string) => api(`/api/procurements/${r.id}/select`, { body: { quotation_id: qid } }), onSuccess: onChange });
  const canSelect = ["awaiting_buyer_selection", "quotations_received", "negotiation"].includes(r.status);
  return (
    <Panel title={t("compareTitle")}>
      <p className="hint mb-4">{t("compareHint")}</p>
      {cmp.isLoading ? <Empty>{t("loading")}</Empty> : cmp.error ? <ErrorText error={cmp.error} /> : (() => {
        const { ranking, details, target_currency } = cmp.data;
        return (
          <div className="space-y-3">
            {ranking.ranked.length === 0 ? <Empty>{t("noOffers")}</Empty> : ranking.ranked.map((o: any) => {
              const d = details[o.quotation_id];
              return (
                <div key={o.quotation_id} className={`rounded-lg border p-4 ${o.position === 1 ? "border-2 border-lapis" : "border-line"}`}>
                  <div className="flex flex-wrap items-start gap-4">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-lapis font-semibold text-white">{o.position}</span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold">{o.supplier}</span>
                        <span className="text-sm text-ink-faint">{d.supplier.country}</span>
                        {o.labels.map((l: string) => <Tag key={l} tone="info">{t(`lb_${l}`)}</Tag>)}
                        {o.eligibility !== "fully_eligible" && <Tag tone="warn">{t("notConfirmed")}</Tag>}
                      </div>
                      <dl className="mt-3 grid grid-cols-2 gap-4 text-sm md:grid-cols-5">
                        <div><dt className="text-ink-soft">{t("unitPrice")}</dt><dd className="font-medium">{d.quotation.unit_price} {d.quotation.currency}</dd></div>
                        <div><dt className="text-ink-soft">{t("totalCost", { c: target_currency })}</dt><dd className="font-semibold">{Number(o.landed_total).toLocaleString()}</dd>
                          {!d.landed_cost?.is_complete && <dd className="text-[13px] text-saffron-ink">{t("partial")}</dd>}</div>
                        <div><dt className="text-ink-soft">{t("arrival")}</dt><dd>{o.arrival || t("unknown")}</dd></div>
                        <div><dt className="text-ink-soft">{t("minOrder")}</dt><dd>{d.quotation.moq ?? t("unknown")}</dd></div>
                        <div><dt className="text-ink-soft">{t("validUntil")}</dt><dd>{d.quotation.valid_until || t("unknown")}</dd></div>
                      </dl>
                    </div>
                    <div className="flex flex-col gap-2">
                      {canSelect && <button className="btn-main" onClick={() => window.confirm(t("chooseConfirm", { s: o.supplier })) && sel.mutate(o.quotation_id)}>{t("choose")}</button>}
                      <button className="btn-quiet" onClick={() => setOpen(open === o.quotation_id ? null : o.quotation_id)}>{open === o.quotation_id ? t("hide") : t("details")}</button>
                    </div>
                  </div>
                  {open === o.quotation_id && <OfferDetails o={o} d={d} />}
                </div>
              );
            })}
            {[...ranking.excluded, ...(ranking.not_shown || [])].length > 0 && (
              <div className="pt-2">
                <h3 className="mb-1 text-sm font-medium text-ink-soft">{t("notRanked")}</h3>
                <ul className="space-y-1 text-sm">{[...ranking.excluded, ...(ranking.not_shown || [])].map((e: any) => <li key={e.quotation_id}><span className="font-medium">{e.supplier}</span> <span className="text-ink-soft">{e.reason}</span></li>)}</ul>
              </div>
            )}
            <ErrorText error={sel.error} />
          </div>
        );
      })()}
    </Panel>
  );
}

function OfferDetails({ o, d }: any) {
  const t = useT();
  const tone = (s: string) => (s === "fully_satisfied" ? "good" : s === "not_satisfied" ? "bad" : "warn");
  return (
    <div className="mt-4 grid gap-6 border-t border-line pt-4 md:grid-cols-2">
      <div>
        <h4 className="mb-2 font-medium">{t("reqMatch")}</h4>
        <table className="tbl w-full text-sm"><tbody>
          {d.eligibility.matches.map((m: any) => <tr key={m.key}><td>{m.key.replaceAll("_", " ")}</td><td className="text-ink-soft">{String(m.required)}</td><td><Tag tone={tone(m.status)}>{t(`m_${m.status}`)}</Tag></td></tr>)}
        </tbody></table>
        <h4 className="mb-2 mt-4 font-medium">{t("whyRank")}</h4>
        <ul className="space-y-1 text-sm text-ink-soft">{[...o.why, ...o.warnings].map((w: string, i: number) => <li key={i}>{w}</li>)}</ul>
      </div>
      <div>
        <h4 className="mb-2 font-medium">{t("costLines")}</h4>
        {d.landed_cost ? (
          <table className="tbl w-full text-sm"><tbody>
            {d.landed_cost.lines.map((l: any, i: number) => <tr key={i}><td>{l.component.replaceAll("_", " ")}</td><td>{l.original_amount ? `${l.original_amount} ${l.original_currency}` : "—"}</td><td><Tag tone={l.status === "confirmed" ? "good" : "warn"}>{t(`c_${l.status}`)}</Tag></td></tr>)}
            {d.landed_cost.missing_components.map((m: string) => <tr key={m}><td>{m.replaceAll("_", " ")}</td><td>—</td><td><Tag>{t("c_unavailable")}</Tag></td></tr>)}
          </tbody></table>
        ) : <Empty>—</Empty>}
        <h4 className="mb-2 mt-4 font-medium">{t("riskTitle")}</h4>
        <div className="mb-2 flex gap-2"><Tag tone={d.risk.verification_level === "unverified" ? "warn" : "good"}>{t(`v_${d.risk.verification_level}`)}</Tag><RiskTag level={d.risk.risk_level} /></div>
        <ul className="space-y-1 text-sm text-ink-soft">{d.risk.signals.map((s: any, i: number) => <li key={i}>{s.explanation}</li>)}</ul>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ contract */
function ContractStage({ r, onChange }: any) {
  const t = useT();
  const qc = useQueryClient();
  const c = useQuery({ queryKey: ["contract", r.id], queryFn: () => api(`/api/procurements/${r.id}/contract`).catch(() => null), enabled: !!r.selected_quotation_id });
  const reload = () => { qc.invalidateQueries({ queryKey: ["contract", r.id] }); onChange(); };
  const draft = useMutation({ mutationFn: () => api(`/api/procurements/${r.id}/contract`, { body: {} }), onSuccess: reload });
  const approve = useMutation({ mutationFn: () => api(`/api/contracts/${c.data.contract_id}/approve`, { method: "POST" }), onSuccess: reload });
  const upload = useMutation({
    mutationFn: ({ party, file }: { party: string; file: File }) => { const fd = new FormData(); fd.append("file", file); return api(`/api/contracts/${c.data.contract_id}/signatures/${party}`, { form: fd, method: "POST" }); },
    onSuccess: reload,
  });
  if (!r.selected_quotation_id) return <Empty>{t("selectFirst")}</Empty>;
  const latest = c.data?.versions?.[c.data.versions.length - 1];
  return (
    <div className="space-y-6">
      <Panel title={t("st_contract")} aside={<>
        {r.status === "contract_preparation" && <button className={latest ? "btn-plain" : "btn-main"} onClick={() => draft.mutate()} disabled={draft.isPending}>{latest ? t("contractRedo") : t("contractDraft")}</button>}
        {c.data?.status === "draft" && <button className="btn-main" onClick={() => window.confirm(t("approveContractConfirm")) && approve.mutate()}>{t("approveContract")}</button>}
      </>}>
        <Note tone="warn">{t("lawyerNote")}</Note>
        {latest && <pre className="mt-4 max-h-[560px] overflow-auto whitespace-pre-wrap rounded-md bg-mineral p-5 font-[inherit] text-[14px] leading-relaxed">{latest.content_md}</pre>}
        <ErrorText error={draft.error || approve.error} />
      </Panel>
      {c.data && c.data.status !== "draft" && (
        <Panel title={t("signatures")}>
          <p className="hint mb-4">{t("signHint")}</p>
          <div className="grid gap-4 md:grid-cols-2">
            {["buyer", "supplier"].map((party) => {
              const s = c.data.signatures.find((x: any) => x.party === party);
              return (
                <div key={party} className="rounded-lg border border-line p-4">
                  <div className="mb-3 flex items-center justify-between font-medium">{party === "buyer" ? t("buyerSide") : t("supplierSide")}
                    {s && <Tag tone={s.status === "verified" ? "good" : "warn"}>{t(s.status)}</Tag>}</div>
                  <label className="btn-plain cursor-pointer">{t("uploadPdf")}
                    <input type="file" accept="application/pdf" className="sr-only" onChange={(e) => e.target.files?.[0] && upload.mutate({ party, file: e.target.files[0] })} />
                  </label>
                </div>
              );
            })}
          </div>
          <ErrorText error={upload.error} />
        </Panel>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ payment */
function PaymentStage({ r, onChange }: any) {
  const t = useT();
  const qc = useQueryClient();
  const bd = useQuery({ queryKey: ["bd", r.id], queryFn: () => api(`/api/procurements/${r.id}/payment-breakdown`), enabled: !!r.selected_quotation_id });
  const pays = useQuery({ queryKey: ["pays", r.id], queryFn: () => api<any[]>(`/api/procurements/${r.id}/payments`) });
  const reload = () => { qc.invalidateQueries({ queryKey: ["pays", r.id] }); onChange(); };
  const pay = useMutation({ mutationFn: () => api(`/api/procurements/${r.id}/payments`, { method: "POST", headers: { "Idempotency-Key": `order-${r.id}` } }), onSuccess: reload });
  const proof = useMutation({ mutationFn: (file: File) => { const fd = new FormData(); fd.append("file", file); return api(`/api/payments/${current.payment_id}/proof`, { form: fd, method: "POST" }); }, onSuccess: reload });
  if (!r.selected_quotation_id) return <Empty>{t("selectFirst")}</Empty>;
  const current = (pays.data || [])[0];
  const breakdown = current?.breakdown || bd.data;
  return (
    <Panel title={t("payTitle")}>
      {breakdown && (
        <table className="tbl w-full max-w-xl"><tbody>
          {breakdown.rows.map((x: any) => <tr key={x.item}><td>{t(`r_${x.item}`)}</td><td className="text-right">{x.amount ? `${Number(x.amount).toLocaleString()} ${breakdown.currency}` : <span className="text-ink-faint">{t("notYet")}</span>}</td></tr>)}
          <tr><td className="font-semibold">{t("payable")}</td><td className="text-right text-[18px] font-bold">{Number(breakdown.estimated_payable).toLocaleString()} {breakdown.currency}</td></tr>
        </tbody></table>
      )}
      <div className="mt-5 space-y-3">
        {!current && r.status === "awaiting_payment" && <button className="btn-main" onClick={() => window.confirm(t("startPayConfirm")) && pay.mutate()} disabled={pay.isPending}>{t("startPay")}</button>}
        {!current && r.status !== "awaiting_payment" && <p className="hint">{t("payLater")}</p>}
        {current && current.status === "confirmed" && <Note tone="good">{t("payConfirmed")}</Note>}
        {current && current.status !== "confirmed" && (
          <>
            {current.instructions && <Note>{current.instructions}</Note>}
            {current.proof_uploaded ? <Note tone="good">{t("proofDone")}</Note> : (
              <label className="btn-plain cursor-pointer">{t("uploadProof")}
                <input type="file" accept="application/pdf,image/png,image/jpeg" className="sr-only" onChange={(e) => e.target.files?.[0] && proof.mutate(e.target.files[0])} />
              </label>
            )}
          </>
        )}
        <ErrorText error={pay.error || proof.error || bd.error} />
      </div>
    </Panel>
  );
}

/* ------------------------------------------------------------------ delivery */
function DeliveryStage({ r, onChange }: any) {
  const t = useT();
  const qc = useQueryClient();
  const lq = useQuery({ queryKey: ["lq", r.id], queryFn: () => api<any[]>(`/api/procurements/${r.id}/logistics-quotes`) });
  const sh = useQuery({ queryKey: ["sh", r.id], queryFn: () => api(`/api/procurements/${r.id}/shipment`), refetchInterval: 30_000 });
  const reload = () => { qc.invalidateQueries({ queryKey: ["lq", r.id] }); qc.invalidateQueries({ queryKey: ["sh", r.id] }); onChange(); };
  const [f, setF] = useState({ option: "supplier", mode: "air", transit_days: "", amount: "", currency: "USD", status: "confirmed" });
  const add = useMutation({
    mutationFn: () => api(`/api/procurements/${r.id}/logistics-quotes`, { body: { option: f.option, mode: f.mode, transit_days: f.transit_days ? Number(f.transit_days) : null,
      components: f.amount ? [{ component: "international_freight", amount: f.amount, currency: f.currency, status: f.status }] : [] } }), onSuccess: reload,
  });
  const select = useMutation({ mutationFn: (id: string) => api(`/api/logistics-quotes/${id}/select`, { method: "POST" }), onSuccess: reload });
  const [note, setNote] = useState("");
  const accept = useMutation({ mutationFn: (accepted: boolean) => api(`/api/procurements/${r.id}/delivery-confirmation`, { body: { accepted, note } }), onSuccess: onChange });
  const modes = ["air", "sea", "road", "rail", "multimodal", "courier"];
  return (
    <div className="space-y-6">
      {["delivered", "inspection"].includes(r.status) && (
        <Panel title={t("acceptTitle")} className="border-saffron">
          <textarea className="field min-h-[90px]" placeholder={t("inspectNotes")} value={note} onChange={(e) => setNote(e.target.value)} />
          <div className="mt-3 flex flex-wrap gap-2">
            <button className="btn-main" onClick={() => accept.mutate(true)}>{t("acceptBtn")}</button>
            <button className="btn-danger" onClick={() => accept.mutate(false)}>{t("rejectBtn")}</button>
          </div>
          <ErrorText error={accept.error} />
        </Panel>
      )}
      <Panel title={t("tracking")}>
        {!sh.data ? <Empty>{t("noShipment")}</Empty> : (
          <ol className="relative ml-2 space-y-4 border-l-2 border-tile pl-6">
            {sh.data.events.map((e: any, i: number) => (
              <li key={i} className="relative">
                <span className="absolute -left-[31px] top-1.5 h-3 w-3 rounded-full bg-tile" />
                <div className="font-medium">{e.status.replaceAll("_", " ")}</div>
                <div className="text-sm text-ink-soft">{new Date(e.at).toLocaleString()} {e.location} {e.note}</div>
              </li>
            ))}
            {sh.data.events.length === 0 && <li className="text-ink-soft">{sh.data.status}</li>}
          </ol>
        )}
      </Panel>
      <Panel title={t("deliveryOptions")}>
        <div className="space-y-2">
          {(lq.data || []).map((q) => (
            <div key={q.id} className={`flex flex-wrap items-center gap-x-5 gap-y-2 rounded-lg border p-3.5 ${q.selected ? "border-2 border-tile" : "border-line"}`}>
              <span className="font-medium">{q.option === "supplier" ? t("optSupplier") : t("optNetwork")}</span>
              <span>{t(q.mode)}</span>
              <span>{q.transit_days ?? "?"} {t("days").toLowerCase()}</span>
              <span className="font-semibold">{Object.entries(q.totals_by_currency).map(([c, v]) => `${v} ${c}`).join(" + ") || "—"}</span>
              {q.has_estimates && <Tag tone="warn">{t("c_estimated")}</Tag>}
              <span className="text-sm text-ink-soft">{t("insurance")}: {q.insurance.startsWith("confirmed") ? t("confirmedByProvider") : t("notConfirmedShort")}</span>
              {q.selected ? <Tag tone="good">{t("chosen")}</Tag> : <button className="btn-plain ml-auto" onClick={() => select.mutate(q.id)}>{t("chooseThis")}</button>}
            </div>
          ))}
        </div>
        <div className="mt-5"><Fold title={`+ ${t("addQuote")}`} defaultOpen={!(lq.data || []).length}>
          <div className="grid gap-3 md:grid-cols-6">
            <label className="block"><span className="field-label">&nbsp;</span>
              <select className="field" value={f.option} onChange={(e) => setF({ ...f, option: e.target.value })}><option value="supplier">{t("optSupplier")}</option><option value="procura_network">{t("optNetwork")}</option></select></label>
            <label className="block"><span className="field-label">{t("mode")}</span>
              <select className="field" value={f.mode} onChange={(e) => setF({ ...f, mode: e.target.value })}>{modes.map((m) => <option key={m} value={m}>{t(m)}</option>)}</select></label>
            <Field label={t("days")} value={f.transit_days} onChange={(v) => setF({ ...f, transit_days: v })} />
            <Field label={t("freight")} value={f.amount} onChange={(v) => setF({ ...f, amount: v })} />
            <Field label={t("currency")} value={f.currency} onChange={(v) => setF({ ...f, currency: v.toUpperCase().slice(0, 3) })} />
            <label className="block"><span className="field-label">{t("priceStatus")}</span>
              <select className="field" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}><option value="confirmed">{t("c_confirmed")}</option><option value="estimated">{t("c_estimated")}</option></select></label>
          </div>
          <button className="btn-plain mt-3" onClick={() => add.mutate()} disabled={add.isPending}>{t("addQuote")}</button>
        </Fold></div>
        <ErrorText error={add.error || select.error} />
      </Panel>
    </div>
  );
}

/* ------------------------------------------------------------------ history */
function History({ r }: any) {
  const t = useT();
  const a = useQuery({ queryKey: ["act", r.id], queryFn: () => api(`/api/procurements/${r.id}/activity`) });
  return (
    <div className="grid gap-6 pb-2 md:grid-cols-2">
      <div>
        <h3 className="mb-2 font-medium">{t("timeline")}</h3>
        <ol className="space-y-1.5 text-sm">{a.data?.timeline.map((e: any, i: number) => <li key={i}><span className="text-ink-faint">{new Date(e.at).toLocaleString()}</span> {t(`now_${e.to}`)}</li>)}</ol>
      </div>
      <div>
        <h3 className="mb-2 font-medium">{t("agentLog")}</h3>
        <ul className="space-y-1.5 text-sm">{a.data?.agent_actions.slice(0, 40).map((e: any, i: number) => (
          <li key={i} className="flex gap-2"><Tag tone={e.allowed ? "good" : "bad"}>{e.allowed ? t("done") : t("blocked")}</Tag><span>{e.action.replaceAll("_", " ")}<span className="block text-[13px] text-ink-soft">{e.reason}</span></span></li>
        ))}</ul>
      </div>
    </div>
  );
}
