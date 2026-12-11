"use client";

import * as React from "react";
import Link from "next/link";
import { FileSpreadsheet, FileText, LineChart } from "lucide-react";
import { toast } from "sonner";
import { Card, CardBody } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/primitives";
import { PageHeader, Select } from "@/components/monitor/ui";
import { download } from "@/lib/api/client";
import { useI18n } from "@/lib/i18n";
import { REGION_CODES, regionName } from "@/lib/regions";

export default function ReportsPage() {
  const { m, locale } = useI18n();
  const [openOnly, setOpenOnly] = React.useState(false);
  const [region, setRegion] = React.useState("UZ");
  const [busy, setBusy] = React.useState<string | null>(null);

  async function get(key: string, path: string, name: string) {
    setBusy(key);
    try {
      await download(path, name);
    } catch {
      toast.error(m.common.error);
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <PageHeader title={m.reports.title} lead={m.reports.lead} />
      <div className="grid gap-4 md:grid-cols-3">
        <Card interactive>
          <CardBody className="flex h-full flex-col">
            <FileSpreadsheet className="size-6 text-success" aria-hidden />
            <h2 className="mt-4 font-display text-h3 text-fg">{m.reports.casesXlsx}</h2>
            <p className="mt-1.5 text-ui text-muted">{m.reports.casesXlsxD}</p>
            <label className="mt-5 flex items-center justify-between gap-3 text-ui text-muted">
              {m.reports.openOnly}
              <Switch checked={openOnly} onCheckedChange={setOpenOnly} />
            </label>
            <Button
              variant="primary"
              className="mt-auto w-full"
              style={{ marginTop: 24 }}
              loading={busy === "cases"}
              onClick={() => get("cases", `/api/monitor/reports/cases.xlsx?lang=${locale}${openOnly ? "&status=open&status=investigating" : ""}`, "cases.xlsx")}
            >
              {m.reports.download}
            </Button>
          </CardBody>
        </Card>
        <Card interactive>
          <CardBody className="flex h-full flex-col">
            <LineChart className="size-6 text-accent-ink" aria-hidden />
            <h2 className="mt-4 font-display text-h3 text-fg">{m.reports.indexXlsx}</h2>
            <p className="mt-1.5 text-ui text-muted">{m.reports.indexXlsxD}</p>
            <Select label={m.common.region} value={region} onChange={(e) => setRegion(e.target.value)} className="mt-5 w-full">
              <option value="UZ">{m.common.national}</option>
              {REGION_CODES.map((c) => (
                <option key={c} value={c}>
                  {regionName(c, locale)}
                </option>
              ))}
            </Select>
            <Button className="mt-6 w-full" loading={busy === "index"} onClick={() => get("index", `/api/monitor/reports/index.xlsx?lang=${locale}&region=${region}`, "index.xlsx")}>
              {m.reports.download}
            </Button>
          </CardBody>
        </Card>
        <Card interactive>
          <CardBody className="flex h-full flex-col">
            <FileText className="size-6 text-critical" aria-hidden />
            <h2 className="mt-4 font-display text-h3 text-fg">{m.reports.casePdf}</h2>
            <p className="mt-1.5 text-ui text-muted">{m.reports.casePdfD}</p>
            <Button asChild className="mt-auto w-full" style={{ marginTop: 24 }}>
              <Link href="/monitor/cases">{m.nav.cases}</Link>
            </Button>
          </CardBody>
        </Card>
      </div>
    </>
  );
}
