"use client";

import * as React from "react";
import { FileDown } from "lucide-react";
import { toast } from "sonner";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Skeleton, Tabs, TabsList, TabsTrigger } from "@/components/ui/primitives";
import { EmptyState } from "@/components/empty-state";
import { CaseRow, ErrorState, PageHeader, SearchInput, Select } from "@/components/monitor/ui";
import { useCases, type CaseFilters } from "@/lib/api/hooks";
import { download, type Schemas } from "@/lib/api/client";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

type Status = Schemas["CaseOut"]["status"];
type Sev = Schemas["CaseOut"]["severity"];
type Kind = Schemas["CaseOut"]["kind"];
const STATUS_TABS: Record<string, Status[] | undefined> = {
  active: ["open", "investigating"],
  investigating: ["investigating"],
  closed: ["closed", "false_positive"],
  all: undefined,
};
const SEVS: Sev[] = ["critical", "warning", "info"];
const KINDS: Kind[] = ["coordinated", "price_spike", "seller_outlier", "fake_discount", "regional_gap"];

export default function CasesPage() {
  const { m, locale } = useI18n();
  const [tab, setTab] = React.useState("active");
  const [sev, setSev] = React.useState<Sev[]>([]);
  const [kind, setKind] = React.useState<Kind | "">("");
  const [q, setQ] = React.useState("");
  const [debounced, setDebounced] = React.useState("");
  React.useEffect(() => {
    const t = setTimeout(() => setDebounced(q.trim()), 250);
    return () => clearTimeout(t);
  }, [q]);

  const filters: CaseFilters = { status: STATUS_TABS[tab], severity: sev.length ? sev : undefined, kind: kind ? [kind] : undefined, q: debounced };
  const cases = useCases(filters);

  async function exportXlsx() {
    try {
      const status = STATUS_TABS[tab]?.map((s) => `&status=${s}`).join("") ?? "";
      await download(`/api/monitor/reports/cases.xlsx?lang=${locale}${status}`, "cases.xlsx");
    } catch {
      toast.error(m.common.error);
    }
  }

  const tabLabel = { active: m.cases.status.open, investigating: m.cases.status.investigating, closed: m.cases.status.closed, all: m.common.all };

  return (
    <>
      <PageHeader
        title={m.cases.title}
        lead={m.cases.lead}
        actions={
          <Button onClick={exportXlsx}>
            <FileDown /> Excel
          </Button>
        }
      />
      <div className="mb-5 flex flex-col gap-3 lg:flex-row lg:items-center">
        <Tabs value={tab} onValueChange={setTab}>
          <TabsList className="max-w-full overflow-x-auto [scrollbar-width:none]">
            {Object.keys(STATUS_TABS).map((k) => (
              <TabsTrigger key={k} value={k}>
                {tabLabel[k as keyof typeof tabLabel]}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label={m.monitor.status}>
          {SEVS.map((s) => {
            const on = sev.includes(s);
            return (
              <button
                key={s}
                type="button"
                aria-pressed={on}
                onClick={() => setSev((cur) => (on ? cur.filter((x) => x !== s) : [...cur, s]))}
                className={cn(
                  "inline-flex h-9 items-center gap-1.5 rounded-full border px-3 text-ui transition-colors",
                  on ? "border-transparent bg-[var(--surface-2)] text-fg ring-1 ring-inset ring-[var(--hairline-strong)]" : "border-hairline text-muted hover:text-fg",
                )}
              >
                <span className="size-2 rounded-full" style={{ background: s === "info" ? "var(--accent-ink)" : `var(--${s})` }} aria-hidden />
                {m.cases.severity[s]}
              </button>
            );
          })}
        </div>
        <div className="flex flex-1 flex-col gap-2 sm:flex-row lg:justify-end">
          <Select label={m.cases.kind.price_spike} value={kind} onChange={(e) => setKind(e.target.value as Kind | "")} className="sm:w-56">
            <option value="">{m.common.all}</option>
            {KINDS.map((k) => (
              <option key={k} value={k}>
                {m.cases.kind[k]}
              </option>
            ))}
          </Select>
          <div className="sm:w-64">
            <SearchInput value={q} onChange={setQ} placeholder={m.common.search} />
          </div>
        </div>
      </div>

      {cases.isError ? (
        <ErrorState onRetry={() => cases.refetch()} />
      ) : cases.isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-32 w-full rounded-2xl" />
          ))}
        </div>
      ) : cases.data && cases.data.length ? (
        <div className={cn("space-y-3 transition-opacity", cases.isFetching && "opacity-70")}>
          {cases.data.map((c) => (
            <CaseRow key={c.id} c={c} />
          ))}
        </div>
      ) : (
        <Card>
          <EmptyState title={m.cases.empty} description={m.cases.emptyLead} />
        </Card>
      )}
    </>
  );
}
