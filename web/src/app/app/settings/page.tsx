"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, CreditCard, Send } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input, Label, Skeleton } from "@/components/ui/primitives";
import { PageHeader, Select } from "@/components/monitor/ui";
import { useOrg, useSaveOrg, useTelegramLink } from "@/lib/api/procurement";
import { AgentSettings } from "@/components/agent/preferences";
import { useOpsT } from "@/lib/i18n/ops";

export default function SettingsPage() {
  const { a, o } = useOpsT();
  const org = useOrg();
  const save = useSaveOrg();
  const tg = useTelegramLink();
  const [f, setF] = React.useState<{ name: string; tax_id: string; default_currency: string }>({ name: "", tax_id: "", default_currency: "UZS" });
  React.useEffect(() => {
    if (org.data) setF({ name: org.data.name, tax_id: org.data.tax_id ?? "", default_currency: org.data.default_currency });
  }, [org.data]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    try {
      await save.mutateAsync({ name: f.name, tax_id: f.tax_id || null, default_currency: f.default_currency as "UZS", country: org.data?.country ?? "UZ" });
      toast.success(a.req.saved);
    } catch {
      toast.error(a.common.error);
    }
  }

  return (
    <>
      <PageHeader title={a.settings.title} />
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>{a.settings.company}</CardTitle>
          </CardHeader>
          <CardBody>
            {org.data ? (
              <form onSubmit={submit} className="space-y-4">
                <div>
                  <Label htmlFor="n">{a.register.company}</Label>
                  <Input id="n" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <Label htmlFor="t">{a.onboarding.taxId}</Label>
                    <Input id="t" className="num" value={f.tax_id} onChange={(e) => setF({ ...f, tax_id: e.target.value })} />
                  </div>
                  <div>
                    <Label htmlFor="c">{a.onboarding.currency}</Label>
                    <Select id="c" label={a.onboarding.currency} value={f.default_currency} onChange={(e) => setF({ ...f, default_currency: e.target.value })} className="w-full">
                      {["UZS", "USD", "EUR"].map((c) => (
                        <option key={c}>{c}</option>
                      ))}
                    </Select>
                  </div>
                </div>
                <Button type="submit" variant="primary" loading={save.isPending}>
                  {a.common.save}
                </Button>
              </form>
            ) : (
              <Skeleton className="h-48 w-full" />
            )}
          </CardBody>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>{a.settings.telegram}</CardTitle>
          </CardHeader>
          <CardBody>
            <p className="text-ui text-muted">{a.onboarding.telegramLead}</p>
            {tg.data ? (
              tg.data.configured && tg.data.url ? (
                <div className="mt-4 space-y-2">
                  <Button asChild>
                    <a href={tg.data.url} target="_blank" rel="noreferrer">
                      <Send /> {a.onboarding.telegramButton}
                    </a>
                  </Button>
                  <div className="text-caption text-faint">
                    {a.onboarding.telegramCode} <code className="num rounded bg-sunken px-1.5 py-0.5 text-fg">/start {tg.data.code}</code>
                  </div>
                </div>
              ) : (
                <p className="mt-4 rounded-xl bg-sunken px-3 py-2 text-ui text-muted">{a.onboarding.telegramOff}</p>
              )
            ) : (
              <Button className="mt-4" onClick={() => tg.mutate()} loading={tg.isPending}>
                <Send /> {a.onboarding.telegramTitle}
              </Button>
            )}
            <Link href="/app/billing" className="mt-6 flex items-center gap-3 rounded-xl border border-hairline px-3 py-3 text-ui text-fg transition-colors hover:border-hairline-strong hover:bg-sunken">
              <CreditCard className="size-4 text-accent-ink" aria-hidden /> {o.billing.title}
              <ArrowRight className="ml-auto size-4 text-faint" aria-hidden />
            </Link>
          </CardBody>
        </Card>
        <AgentSettings />
      </div>
    </>
  );
}
