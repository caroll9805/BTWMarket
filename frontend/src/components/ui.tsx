import { ReactNode, useState } from "react";
import { ApiError, CLOSED, NEEDS_BUYER, STAGE_OF, STAGES, Stage } from "../lib/api";
import { useT } from "../lib/i18n";

/* Brand mark: the world (globe with one meridian) and your goods leaving it. */
export function Mark({ size = 28, inverted = false, knockout = "#FFFFFF" }: { size?: number; inverted?: boolean; knockout?: string }) {
  const fg = inverted ? "#FFFFFF" : "#1B3A6B";
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
      <circle cx="13" cy="18" r="10" fill="none" stroke={fg} strokeWidth="2.6" />
      <ellipse cx="13" cy="18" rx="4.2" ry="10" fill="none" stroke={fg} strokeWidth="2" />
      <rect x="19.5" y="2.5" width="10" height="10" rx="1.6" fill="#E3A72F" stroke={knockout} strokeWidth="2.4" />
    </svg>
  );
}

export function Logo({ size = 28, knockout = "#FFFFFF" }: { size?: number; knockout?: string }) {
  return (
    <span className="inline-flex items-center gap-2.5" aria-label="BTWMarket">
      <Mark size={size} knockout={knockout} />
      <span className="text-[19px] leading-none tracking-[-0.02em] text-ink">
        <span className="font-extrabold">BTW</span>
        <span className="font-medium">Market</span>
      </span>
    </span>
  );
}

/* The signature element: an order as a route from request to your door. */
export function OrderRoute({ status, size = "lg", active, onPick }: { status: string; size?: "sm" | "lg"; active?: Stage; onPick?: (s: Stage) => void }) {
  const t = useT();
  const current = STAGE_OF[status] ?? "request";
  const ci = STAGES.indexOf(current);
  const done = status === "completed";
  const needs = NEEDS_BUYER.has(status);
  const stopped = status === "cancelled";
  const big = size === "lg";
  return (
    <ol className={`flex w-full items-start ${big ? "gap-0" : "gap-0"}`} aria-label="progress">
      {STAGES.map((s, i) => {
        const isDone = done || i < ci;
        const isCur = !done && i === ci;
        const lineDone = done || i < ci;
        const dot = big ? "h-4 w-4" : "h-2.5 w-2.5";
        const node = (
          <span className="relative flex items-center justify-center">
            <span
              className={`${dot} block rounded-full border-2 ${
                stopped ? "border-ink-faint bg-white"
                : isDone ? "border-tile bg-tile"
                : isCur ? (needs ? "border-saffron bg-saffron" : "border-lapis bg-white")
                : "border-line bg-white"}`}
            />
            {isCur && !needs && !stopped && big && <span className="absolute h-1.5 w-1.5 rounded-full bg-lapis" />}
          </span>
        );
        return (
          <li key={s} className="flex min-w-0 flex-1 flex-col">
            <div className="flex items-center">
              {onPick ? (
                <button type="button" onClick={() => onPick(s)} className="rounded-full p-1 -m-1" aria-label={t(`st_${s}`)} aria-current={active === s ? "step" : undefined}>
                  {node}
                </button>
              ) : node}
              {i < STAGES.length - 1 && (
                <span className={`mx-1 h-0 flex-1 border-t-2 ${lineDone ? "border-tile" : "border-dashed border-line"}`} />
              )}
            </div>
            {big && (
              <button type="button" disabled={!onPick} onClick={() => onPick?.(s)}
                className={`mt-2 truncate pr-2 text-left text-sm ${active === s ? "font-semibold text-ink" : isCur ? "font-medium text-ink" : "text-ink-soft"} ${onPick ? "hover:text-ink" : ""}`}>
                {t(`st_${s}`)}
              </button>
            )}
          </li>
        );
      })}
    </ol>
  );
}

export function Tag({ children, tone = "plain" }: { children: ReactNode; tone?: "plain" | "good" | "warn" | "bad" | "info" }) {
  const tones = {
    plain: "bg-mineral text-ink-soft",
    good: "bg-tile-soft text-tile",
    warn: "bg-saffron-soft text-saffron-ink",
    bad: "bg-danger-soft text-danger",
    info: "bg-lapis-soft text-lapis",
  };
  return <span className={`inline-flex items-center rounded px-2 py-0.5 text-[13px] font-medium ${tones[tone]}`}>{children}</span>;
}

export function RiskTag({ level }: { level: string }) {
  const t = useT();
  return <Tag tone={level === "low" ? "good" : level === "medium" ? "warn" : "bad"}>{t(`r_${level}`)}</Tag>;
}

export function Panel({ title, aside, children, className = "" }: { title?: string; aside?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`sheet p-5 md:p-6 ${className}`}>
      {(title || aside) && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          {title && <h2 className="text-[17px] font-semibold">{title}</h2>}
          {aside && <div className="flex flex-wrap gap-2">{aside}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function Fold({ title, children, defaultOpen = false }: { title: string; children: ReactNode; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="border-t border-line pt-3">
      <button type="button" className="flex w-full items-center justify-between py-1 text-left font-medium" aria-expanded={open} onClick={() => setOpen(!open)}>
        {title}
        <svg width="14" height="14" viewBox="0 0 14 14" className={`transition-transform ${open ? "rotate-180" : ""}`} aria-hidden="true">
          <path d="M3 5l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" />
        </svg>
      </button>
      {open && <div className="pt-3">{children}</div>}
    </div>
  );
}

export function Note({ tone = "plain", children }: { tone?: "plain" | "warn" | "bad" | "good"; children: ReactNode }) {
  const tones = {
    plain: "border-line bg-mineral text-ink",
    warn: "border-saffron bg-saffron-soft text-saffron-ink",
    bad: "border-danger bg-danger-soft text-danger",
    good: "border-tile bg-tile-soft text-tile",
  };
  return <div className={`rounded-md border-l-4 px-3 py-2 text-[14px] ${tones[tone]}`}>{children}</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-md bg-mineral px-4 py-6 text-center text-ink-soft">{children}</p>;
}

export function ErrorText({ error }: { error: unknown }) {
  const t = useT();
  if (!error) return null;
  const e = error as ApiError;
  const msg = e.message === "server_starting" || e.message === "network" ? t("serverStarting") : e.message;
  return <Note tone="bad">{msg}</Note>;
}

export function Field({ label, value, onChange, type = "text", disabled, placeholder, hint }: {
  label: string; value: any; onChange: (v: string) => void; type?: string; disabled?: boolean; placeholder?: string; hint?: string;
}) {
  return (
    <label className="block">
      <span className="field-label">{label}</span>
      <input className="field" type={type} value={value ?? ""} disabled={disabled} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
      {hint && <span className="mt-1 block text-[13px] text-ink-faint">{hint}</span>}
    </label>
  );
}

export function Toggle({ checked, onChange, label, hint }: { checked: boolean; onChange: (v: boolean) => void; label: string; hint?: string }) {
  return (
    <label className="flex cursor-pointer items-start gap-3">
      <button type="button" role="switch" aria-checked={checked} onClick={() => onChange(!checked)}
        className={`mt-0.5 h-5 w-9 shrink-0 rounded-full p-0.5 transition-colors ${checked ? "bg-tile" : "bg-line"}`}>
        <span className={`block h-4 w-4 rounded-full bg-white transition-transform ${checked ? "translate-x-4" : ""}`} />
      </button>
      <span>
        <span className="block">{label}</span>
        {hint && <span className="block text-[13px] text-ink-soft">{hint}</span>}
      </span>
    </label>
  );
}

export function isClosed(status: string) {
  return CLOSED.has(status);
}
