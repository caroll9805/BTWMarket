"use client";

import * as React from "react";
import { useTheme } from "next-themes";
import { toast } from "sonner";
import {
  Activity,
  ArrowRight,
  Bell,
  Check,
  FileDown,
  Mic,
  Paperclip,
  Radar,
  Send,
  ShieldExclamationPoint,
  Sparkles,
  TrendingUp,
  TriangleExclamationPoint,
  Info,
} from "lucide-react";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Button, MagneticButton } from "@/components/ui/button";
import { Badge, Input, Kbd, Label, Skeleton, Switch, Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/primitives";
import { AnimatedNumber, FadeUp, Stagger } from "@/components/motion";
import { IndexAreaChart } from "@/components/charts/index-area-chart";
import { Sparkline } from "@/components/charts/sparkline";
import { RegionTileMap } from "@/components/charts/region-tile-map";
import { EmptyState } from "@/components/empty-state";
import { PRODUCTS, REGIONS, indexSeries } from "@/lib/demo-data";
import { cn, formatPct, formatUZS } from "@/lib/utils";

/* ───────────────────────── helpers ───────────────────────── */

function Section({
  id,
  eyebrow,
  title,
  lead,
  children,
}: {
  id: string;
  eyebrow: string;
  title: string;
  lead?: string;
  children: React.ReactNode;
}) {
  return (
    <section id={id} className="scroll-mt-20 border-t border-hairline py-16 sm:py-24">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <Stagger>
          <FadeUp>
            <div className="eyebrow">{eyebrow}</div>
          </FadeUp>
          <FadeUp>
            <h2 className="mt-3 font-display text-h2 text-fg sm:text-h1">{title}</h2>
          </FadeUp>
          {lead ? (
            <FadeUp>
              <p className="mt-3 max-w-2xl text-body text-muted">{lead}</p>
            </FadeUp>
          ) : null}
        </Stagger>
        <div className="mt-10">{children}</div>
      </div>
    </section>
  );
}

function hexToRgb(hex: string) {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
function luminance(hex: string) {
  const [r, g, b] = hexToRgb(hex).map((c) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(a: string, b: string) {
  const [l1, l2] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (l1 + 0.05) / (l2 + 0.05);
}

/* ───────────────────────── 1. Structure ───────────────────────── */

const TREE: [string, string, ("new" | "p1" | "p2" | "legacy")?][] = [
  ["ProcuraAI/", ""],
  ["├─ web/", "Next.js 15 · App Router · TypeScript · Tailwind v4", "new"],
  ["│  ├─ src/app/(marketing)/", "landing, pricing"],
  ["│  ├─ src/app/(auth)/", "sign-in, onboarding by role"],
  ["│  ├─ src/app/monitor/", "index · anomalies · region map · cases · reports", "p1"],
  ["│  ├─ src/app/buyer/ · supplier/ · admin/", "procurement cabinets", "p2"],
  ["│  ├─ src/app/styleguide/", "this page"],
  ["│  ├─ src/components/", "ui · charts · globe · motion · brand"],
  ["│  ├─ src/lib/api/", "type-safe client generated from OpenAPI"],
  ["│  └─ messages/", "uz.json (default) · ru.json · en.json"],
  ["├─ backend/", "FastAPI · SQLAlchemy · Pydantic (existing v0.3 procurement)"],
  ["│  └─ app/", ""],
  ["│     ├─ monitor/", "BTWMarket Monitor", "p1"],
  ["│     │  ├─ ingest/", "Playwright scrapers · robots.txt · rate limits · Celery beat"],
  ["│     │  ├─ matching/", "Latin↔Cyrillic translit · rapidfuzz · e5 embeddings + pgvector"],
  ["│     │  ├─ analytics/", "Laspeyres index · robust z (MAD) · IsolationForest · CUSUM · fake discounts"],
  ["│     │  ├─ alerts/", "LLM-written alerts → Telegram / email"],
  ["│     │  └─ api.py · models.py · seed.py", "routes · Timescale hypertables · offline demo data"],
  ["│     ├─ ai/", "one LLM provider interface: Ollama ↔ Groq/Gemini ↔ paid"],
  ["│     ├─ agents/ · domain/ · api/ · workers/", "existing procurement, negotiation, marketplace"],
  ["│     └─ tests/", "matching · index · anomaly logic"],
  ["├─ frontend/", "legacy Vite SPA, retired once web/ reaches parity", "legacy"],
  ["├─ infra/", "timescaledb + pgvector · ollama · searxng"],
  ["└─ docker-compose.yml", "one `docker compose up` on Windows 11"],
];

const TAG = {
  new: { label: "NEW", tone: "accent" as const },
  p1: { label: "Phase 1", tone: "success" as const },
  p2: { label: "Phase 2", tone: "neutral" as const },
  legacy: { label: "legacy", tone: "warning" as const },
};

export function StructureSection() {
  return (
    <Section
      id="structure"
      eyebrow="01 — Architecture"
      title="One data engine, three products"
      lead="The existing FastAPI procurement backend stays and gains a monitor module. The new Next.js app replaces the Vite frontend page by page."
    >
      <div className="grid gap-4">
        <Card strong>
          <CardBody className="overflow-x-auto p-0 sm:p-0">
            <pre className="min-w-[860px] p-5 font-mono text-[13px] leading-7 sm:p-6">
              {TREE.map(([path, note, tag]) => (
                <div key={path} className="flex items-center gap-4">
                  <span className="w-[360px] shrink-0 text-fg">{path}</span>
                  <span className="text-faint">{note}</span>
                  {tag ? (
                    <Badge tone={TAG[tag].tone} className="font-sans">
                      {TAG[tag].label}
                    </Badge>
                  ) : null}
                </div>
              ))}
            </pre>
          </CardBody>
        </Card>
        <div className="grid gap-4 md:grid-cols-3">
          {[
            { t: "Data Engine", d: "Collects prices, matches identical products across languages, stores history by date, region and seller.", icon: Activity },
            { t: "Procurement", d: "Plain-language requests, supplier search, offer comparison and an AI negotiator inside buyer limits.", icon: Sparkles },
            { t: "Monitor", d: "Price index, anomaly and coordinated-pricing detection and fake-discount checks for the Competition Committee.", icon: Radar },
          ].map(({ t, d, icon: Icon }) => (
            <Card key={t} interactive>
              <CardBody className="flex gap-4">
                <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-accent-soft text-accent-ink">
                  <Icon className="size-5" />
                </span>
                <div>
                  <div className="font-display text-body text-fg">{t}</div>
                  <p className="mt-1 text-ui text-muted">{d}</p>
                </div>
              </CardBody>
            </Card>
          ))}
        </div>
      </div>
    </Section>
  );
}

/* ───────────────────────── 2. Color ───────────────────────── */

const SWATCHES = {
  dark: {
    bg: "#070B14",
    tokens: [
      { name: "Background", v: "--bg", hex: "#070B14", role: "Page" },
      { name: "Elevated", v: "--bg-elevated", hex: "#0B1120", role: "Popovers, tooltips" },
      { name: "Foreground", v: "--fg", hex: "#E8EEF8", role: "Primary text", text: true },
      { name: "Muted", v: "--fg-muted", hex: "#9AA6BC", role: "Secondary text", text: true },
      { name: "Faint", v: "--fg-faint", hex: "#7C88A0", role: "Captions, axes", text: true },
    ],
    signal: [
      { name: "Accent · Cyan", v: "--accent", hex: "#22D3EE", role: "The one primary action" },
      { name: "Savings · Emerald", v: "--success", hex: "#34D399", role: "Money saved, price drops" },
      { name: "Warning · Amber", v: "--warning", hex: "#FBBF24", role: "Watch list, pending" },
      { name: "Critical · Red", v: "--critical", hex: "#F87171", role: "Anomalies, alerts" },
    ],
  },
  light: {
    bg: "#F5F7FB",
    tokens: [
      { name: "Background", v: "--bg", hex: "#F5F7FB", role: "Page" },
      { name: "Elevated", v: "--bg-elevated", hex: "#FFFFFF", role: "Popovers, tooltips" },
      { name: "Foreground", v: "--fg", hex: "#0B1220", role: "Primary text", text: true },
      { name: "Muted", v: "--fg-muted", hex: "#4A5568", role: "Secondary text", text: true },
      { name: "Faint", v: "--fg-faint", hex: "#6B7588", role: "Captions, axes", text: true },
    ],
    signal: [
      { name: "Accent · Cyan", v: "--accent-ink", hex: "#0E7490", role: "Links; buttons stay #22D3EE" },
      { name: "Savings · Emerald", v: "--success", hex: "#047857", role: "Money saved, price drops" },
      { name: "Warning · Amber", v: "--warning", hex: "#B45309", role: "Watch list, pending" },
      { name: "Critical · Red", v: "--critical", hex: "#C81E1E", role: "Anomalies, alerts" },
    ],
  },
};

function Swatch({ name, v, hex, role, bg }: { name: string; v: string; hex: string; role: string; bg: string }) {
  const ratio = contrast(hex, bg);
  const copy = () => {
    navigator.clipboard?.writeText(hex);
    toast.success(`${hex} nusxalandi`, { description: `var(${v})` });
  };
  return (
    <button onClick={copy} className="group text-left" aria-label={`${name} ${hex}, copy`}>
      <div
        className="relative h-24 rounded-2xl ring-1 ring-inset ring-[var(--hairline)] transition-transform duration-300 group-hover:-translate-y-1"
        style={{ background: `var(${v})` }}
      >
        <span className="num absolute bottom-2 right-2 rounded-md bg-black/40 px-1.5 py-0.5 text-[11px] text-white opacity-0 backdrop-blur transition-opacity group-hover:opacity-100">
          copy
        </span>
      </div>
      <div className="mt-2.5 text-ui font-medium text-fg">{name}</div>
      <div className="num flex items-center gap-2 text-caption text-faint">
        <span>{hex}</span>
        {ratio > 1.3 ? (
          <span className={cn(ratio >= 4.5 ? "text-success" : "text-warning")}>
            {ratio.toFixed(1)}:1 {ratio >= 4.5 ? "AA" : "large"}
          </span>
        ) : null}
      </div>
      <div className="text-caption text-faint">{role}</div>
    </button>
  );
}

export function ColorSection() {
  const { resolvedTheme } = useTheme();
  const [mounted, setMounted] = React.useState(false);
  React.useEffect(() => setMounted(true), []);
  const set = mounted && resolvedTheme === "light" ? SWATCHES.light : SWATCHES.dark;

  return (
    <Section
      id="color"
      eyebrow="02 — Color"
      title="Near-black navy, one electric accent"
      lead="Calm surfaces with one cyan accent per screen. Emerald, amber and red only carry meaning (saved, watch, critical), always with an icon or a word. Contrast ratios are measured against the page background. Click a swatch to copy it."
    >
      <div className="grid grid-cols-2 gap-5 sm:grid-cols-3 lg:grid-cols-5">
        {set.tokens.map((t) => (
          <Swatch key={t.v} {...t} bg={set.bg} />
        ))}
      </div>
      <div className="mt-8 grid grid-cols-2 gap-5 lg:grid-cols-4">
        {set.signal.map((t) => (
          <Swatch key={t.v} {...t} bg={set.bg} />
        ))}
      </div>
      <div className="mt-10 grid gap-4 md:grid-cols-2">
        <Card>
          <CardBody>
            <div className="eyebrow">Chart · categorical (validated for CVD)</div>
            <div className="mt-4 flex gap-2">
              {[1, 2, 3, 4, 5].map((i) => (
                <div key={i} className="flex-1">
                  <div className="h-10 rounded-lg" style={{ background: `var(--chart-${i})` }} />
                  <div className="num mt-1.5 text-center text-caption text-faint">{i}</div>
                </div>
              ))}
            </div>
            <p className="mt-3 text-caption text-faint">
              Assigned in fixed order and never cycled. Light and dark sets are tuned separately.
            </p>
          </CardBody>
        </Card>
        <Card>
          <CardBody>
            <div className="eyebrow">Map · diverging (vs national median)</div>
            <div className="mt-4 flex gap-1">
              {["--div-neg-2", "--div-neg-1", "--div-mid", "--div-pos-1", "--div-pos-2", "--div-pos-3"].map((v) => (
                <div key={v} className="h-10 flex-1 rounded-md ring-1 ring-inset ring-[var(--hairline)]" style={{ background: `var(${v})` }} />
              ))}
            </div>
            <div className="mt-1.5 flex justify-between text-caption text-faint">
              <span>cheaper</span>
              <span>neutral grey midpoint</span>
              <span>pricier</span>
            </div>
          </CardBody>
        </Card>
      </div>
    </Section>
  );
}

/* ───────────────────────── 3. Type ───────────────────────── */

const SCALE = [
  { token: "display", px: 56, font: "font-display", sample: "Narxlar nazoratda" },
  { token: "h1", px: 40, font: "font-display", sample: "Цены под контролем" },
  { token: "h2", px: 28, font: "font-display", sample: "Taklifni solishtiring" },
  { token: "h3", px: 20, font: "font-display", sample: "Oʻrtacha narx indeksi" },
  { token: "body", px: 16, font: "font-sans", sample: "Doʻkon egasi xarid soʻrovini 60 soniyadan kamroq vaqtda yaratadi." },
  { token: "ui", px: 14, font: "font-sans", sample: "Поставщик ответил на запрос · 2 мин назад" },
];

export function TypeSection() {
  return (
    <Section
      id="type"
      eyebrow="03 — Typography"
      title="Unbounded for display, Inter for everything else"
      lead="Both fonts cover Uzbek Latin (oʻ, gʻ) and Cyrillic. Prices always use tabular numerals so columns line up."
    >
      <div className="grid gap-4 lg:grid-cols-[1.5fr_1fr]">
        <Card>
          <CardBody className="divide-y divide-[var(--hairline)] p-0 sm:p-0">
            {SCALE.map((s) => (
              <div key={s.token} className="flex flex-col gap-1 px-5 py-5 sm:flex-row sm:items-baseline sm:gap-6 sm:px-6">
                <div className="num w-28 shrink-0 text-caption text-faint">
                  {s.token} · {s.px}
                </div>
                <div
                  className={cn(s.font, "min-w-0 text-fg", s.font === "font-display" && "tracking-[-0.025em]")}
                  style={{ fontSize: `clamp(${Math.max(14, s.px * 0.6) / 16}rem, ${s.px / 13}vw, ${s.px / 16}rem)`, lineHeight: 1.15 }}
                >
                  {s.sample}
                </div>
              </div>
            ))}
          </CardBody>
        </Card>
        <div className="grid gap-4">
          <Card>
            <CardBody>
              <div className="eyebrow">Tabular numerals</div>
              <div className="mt-4 space-y-1.5 font-sans text-h3">
                {[365_000, 92_500, 1_112_000, 54_000].map((n) => (
                  <div key={n} className="num flex justify-between text-fg">
                    <span className="text-ui text-muted">soʻm</span>
                    <span>{formatUZS(n)}</span>
                  </div>
                ))}
              </div>
            </CardBody>
          </Card>
          <Card>
            <CardBody>
              <div className="eyebrow">Glyph coverage</div>
              <p className="mt-3 font-display text-h3 leading-snug text-fg">
                Oʻzbekiston · Gʻalla · Ўзбекистон · Ғалла · Ҳ қ ў ғ
              </p>
              <p className="mt-2 text-ui text-muted">Un oliy nav 50 kg = Мука в/с 50кг = Flour premium 50 kg</p>
            </CardBody>
          </Card>
        </div>
      </div>
    </Section>
  );
}

/* ───────────────────────── 4. Surfaces ───────────────────────── */

export function SurfacesSection() {
  return (
    <Section
      id="surfaces"
      eyebrow="04 — Surfaces"
      title="Layered glass on a bento grid"
      lead="Each layer adds blur, a hairline border (8–13% white) and a soft inner glow. Move your cursor over a card: a spotlight follows it and the border lights up. Interactive cards lift on a spring."
    >
      <div className="grid auto-rows-[minmax(150px,auto)] grid-cols-1 gap-4 md:grid-cols-4">
        <Card interactive className="md:col-span-2 md:row-span-2">
          <CardHeader>
            <CardTitle>Tejalgan mablagʻ · bu oy</CardTitle>
            <Badge tone="success">
              <TrendingUp /> +18,2%
            </Badge>
          </CardHeader>
          <CardBody>
            <div className="font-display text-[2.75rem] leading-none tracking-[-0.03em] text-success sm:text-display">
              <AnimatedNumber value={84_620_000} />
            </div>
            <div className="mt-1 text-ui text-muted">soʻm · 23 ta buyurtma</div>
            <div className="mt-6">
              <IndexAreaChart data={indexSeries(60, 21).map((p) => ({ ...p, value: p.value - 2 }))} height={150} />
            </div>
          </CardBody>
        </Card>
        <Card interactive className="md:col-span-2">
          <CardBody className="flex h-full items-center justify-between gap-4">
            <div>
              <div className="eyebrow">Layer 1 · glass</div>
              <div className="mt-2 font-display text-h3 text-fg">Default card surface</div>
              <p className="mt-1 text-ui text-muted">blur 20px · hairline 8% · inner glow</p>
            </div>
            <div className="relative h-20 w-28 shrink-0">
              <div className="glass absolute left-0 top-0 h-14 w-20 rounded-xl" />
              <div className="glass-strong absolute bottom-0 right-0 h-14 w-20 rounded-xl" />
            </div>
          </CardBody>
        </Card>
        <Card interactive strong>
          <CardBody>
            <div className="eyebrow">Layer 2 · strong</div>
            <p className="mt-2 text-ui text-muted">Popovers, dialogs, the command palette.</p>
          </CardBody>
        </Card>
        <Card interactive>
          <CardBody>
            <div className="eyebrow">Sunken</div>
            <div className="mt-3 h-10 rounded-xl border border-hairline bg-sunken" />
            <p className="mt-2 text-caption text-faint">Inputs and wells</p>
          </CardBody>
        </Card>
      </div>
    </Section>
  );
}

/* ───────────────────────── 5. Components ───────────────────────── */

function AIRequestInput() {
  const [value, setValue] = React.useState("");
  const [parsed, setParsed] = React.useState(false);
  const suggestions = ["Un oliy nav 50 kg, 200 qop, Samarqandga", "Цемент М400, 40 тонн до пятницы", "LED panels 60×60, 1 000 pcs, CE"];

  return (
    <Card strong className="md:col-span-2">
      <CardBody>
        <div className="eyebrow">AI request input · primary flow</div>
        <form
          className="mt-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (!value.trim()) return;
            setParsed(true);
          }}
        >
          <div className="rounded-2xl border border-hairline-strong bg-sunken p-2 transition-shadow focus-within:border-accent focus-within:ring-4 focus-within:ring-[var(--accent-soft)]">
            <textarea
              value={value}
              onChange={(e) => {
                setValue(e.target.value);
                setParsed(false);
              }}
              rows={2}
              placeholder="Nima kerak? Oʻz soʻzlaringiz bilan yozing…"
              aria-label="Describe what you need"
              className="w-full resize-none bg-transparent px-3 py-2 text-body text-fg outline-none placeholder:text-faint"
            />
            <div className="flex items-center gap-1 px-1">
              <Button type="button" variant="ghost" size="icon" aria-label="Attach file">
                <Paperclip />
              </Button>
              <Button type="button" variant="ghost" size="icon" aria-label="Voice input">
                <Mic />
              </Button>
              <span className="ml-auto hidden text-caption text-faint sm:inline">
                <Kbd>Enter</Kbd> yuborish
              </span>
              <Button type="submit" variant="primary" size="sm" className="ml-2" disabled={!value.trim()}>
                <Send /> Tahlil qilish
              </Button>
            </div>
          </div>
        </form>
        <div className="mt-3 flex flex-wrap gap-2">
          {suggestions.map((s) => (
            <button
              key={s}
              onClick={() => {
                setValue(s);
                setParsed(false);
              }}
              className="rounded-full border border-hairline px-3 py-1 text-caption text-muted transition-colors hover:border-hairline-strong hover:text-fg"
            >
              {s}
            </button>
          ))}
        </div>
        {parsed ? (
          <div className="mt-4 grid grid-cols-2 gap-2 rounded-xl border border-hairline bg-sunken p-3 text-ui sm:grid-cols-4">
            {/* TODO(phase-2): replace with the LLM structured-spec endpoint */}
            {[
              ["Mahsulot", "Un, oliy nav"],
              ["Miqdor", "200 × 50 kg"],
              ["Manzil", "Samarqand"],
              ["Muddat", "7 kun"],
            ].map(([k, v]) => (
              <div key={k}>
                <div className="text-caption text-faint">{k}</div>
                <div className="font-medium text-fg">{v}</div>
              </div>
            ))}
          </div>
        ) : null}
      </CardBody>
    </Card>
  );
}

export function ComponentsSection() {
  const [loading, setLoading] = React.useState(false);
  const [auto, setAuto] = React.useState(true);
  return (
    <Section
      id="components"
      eyebrow="05 — Components"
      title="Controls"
      lead="Each screen has at most one primary (cyan, magnetic) button. Everything else is secondary or ghost. All controls work by keyboard and show a visible focus ring."
    >
      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardBody>
            <div className="eyebrow">Buttons</div>
            <div className="mt-5 flex flex-wrap items-center gap-3">
              <MagneticButton>
                Taklif yuborish <ArrowRight />
              </MagneticButton>
              <Button>Ikkilamchi</Button>
              <Button variant="ghost">Ghost</Button>
              <Button variant="danger">Rad etish</Button>
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <Button size="sm">Small</Button>
              <Button size="lg">Large</Button>
              <Button
                loading={loading}
                onClick={() => {
                  setLoading(true);
                  setTimeout(() => setLoading(false), 1600);
                }}
              >
                {loading ? "Yuklanmoqda…" : "Loading state"}
              </Button>
              <Button disabled>Disabled</Button>
            </div>
          </CardBody>
        </Card>
        <Card>
          <CardBody>
            <div className="eyebrow">Badges · status always has an icon</div>
            <div className="mt-5 flex flex-wrap gap-2">
              <Badge tone="success">
                <Check /> Tejaldi 12%
              </Badge>
              <Badge tone="warning">
                <Info /> Kuzatuvda
              </Badge>
              <Badge tone="critical">
                <TriangleExclamationPoint /> Anomaliya
              </Badge>
              <Badge tone="accent">
                <Sparkles /> AI tavsiya
              </Badge>
              <Badge>Qoralama</Badge>
            </div>
            <div className="mt-6 flex items-center justify-between gap-4">
              <div>
                <div className="text-ui font-medium text-fg">AI agent avtomatik savdolashsin</div>
                <div className="text-caption text-faint">Faqat siz bergan chegarada. Yakuniy bitim — siz tasdiqlaysiz.</div>
              </div>
              <Switch checked={auto} onCheckedChange={setAuto} aria-label="Auto-negotiate" />
            </div>
          </CardBody>
        </Card>
        <Card>
          <CardBody>
            <div className="eyebrow">Fields</div>
            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              <div>
                <Label htmlFor="sg-price">Maksimal narx, soʻm</Label>
                <Input id="sg-price" inputMode="numeric" defaultValue="355 000" className="num" />
              </div>
              <div>
                <Label htmlFor="sg-qty">Miqdor</Label>
                <Input id="sg-qty" placeholder="masalan, 200 qop" />
              </div>
            </div>
          </CardBody>
        </Card>
        <Card>
          <CardBody>
            <div className="eyebrow">Segmented tabs</div>
            <Tabs defaultValue="7d" className="mt-5">
              <TabsList>
                <TabsTrigger value="7d">7 kun</TabsTrigger>
                <TabsTrigger value="30d">30 kun</TabsTrigger>
                <TabsTrigger value="90d">90 kun</TabsTrigger>
              </TabsList>
              {["7d", "30d", "90d"].map((t) => (
                <TabsContent key={t} value={t} className="mt-3 text-ui text-muted">
                  Davr: <span className="num text-fg">{t}</span>. The chart and the index recalculate for this window.
                </TabsContent>
              ))}
            </Tabs>
          </CardBody>
        </Card>
        <AIRequestInput />
      </div>
    </Section>
  );
}

/* ───────────────────────── 6. Data ───────────────────────── */

const STATUS = {
  ok: { tone: "success" as const, label: "Normal", icon: Check, spark: "var(--chart-1)" },
  watch: { tone: "warning" as const, label: "Kuzatuv", icon: Info, spark: "var(--warning)" },
  alert: { tone: "critical" as const, label: "Anomaliya", icon: TriangleExclamationPoint, spark: "var(--critical)" },
};

export function DataSection() {
  const series = React.useMemo(() => indexSeries(), []);
  const [loading, setLoading] = React.useState(true);
  React.useEffect(() => {
    const t = setTimeout(() => setLoading(false), 1100);
    return () => clearTimeout(t);
  }, []);
  const last = series[series.length - 1].value;
  const weekAgo = series[series.length - 8].value;

  return (
    <Section
      id="data"
      eyebrow="06 — Data visualization"
      title="Charts that a regulator can read in five seconds"
      lead="Thin 2px lines with gradient fills, a crosshair tooltip and a dashed base line. Sparklines in tables. A regional price-gap tile map of all 14 regions."
    >
      <div className="grid gap-4 lg:grid-cols-3">
        {[
          { label: "Asosiy tovarlar indeksi", value: last, fmt: (n: number) => n.toFixed(2), delta: ((last - weekAgo) / weekAgo) * 100, tone: "critical" as const },
          { label: "Ochiq ishlar", value: 17, fmt: (n: number) => Math.round(n).toString(), delta: 4, tone: "warning" as const, abs: true },
          { label: "Kuzatilayotgan sotuvchilar", value: 3412, fmt: (n: number) => Math.round(n).toLocaleString("ru-RU").replace(/ /g, " "), delta: 2.1, tone: "neutral" as const },
        ].map((k) => (
          <Card key={k.label} interactive>
            <CardBody>
              <div className="text-ui text-muted">{k.label}</div>
              <div className="mt-2 flex items-end justify-between gap-3">
                <div className="font-display text-h1 tracking-[-0.03em] text-fg">
                  <AnimatedNumber value={k.value} format={k.fmt} />
                </div>
                <Badge tone={k.tone}>
                  <TrendingUp />
                  {k.abs ? `+${k.delta}` : formatPct(k.delta)} 7k
                </Badge>
              </div>
            </CardBody>
          </Card>
        ))}

        <Card className="lg:col-span-2">
          <CardHeader>
            <div>
              <CardTitle>Laspeyres narx indeksi · 10 asosiy tovar</CardTitle>
              <div className="num mt-1 text-caption text-faint">Baza = 100 · 1-sentabr 2026</div>
            </div>
            <Badge tone="critical">
              <TriangleExclamationPoint /> Keskin oʻsish
            </Badge>
          </CardHeader>
          <CardBody>{loading ? <Skeleton className="h-[240px] w-full" /> : <IndexAreaChart data={series} />}</CardBody>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Hududlar boʻyicha farq · un 50 kg</CardTitle>
          </CardHeader>
          <CardBody>
            <RegionTileMap regions={REGIONS} />
          </CardBody>
        </Card>

        <Card className="lg:col-span-3">
          <CardHeader>
            <CardTitle>Asosiy tovarlar</CardTitle>
            <Button variant="ghost" size="sm">
              <FileDown /> Excel
            </Button>
          </CardHeader>
          <CardBody className="overflow-x-auto px-0 sm:px-0">
            <table className="w-full min-w-[640px] text-ui">
              <thead>
                <tr className="text-left text-caption text-faint">
                  <th className="px-5 py-2 font-medium sm:px-6">Mahsulot</th>
                  <th className="px-3 py-2 text-right font-medium">Oʻrtacha narx</th>
                  <th className="px-3 py-2 text-right font-medium">7 kun</th>
                  <th className="px-3 py-2 font-medium">24 kun</th>
                  <th className="px-3 py-2 text-right font-medium">Sotuvchilar</th>
                  <th className="px-5 py-2 font-medium sm:px-6">Holat</th>
                </tr>
              </thead>
              <tbody>
                {PRODUCTS.map((p) => {
                  const s = STATUS[p.status];
                  const Icon = s.icon;
                  return (
                    <tr key={p.id} className="border-t border-hairline transition-colors hover:bg-sunken">
                      <td className="px-5 py-3 sm:px-6">
                        <div className="font-medium text-fg">
                          {p.name} <span className="text-faint">{p.unit}</span>
                        </div>
                        <div className="text-caption text-faint">{p.nameRu}</div>
                      </td>
                      <td className="num px-3 py-3 text-right text-fg">{formatUZS(p.price)}</td>
                      <td
                        className={cn(
                          "num px-3 py-3 text-right font-medium",
                          p.change7d > 10 ? "text-critical" : p.change7d > 3 ? "text-warning" : p.change7d < 0 ? "text-success" : "text-muted",
                        )}
                      >
                        {formatPct(p.change7d)}
                      </td>
                      <td className="px-3 py-3">
                        <Sparkline data={p.spark} tone={s.spark} label={`${p.name} trend`} />
                      </td>
                      <td className="num px-3 py-3 text-right text-muted">{p.sellers}</td>
                      <td className="px-5 py-3 sm:px-6">
                        <Badge tone={s.tone}>
                          <Icon /> {s.label}
                        </Badge>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </CardBody>
        </Card>
      </div>
    </Section>
  );
}

/* ───────────────────────── 7. Feedback ───────────────────────── */

export function FeedbackSection() {
  return (
    <Section
      id="feedback"
      eyebrow="07 — Feedback"
      title="Alerts, toasts, loading and empty states"
      lead="Alerts are written by the LLM in plain language, then backed by the numbers that triggered them, so a specialist can trust them and act."
    >
      <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
        <Card strong className="overflow-hidden">
          <div aria-hidden className="absolute inset-y-0 left-0 w-1 bg-critical" />
          <CardBody className="pl-6 sm:pl-7">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="critical">
                <ShieldExclamationPoint /> Kritik
              </Badge>
              <Badge>Kelishilgan narx belgisi</Badge>
              <span className="ml-auto text-caption text-faint">12 daqiqa oldin · #MON-0417</span>
            </div>
            <p className="mt-4 font-display text-h3 leading-snug text-fg">
              Samarqandda un (oliy nav, 50 kg) 3 kun ichida 25% qimmatladi. 4 sotuvchi narxni bir vaqtda oshirdi.
            </p>
            <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ["Oʻzgarish", "+24,6%"],
                ["Robust z", "5,8σ"],
                ["CUSUM", "1-dek 14:00"],
                ["Mavsumiy baza", "+2,1%"],
              ].map(([k, v]) => (
                <div key={k} className="rounded-xl border border-hairline bg-sunken px-3 py-2.5">
                  <div className="text-caption text-faint">{k}</div>
                  <div className="num mt-0.5 font-medium text-fg">{v}</div>
                </div>
              ))}
            </div>
            <div className="mt-5 flex flex-wrap gap-2">
              <Button variant="primary" size="sm">
                Ishni ochish <ArrowRight />
              </Button>
              <Button size="sm">
                <FileDown /> PDF
              </Button>
              <Button variant="ghost" size="sm">
                Yolgʻon signal
              </Button>
            </div>
          </CardBody>
        </Card>

        <div className="grid gap-4">
          <Card>
            <CardBody>
              <div className="eyebrow">Toasts</div>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button size="sm" onClick={() => toast.success("Taklif qabul qilindi", { description: "Yetkazib beruvchiga xabar yuborildi" })}>
                  <Check /> Success
                </Button>
                <Button size="sm" onClick={() => toast.warning("Narx 8% oshdi", { description: "Kungaboqar yogʻi 5 l · Toshkent" })}>
                  <Bell /> Warning
                </Button>
                <Button
                  size="sm"
                  onClick={() =>
                    toast.error("Anomaliya aniqlandi", { description: "Un 50 kg · Samarqand · +24,6%", action: { label: "Ochish", onClick: () => {} } })
                  }
                >
                  <TriangleExclamationPoint /> Critical
                </Button>
              </div>
            </CardBody>
          </Card>
          <Card>
            <CardBody>
              <div className="eyebrow">Skeleton</div>
              <div className="mt-4 flex items-center gap-3">
                <Skeleton className="size-10 rounded-xl" />
                <div className="flex-1 space-y-2">
                  <Skeleton className="h-3 w-3/4" />
                  <Skeleton className="h-3 w-1/2" />
                </div>
                <Skeleton className="h-7 w-20 rounded-full" />
              </div>
            </CardBody>
          </Card>
        </div>

        <Card className="lg:col-span-2">
          <EmptyState
            title="Hozircha faol soʻrovlar yoʻq"
            description="Nima kerakligini oddiy soʻzlar bilan yozing. Biz yetkazib beruvchilarni topamiz va takliflarni solishtiramiz."
            action={
              <MagneticButton>
                <Sparkles /> Birinchi soʻrov
              </MagneticButton>
            }
          />
        </Card>
      </div>
    </Section>
  );
}

/* ───────────────────────── 8. Motion ───────────────────────── */

export function MotionSection() {
  const rules = [
    ["Enter", "Staggered fade-up, 60ms apart, 550ms, expo-out, 4px blur → 0"],
    ["Hover", "Spring lift −4px (stiffness 320, damping 24) and a cursor spotlight"],
    ["Primary", "Magnetic pull of 28% toward the cursor, spring back on leave"],
    ["Numbers", "Count up on first view, 1.2s; tabular figures so widths never jump"],
    ["Pages", "Cross-fade + 8px rise, under 300ms"],
    ["Reduced", "prefers-reduced-motion: no sway, no pulses, no counters. Final state only."],
  ];
  return (
    <Section id="motion" eyebrow="08 — Motion" title="Quick, springy, never in the way">
      <Card>
        <CardBody className="grid gap-x-10 gap-y-5 sm:grid-cols-2 lg:grid-cols-3">
          {rules.map(([k, v]) => (
            <div key={k}>
              <div className="font-display text-body text-fg">{k}</div>
              <div className="mt-1 text-ui text-muted">{v}</div>
            </div>
          ))}
        </CardBody>
      </Card>
    </Section>
  );
}
