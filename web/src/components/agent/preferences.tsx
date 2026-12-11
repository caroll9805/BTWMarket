"use client";

import * as React from "react";
import { Brain, Star, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label, Skeleton, Switch } from "@/components/ui/primitives";
import { useMemory, usePreferences } from "@/lib/api/agent";
import { ApiError } from "@/lib/api/client";
import { useAgentT } from "@/lib/i18n/agent";
import { useAppT } from "@/lib/i18n/app";
import { cn } from "@/lib/utils";

type Form = { countries: string; deposit: string; preferred: string[]; channels: Record<string, boolean>; quality: string };

/** Buyer settings for the agent: standing limits, preferred suppliers, channels, quality notes, and its memory. */
export function AgentSettings() {
  const { g } = useAgentT();
  const { a } = useAppT();
  const mem = useMemory();
  const prefs = usePreferences();
  const [f, setF] = React.useState<Form>({ countries: "", deposit: "", preferred: [], channels: { web: true, telegram: true, email: false }, quality: "" });
  React.useEffect(() => {
    const p = mem.data?.preferences;
    if (!p) return;
    setF({
      countries: (p.default_limits?.allowed_countries ?? []).join(", "),
      deposit: p.default_limits?.max_deposit_percent != null ? String(Number(p.default_limits.max_deposit_percent)) : "",
      preferred: p.preferred_suppliers ?? [],
      channels: { web: true, telegram: true, email: false, ...(p.channels ?? {}) },
      quality: p.quality_notes ?? "",
    });
  }, [mem.data?.preferences]);

  const save = (e: React.FormEvent) => {
    e.preventDefault();
    const p = mem.data?.preferences;
    prefs.save.mutate(
      {
        default_limits: {
          allowed_countries: f.countries.split(/[\s,;]+/).map((x) => x.trim().toUpperCase()).filter((x) => /^[A-Z]{2}$/.test(x)),
          max_deposit_percent: f.deposit.trim() === "" ? null : Number(f.deposit),
          currency: p?.default_limits?.currency ?? "UZS",
        },
        preferred_suppliers: f.preferred,
        channels: f.channels,
        quality_notes: f.quality.trim(),
        forgotten: p?.forgotten ?? [],
      },
      {
        onSuccess: () => toast.success(g.p2.saved),
        onError: (er) => toast.error(er instanceof ApiError && er.status === 403 ? g.p2.onlyApprovers : er.message),
      },
    );
  };

  if (mem.isLoading) return <Skeleton className="h-96 rounded-[var(--radius-card)] lg:col-span-2" />;
  const suppliers = mem.data?.suppliers ?? [];
  const usual = mem.data?.usual ?? [];
  const toggle = (id: string) => setF({ ...f, preferred: f.preferred.includes(id) ? f.preferred.filter((x) => x !== id) : [...f.preferred, id] });

  return (
    <>
      <Card className="lg:col-span-2">
        <CardHeader>
          <CardTitle>{g.p2.prefsTitle}</CardTitle>
        </CardHeader>
        <CardBody>
          <p className="text-caption text-faint">{g.p2.prefsLead}</p>
          <form onSubmit={save} className="mt-4 grid gap-5 lg:grid-cols-2">
            <div className="space-y-4">
              <div>
                <Label htmlFor="ag-c">{g.p2.countries}</Label>
                <Input id="ag-c" placeholder="UZ, KZ" value={f.countries} onChange={(e) => setF({ ...f, countries: e.target.value })} />
                <p className="mt-1 text-caption text-faint">{g.p2.countriesHint}</p>
              </div>
              <div>
                <Label htmlFor="ag-d">{g.p2.maxDeposit}</Label>
                <Input id="ag-d" className="num" inputMode="decimal" value={f.deposit} onChange={(e) => setF({ ...f, deposit: e.target.value.replace(/[^\d.]/g, "") })} />
              </div>
              <div>
                <Label htmlFor="ag-q">{g.p2.quality}</Label>
                <textarea
                  id="ag-q"
                  rows={3}
                  maxLength={500}
                  value={f.quality}
                  placeholder={g.p2.qualityHint}
                  onChange={(e) => setF({ ...f, quality: e.target.value })}
                  className="w-full resize-none rounded-[var(--radius-control)] border border-hairline bg-sunken px-3.5 py-2 text-ui text-fg placeholder:text-faint focus-visible:border-accent focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-[var(--accent-soft)]"
                />
              </div>
            </div>
            <div className="space-y-4">
              <fieldset>
                <legend className="mb-1.5 text-ui font-medium text-fg">{g.p2.channels}</legend>
                <div className="space-y-2">
                  {(["web", "telegram", "email"] as const).map((c) => (
                    <label key={c} className="flex items-center justify-between gap-4 rounded-xl border border-hairline bg-sunken px-3.5 py-2.5 text-ui text-fg">
                      {g.channels[c === "web" ? "platform" : c] ?? c}
                      <Switch checked={!!f.channels[c]} disabled={c === "web"} onCheckedChange={(v) => setF({ ...f, channels: { ...f.channels, [c]: v } })} />
                    </label>
                  ))}
                </div>
              </fieldset>
              <fieldset>
                <legend className="text-ui font-medium text-fg">{g.p2.preferred}</legend>
                <p className="mb-2 text-caption text-faint">{g.p2.preferredLead}</p>
                {suppliers.length ? (
                  <div className="flex flex-wrap gap-1.5">
                    {suppliers.map((s) => {
                      const on = f.preferred.includes(s.id);
                      return (
                        <button
                          key={s.id}
                          type="button"
                          aria-pressed={on}
                          onClick={() => toggle(s.id)}
                          className={cn(
                            "inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-caption transition-colors",
                            on ? "border-[color-mix(in_oklab,var(--accent)_45%,transparent)] bg-accent-soft text-fg" : "border-hairline text-muted hover:border-hairline-strong hover:text-fg",
                          )}
                        >
                          <Star className={cn("size-3.5", on ? "fill-current text-accent-ink" : "")} aria-hidden />
                          {s.name}
                          {s.country ? <span className="text-faint">{s.country}</span> : null}
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <p className="text-caption text-faint">{g.p2.noSuppliers}</p>
                )}
              </fieldset>
            </div>
            <div className="lg:col-span-2">
              <Button type="submit" variant="primary" loading={prefs.save.isPending}>
                {g.p2.save}
              </Button>
            </div>
          </form>
        </CardBody>
      </Card>

      <Card className="lg:col-span-2">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Brain className="size-4 text-accent-ink" aria-hidden />
            {g.p2.remembers}
          </CardTitle>
        </CardHeader>
        <CardBody>
          {usual.length ? (
            <ul className="divide-y divide-[var(--hairline)]">
              {usual.map((u) => (
                <li key={u.key} className="flex items-center gap-3 py-2.5">
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-ui text-fg first-letter:uppercase">{u.product}</div>
                    <div className="num text-caption text-faint">
                      {u.last_quantity} {a.units[u.unit] ?? u.unit}
                      {u.last_supplier ? ` · ${u.last_supplier}` : ""}
                      {u.orders ? ` · ${g.p2.orders(u.orders)}` : ""}
                      {u.interval_days ? ` · ${g.p2.every(u.interval_days)}` : ""}
                    </div>
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label={`${g.p2.forget}: ${u.product}`}
                    loading={prefs.forget.isPending && prefs.forget.variables === u.key}
                    onClick={() => prefs.forget.mutate(u.key, { onError: (e) => toast.error(e.message) })}
                  >
                    <Trash2 /> <span className="hidden sm:inline">{g.p2.forget}</span>
                  </Button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-ui text-faint">{g.p2.remembersEmpty}</p>
          )}
        </CardBody>
      </Card>
    </>
  );
}
