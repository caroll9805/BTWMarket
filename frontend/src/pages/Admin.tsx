import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Empty, ErrorText, Panel, RiskTag, Tag } from "../components/ui";

type Tab = "overview" | "suppliers" | "payments" | "shipments" | "plans" | "rules" | "agents" | "audit";

export default function Admin() {
  const [tab, setTab] = useState<Tab>("overview");
  const perms = useQuery({ queryKey: ["perms"], queryFn: () => api<string[]>("/api/admin/me/permissions") });
  const can = (p: string) => perms.data?.includes("*") || perms.data?.includes(p);
  const tabs: [Tab, string, string][] = [
    ["overview", "Overview", "audit.view"], ["suppliers", "Supplier verification", "suppliers.view"], ["payments", "Payments", "payments.view"],
    ["shipments", "Shipments", "shipments.update"], ["plans", "Plans", "*"], ["rules", "Commission & FX", "commissions.manage"],
    ["agents", "Agent review", "agents.review"], ["audit", "Audit log", "audit.view"],
  ];
  return (
    <div className="space-y-4">
      <h1 className="text-[26px] font-bold">BTWMarket administration</h1>
      <div className="flex gap-1 overflow-x-auto border-b border-line">
        {tabs.filter(([, , p]) => can(p)).map(([k, label]) => (
          <button key={k} onClick={() => setTab(k)} className={`whitespace-nowrap border-b-2 px-3 py-2 text-sm ${tab === k ? "border-lapis font-medium" : "border-transparent text-ink-soft"}`}>{label}</button>
        ))}
      </div>
      {tab === "overview" && <Overview />}
      {tab === "suppliers" && <Suppliers />}
      {tab === "payments" && <Payments />}
      {tab === "shipments" && <Shipments />}
      {tab === "plans" && <Plans />}
      {tab === "rules" && <Rules />}
      {tab === "agents" && <Agents />}
      {tab === "audit" && <Audit />}
    </div>
  );
}

function Overview() {
  const integ = useQuery({ queryKey: ["integ"], queryFn: () => api("/api/admin/integrations") });
  const stats = useQuery({ queryKey: ["stats"], queryFn: () => api("/api/admin/stats").catch(() => null) });
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Panel title="Integrations">
        <table className="w-full"><tbody className="divide-y divide-line">
          {integ.data && Object.entries(integ.data).map(([k, v]: any) => (
            <tr key={k}><td className="td font-medium">{k}</td><td className="td">{v.provider || v.name}</td>
              <td className="td"><Tag tone={v.operational || v.configured ? "good" : "warn"}>{v.operational ? "operational" : v.configured ? "configured" : "not configured"}</Tag></td>
              <td className="td text-xs text-ink-soft">{v.detail || v.model}</td></tr>
          ))}
        </tbody></table>
      </Panel>
      <Panel title="Platform">
        {stats.data ? (
          <div className="space-y-2 text-sm">
            <div>Organizations: <b>{stats.data.organizations}</b> · Suppliers: <b>{stats.data.suppliers}</b></div>
            <div>Recognized commission: {Object.entries(stats.data.recognized_commission).map(([c, v]) => `${v} ${c}`).join(", ") || "—"}</div>
            <ul className="mt-2">{Object.entries(stats.data.requests_by_status).map(([s, n]: any) => <li key={s}>{s}: {n}</li>)}</ul>
          </div>
        ) : <Empty>No access.</Empty>}
      </Panel>
    </div>
  );
}

function Suppliers() {
  const qc = useQueryClient();
  const s = useQuery({ queryKey: ["asup"], queryFn: () => api<any[]>("/api/admin/suppliers") });
  const [edit, setEdit] = useState<any>(null);
  const save = useMutation({ mutationFn: () => api(`/api/admin/suppliers/${edit.id}/verification`, { body: edit.form }), onSuccess: () => { setEdit(null); qc.invalidateQueries({ queryKey: ["asup"] }); } });
  return (
    <Panel title="Suppliers">
      <table className="w-full"><thead><tr><th className="th">Supplier</th><th className="th">Level</th><th className="th">Risk</th><th className="th" /></tr></thead>
        <tbody className="divide-y divide-line">{s.data?.map((x) => (
          <tr key={x.id}><td className="td"><b>{x.name}</b><div className="text-xs text-ink-soft">{x.country} · {x.website}</div></td>
            <td className="td"><Tag>{x.assessment.verification_level}</Tag></td><td className="td"><RiskTag level={x.assessment.risk_level} /></td>
            <td className="td"><button className="btn-ghost" onClick={() => setEdit({ id: x.id, form: { note: "", sanctions_screened: false, sanctions_hit: false } })}>Record evidence</button></td></tr>
        ))}</tbody></table>
      {edit && (
        <div className="mt-4 grid gap-3 rounded-lg border border-line p-3 md:grid-cols-3">
          {["registration_number", "registration_verified_source", "address", "note"].map((k) => (
            <div key={k}><label className="label">{k.replaceAll("_", " ")}</label><input className="input" value={edit.form[k] || ""} onChange={(e) => setEdit({ ...edit, form: { ...edit.form, [k]: e.target.value } })} /></div>
          ))}
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={edit.form.sanctions_screened} onChange={(e) => setEdit({ ...edit, form: { ...edit.form, sanctions_screened: e.target.checked } })} /> Sanctions screened</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={edit.form.sanctions_hit} onChange={(e) => setEdit({ ...edit, form: { ...edit.form, sanctions_hit: e.target.checked } })} /> Potential match</label>
          <div className="md:col-span-3"><button className="btn-primary" onClick={() => save.mutate()}>Save verification</button></div>
          <ErrorText error={save.error} />
        </div>
      )}
    </Panel>
  );
}

function Payments() {
  const qc = useQueryClient();
  const p = useQuery({ queryKey: ["apay"], queryFn: () => api<any[]>("/api/admin/payments") });
  const confirmPay = useMutation({
    mutationFn: (x: any) => { const ref = prompt("Bank reference from the statement"); if (!ref) throw new Error("Cancelled"); return api(`/api/admin/payments/${x.id}/confirm`, { body: { bank_reference: ref, amount_received: x.amount } }); },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["apay"] }),
  });
  return (
    <Panel title="Payments">
      <table className="w-full"><tbody className="divide-y divide-line">{p.data?.map((x) => (
        <tr key={x.id}><td className="td">{x.amount} {x.currency}</td><td className="td">{x.provider}</td><td className="td"><Tag>{x.status}</Tag></td>
          <td className="td">{x.status !== "confirmed" && <button className="btn-ghost" onClick={() => confirm(`Confirm receipt of ${x.amount} ${x.currency}? Only after checking the bank statement.`) && confirmPay.mutate(x)}>Confirm received</button>}</td></tr>
      ))}</tbody></table>
      <ErrorText error={confirmPay.error} />
    </Panel>
  );
}

const SHIP_STATES = ["pickup_confirmed", "export_departed", "in_transit", "customs_processing", "arrived", "out_for_delivery", "delivered", "exception"];

function Shipments() {
  const qc = useQueryClient();
  const s = useQuery({ queryKey: ["ash"], queryFn: () => api<any[]>("/api/admin/shipments") });
  const ev = useMutation({ mutationFn: ({ id, status }: any) => api(`/api/admin/shipments/${id}/events`, { body: { status } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["ash"] }) });
  return (
    <Panel title="Shipments">
      <table className="w-full"><tbody className="divide-y divide-line">{s.data?.map((x) => (
        <tr key={x.id}><td className="td text-xs">{x.request_id}</td><td className="td"><Tag>{x.status}</Tag></td>
          <td className="td"><select className="input" defaultValue="" onChange={(e) => e.target.value && ev.mutate({ id: x.id, status: e.target.value })}><option value="">Add event…</option>{SHIP_STATES.map((st) => <option key={st}>{st}</option>)}</select></td></tr>
      ))}</tbody></table>
      <ErrorText error={ev.error} />
    </Panel>
  );
}

function Plans() {
  const p = useQuery({ queryKey: ["plans"], queryFn: () => api<any[]>("/api/plans") });
  const [json, setJson] = useState("");
  const save = useMutation({ mutationFn: () => api("/api/admin/plans", { method: "PUT", body: JSON.parse(json) }) });
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Panel title="Plans">
        <div className="space-y-3">{p.data?.map((x) => (
          <div key={x.code} className="rounded-lg border border-line p-3 text-sm"><div className="flex justify-between"><b>{x.name}</b><span>{x.price_monthly} {x.currency}/mo</span></div>
            <pre className="mt-2 text-xs text-ink-soft">{JSON.stringify(x.features, null, 1)}</pre>
            <button className="btn-ghost mt-2" onClick={() => setJson(JSON.stringify({ ...x, price_monthly: x.price_monthly, price_yearly: x.price_yearly }, null, 2))}>Edit</button></div>
        ))}</div>
      </Panel>
      <Panel title="Edit plan (JSON)" aside={<button className="btn-primary" onClick={() => save.mutate()}>Save</button>}>
        <textarea className="input min-h-[360px] font-mono text-xs" value={json} onChange={(e) => setJson(e.target.value)} />
        <ErrorText error={save.error} />
      </Panel>
    </div>
  );
}

function Rules() {
  const qc = useQueryClient();
  const r = useQuery({ queryKey: ["rules"], queryFn: () => api<any[]>("/api/admin/commission-rules") });
  const fx = useQuery({ queryKey: ["fx"], queryFn: () => api<any[]>("/api/admin/exchange-rates") });
  const refresh = useMutation({ mutationFn: () => api("/api/admin/exchange-rates/refresh", { method: "POST" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["fx"] }) });
  const [f, setF] = useState({ base: "USD", quote: "UZS", rate: "" });
  const add = useMutation({ mutationFn: () => api("/api/admin/exchange-rates", { body: f }), onSuccess: () => qc.invalidateQueries({ queryKey: ["fx"] }) });
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Panel title="Commission rules">
        <table className="w-full"><tbody className="divide-y divide-line">{r.data?.map((x) => <tr key={x.id}><td className="td">{x.percent}%</td><td className="td">plan: {x.plan_code || "any"}</td><td className="td">cap: {x.max_fee || "—"}</td></tr>)}</tbody></table>
      </Panel>
      <Panel title="Exchange rates" aside={<button className="btn-ghost" onClick={() => refresh.mutate()}>Refresh from CBU</button>}>
        <div className="mb-3 flex gap-2"><input className="input" value={f.base} onChange={(e) => setF({ ...f, base: e.target.value.toUpperCase() })} /><input className="input" value={f.quote} onChange={(e) => setF({ ...f, quote: e.target.value.toUpperCase() })} /><input className="input" placeholder="rate" value={f.rate} onChange={(e) => setF({ ...f, rate: e.target.value })} /><button className="btn-primary" onClick={() => add.mutate()}>Add</button></div>
        <table className="w-full"><tbody className="divide-y divide-line">{fx.data?.slice(0, 20).map((x, i) => <tr key={i}><td className="td">{x.base}/{x.quote}</td><td className="td">{x.rate}</td><td className="td text-xs text-ink-soft">{x.source} · {new Date(x.as_of).toLocaleDateString()}</td></tr>)}</tbody></table>
        <ErrorText error={refresh.error || add.error} />
      </Panel>
    </div>
  );
}

function Agents() {
  const [denied, setDenied] = useState(true);
  const a = useQuery({ queryKey: ["aact", denied], queryFn: () => api<any[]>(`/api/admin/agent-actions?denied_only=${denied}`) });
  return (
    <Panel title="Agent actions" aside={<label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={denied} onChange={(e) => setDenied(e.target.checked)} /> Blocked only</label>}>
      <table className="w-full"><tbody className="divide-y divide-line">{a.data?.map((x, i) => <tr key={i}><td className="td text-xs">{new Date(x.at).toLocaleString()}</td><td className="td">{x.agent}</td><td className="td">{x.action}</td><td className="td"><Tag tone={x.allowed ? "good" : "bad"}>{x.allowed ? "allowed" : "blocked"}</Tag></td><td className="td text-xs text-ink-soft">{x.reason}</td></tr>)}</tbody></table>
    </Panel>
  );
}

function Audit() {
  const a = useQuery({ queryKey: ["audit"], queryFn: () => api<any[]>("/api/admin/audit") });
  return (
    <Panel title="Audit log">
      <table className="w-full"><tbody className="divide-y divide-line">{a.data?.map((x, i) => <tr key={i}><td className="td text-xs">{new Date(x.at).toLocaleString()}</td><td className="td">{x.actor_type}</td><td className="td">{x.action}</td><td className="td text-xs text-ink-soft">{x.object}</td></tr>)}</tbody></table>
    </Panel>
  );
}
