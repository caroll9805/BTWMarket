import { cn } from "@/lib/utils";

/** Custom illustration: a quiet radar sweep over a globe, a parcel waiting at the edge. */
export function RadarIllustration({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 160 120" className={cn("h-28 w-auto", className)} aria-hidden>
      <defs>
        <radialGradient id="es-glow" cx="50%" cy="55%" r="50%">
          <stop offset="0" stopColor="var(--accent)" stopOpacity="0.22" />
          <stop offset="1" stopColor="var(--accent)" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="es-sweep" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="var(--accent)" stopOpacity="0" />
          <stop offset="1" stopColor="var(--accent)" stopOpacity="0.45" />
        </linearGradient>
        <linearGradient id="es-box" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#22d3ee" />
          <stop offset="1" stopColor="#34d399" />
        </linearGradient>
      </defs>
      <circle cx="80" cy="66" r="52" fill="url(#es-glow)" />
      {[46, 34, 22].map((r) => (
        <circle key={r} cx="80" cy="66" r={r} fill="none" stroke="var(--hairline-strong)" strokeDasharray={r === 46 ? "2 4" : undefined} />
      ))}
      <ellipse cx="80" cy="66" rx="10" ry="22" fill="none" stroke="var(--hairline-strong)" />
      <path d="M58 66h44" stroke="var(--hairline-strong)" />
      <g style={{ transformOrigin: "80px 66px", animation: "spin 6s linear infinite" }}>
        <path d="M80 66 L126 66 A46 46 0 0 0 112.5 33.5 Z" fill="url(#es-sweep)" />
      </g>
      <circle cx="98" cy="46" r="2.5" fill="var(--accent)" />
      <circle cx="64" cy="80" r="2" fill="var(--fg-faint)" />
      <g transform="translate(118 14) rotate(8)">
        <rect width="20" height="20" rx="4" fill="url(#es-box)" />
        <path d="M0 7h20M10 0v7" stroke="rgb(4 20 26 / 0.35)" strokeWidth="1.5" />
      </g>
    </svg>
  );
}

export function EmptyState({
  title,
  description,
  action,
  className,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center px-6 py-10 text-center", className)}>
      <RadarIllustration />
      <h4 className="mt-4 font-display text-h3 text-fg">{title}</h4>
      <p className="mt-1.5 max-w-sm text-ui text-muted">{description}</p>
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  );
}
