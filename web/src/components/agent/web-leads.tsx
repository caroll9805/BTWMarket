"use client";

import * as React from "react";
import { Check, ExternalLink, Globe2, Mail, Phone } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useAgentT } from "@/lib/i18n/agent";
import { cn } from "@/lib/utils";
import type { WebLead } from "./deal-model";

const SHOWN = 4;

function host(url: string | null) {
  try {
    return url ? new URL(url).hostname.replace(/^www\./, "") : "";
  } catch {
    return url ?? "";
  }
}

/** Manufacturers and dealers the agent found on the open web. The agent never contacts them on its own: the buyer
 *  picks one and the agent sends a quote request by email, in the company's language; the reply joins the deal. */
export function WebLeads({
  leads,
  onAsk,
  busyId,
  disabled,
  className,
}: {
  leads: WebLead[];
  onAsk?: (lead: WebLead) => void;
  busyId?: string | null;
  disabled?: boolean;
  className?: string;
}) {
  const { g } = useAgentT();
  const [all, setAll] = React.useState(false);
  if (!leads.length) return null;
  const shown = all ? leads : leads.slice(0, SHOWN);

  return (
    <section className={cn("glass rounded-[var(--radius-card)] p-4 sm:p-5", className)} aria-labelledby="web-leads-title">
      <h2 id="web-leads-title" className="flex items-center gap-2 font-display text-h3 text-fg">
        <Globe2 className="size-4 text-accent-ink" aria-hidden />
        {g.leads.title}
        <span className="num rounded-full bg-sunken px-2 py-0.5 text-caption font-normal text-muted">{leads.length}</span>
      </h2>
      <p className="mt-1 text-caption text-faint">{g.leads.lead}</p>

      <ul className="mt-3 flex flex-col gap-2">
        {shown.map((l) => {
          const kind = l.type === "manufacturer" ? g.leads.manufacturer : l.type === "distributor" ? g.leads.distributor : g.leads.unknown;
          return (
            <li key={l.supplier_id} className="rounded-xl border border-hairline bg-[var(--surface-1)] px-3 py-2.5">
              <div className="flex items-start gap-2.5">
                <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg bg-sunken text-[10px] font-semibold tracking-wide text-muted" aria-hidden>
                  {l.country ?? "··"}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                    <h3 className="min-w-0 truncate text-ui font-medium text-fg">{l.name}</h3>
                    <span className="shrink-0 rounded-full bg-sunken px-2 py-0.5 text-[11px] text-muted">{kind}</span>
                  </div>
                  {l.why ? <p className="mt-0.5 text-caption text-muted first-letter:uppercase">{l.why}</p> : null}
                  <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-caption text-faint">
                    {l.website ? (
                      <a
                        href={l.website}
                        target="_blank"
                        rel="noopener noreferrer nofollow"
                        className="inline-flex min-w-0 items-center gap-1 text-accent-ink hover:underline"
                        aria-label={`${g.leads.site}: ${host(l.website)}`}
                      >
                        <span className="truncate">{host(l.website)}</span>
                        <ExternalLink className="size-3 shrink-0" aria-hidden />
                      </a>
                    ) : null}
                    {l.phone ? (
                      <a href={`tel:${l.phone}`} className="num inline-flex items-center gap-1 hover:text-fg">
                        <Phone className="size-3" aria-hidden />
                        {l.phone}
                      </a>
                    ) : null}
                    {l.email ? (
                      <span className="inline-flex min-w-0 items-center gap-1">
                        <Mail className="size-3 shrink-0" aria-hidden />
                        <span className="truncate">{l.email}</span>
                      </span>
                    ) : null}
                  </div>
                </div>
              </div>
              {onAsk ? (
                <div className="mt-2 flex justify-end">
                  {l.contacted ? (
                    <span className="inline-flex items-center gap-1 text-caption text-success">
                      <Check className="size-3.5" aria-hidden /> {g.leads.asked}
                    </span>
                  ) : l.email ? (
                    <Button size="sm" variant="secondary" disabled={disabled} loading={busyId === l.supplier_id} onClick={() => onAsk(l)}>
                      <Mail /> {g.leads.ask}
                    </Button>
                  ) : (
                    <span className="text-caption text-faint">{g.leads.noEmail}</span>
                  )}
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
      {leads.length > SHOWN ? (
        <button type="button" onClick={() => setAll(!all)} className="mt-2 w-full rounded-lg py-1.5 text-caption text-muted transition-colors hover:bg-sunken hover:text-fg">
          {all ? g.leads.less : g.leads.more(leads.length - SHOWN)}
        </button>
      ) : null}
    </section>
  );
}
