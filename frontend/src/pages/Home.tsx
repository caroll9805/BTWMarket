import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { api, CLOSED, NEEDS_BUYER } from "../lib/api";
import { useT } from "../lib/i18n";
import { ErrorText, OrderRoute } from "../components/ui";
import { Recommendations } from "../components/market";

const EXAMPLES = [
  "1000 ta daftar kerak: 48 varaq, katak, yaltiroq muqova, metall spiral. Toshkentga 10 kun ichida.",
  "Нужно 5000 стеклянных флаконов для духов, 50 мл, прозрачные, с логотипом, доставка в Ташкент за 20 дней",
  "2000 dona oq paxta futbolka, 180 gramm, logotip bilan, Samarqandga 25 kun ichida",
];

export default function Home() {
  const t = useT();
  const nav = useNavigate();
  const [text, setText] = useState("");
  const list = useQuery({ queryKey: ["procurements"], queryFn: () => api<any[]>("/api/procurements") });
  const create = useMutation({ mutationFn: () => api("/api/procurements", { body: { text } }), onSuccess: (r: any) => nav(`/p/${r.id}`) });
  const rows = list.data || [];
  const needs = rows.filter((r) => NEEDS_BUYER.has(r.status));
  const going = rows.filter((r) => !NEEDS_BUYER.has(r.status) && !CLOSED.has(r.status));
  const closed = rows.filter((r) => CLOSED.has(r.status));

  return (
    <div className="space-y-14">
      <section className="girih overflow-hidden rounded-[22px] px-6 py-10 text-white md:px-12 md:py-14">
        <div className="grid gap-10 lg:grid-cols-[1.5fr_1fr] lg:items-end">
          <div>
            <h1 className="max-w-2xl text-[32px] font-bold leading-[1.12] tracking-[-0.025em] md:text-[46px]">{t("heroTitle")}</h1>
            <p className="mt-4 max-w-xl text-[16px] leading-relaxed text-white/75">{t("heroSub")}</p>
            <div className="mt-8">
              <textarea
                aria-label={t("askTitle")}
                className="hero-input min-h-[130px] resize-y"
                placeholder={t("askPlaceholder")}
                value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && text.trim()) create.mutate(); }}
              />
              <div className="mt-4 flex flex-wrap items-center justify-between gap-4">
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
                  <span className="text-white/60">{t("tryExample")}</span>
                  {EXAMPLES.map((ex, i) => (
                    <button key={i} type="button" className="text-white/90 underline decoration-white/30 underline-offset-4 hover:decoration-saffron" onClick={() => setText(ex)}>
                      {ex.split(/[:,]/)[0]}
                    </button>
                  ))}
                </div>
                <button className="btn bg-saffron px-6 py-3 font-semibold text-ink hover:bg-[#EDB848]" disabled={!text.trim() || create.isPending} onClick={() => create.mutate()}>
                  {create.isPending ? t("analysing") : t("startOrder")}
                </button>
              </div>
              <div className="mt-3"><ErrorText error={create.error} /></div>
            </div>
          </div>
          <ol className="hidden space-y-4 border-l border-white/15 pl-6 text-[15px] text-white/80 lg:block">
            {["how1", "how2", "how3", "how4"].map((k, i) => (
              <li key={k} className="relative">
                <span className={`absolute -left-[31px] top-1.5 h-2.5 w-2.5 rounded-full ${i === 2 ? "bg-saffron" : "bg-white/50"}`} />
                {t(k)}
              </li>
            ))}
          </ol>
        </div>
      </section>

      {needs.length > 0 && <OrderGroup title={t("needsYou")} rows={needs} highlight />}

      <Recommendations />

      {(going.length > 0 || closed.length > 0) && (
        <section className="space-y-8">
          <h2 className="text-[24px] font-bold">{t("myOrders")}</h2>
          <OrderGroup title={t("inProgress")} rows={going} />
          <OrderGroup title={t("finished")} rows={closed} />
        </section>
      )}
      <ErrorText error={list.error} />
    </div>
  );
}

function OrderGroup({ title, rows, highlight }: { title: string; rows: any[]; highlight?: boolean }) {
  const t = useT();
  if (!rows.length) return null;
  return (
    <div>
      <h3 className="mb-3 flex items-center gap-2 font-semibold">
        {highlight && <span className="h-2.5 w-2.5 rounded-full bg-saffron" />}
        {title} <span className="font-normal text-ink-faint">{rows.length}</span>
      </h3>
      <ul className="sheet divide-y divide-line overflow-hidden">
        {rows.map((r) => (
          <li key={r.id}>
            <Link to={`/p/${r.id}`} className="grid gap-3 px-5 py-4 transition-colors hover:bg-mineral/60 md:grid-cols-[1fr_340px] md:items-center md:gap-10">
              <div className="min-w-0">
                <div className="truncate font-medium">{r.title || "—"}</div>
                <div className={`mt-0.5 text-sm ${highlight ? "text-saffron-ink" : "text-ink-soft"}`}>{t(`now_${r.status}`)}</div>
              </div>
              <OrderRoute status={r.status} size="sm" />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
