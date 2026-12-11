import { cn } from "@/lib/utils";

/** The BTWMarket mark: a one-meridian globe with a parcel leaving its upper corner. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("size-8", className)} aria-hidden>
      <defs>
        <linearGradient id="btw-g" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#22d3ee" />
          <stop offset="1" stopColor="#34d399" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill="#0b1120" />
      <rect x="0.5" y="0.5" width="31" height="31" rx="8.5" fill="none" stroke="rgb(255 255 255 / 0.12)" />
      <g transform="translate(1.5 0.5) scale(0.9)">
        <circle cx="13" cy="18" r="10" fill="none" stroke="#e8eef8" strokeWidth="2.4" />
        <ellipse cx="13" cy="18" rx="4.2" ry="10" fill="none" stroke="#e8eef8" strokeOpacity="0.7" strokeWidth="1.8" />
        <rect x="19.5" y="2.5" width="10" height="10" rx="2" fill="url(#btw-g)" stroke="#0b1120" strokeWidth="2.4" />
      </g>
    </svg>
  );
}

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <LogoMark />
      <span className="font-display text-[17px] tracking-[-0.02em]">
        <span className="font-semibold">BTW</span>
        <span className="font-normal text-muted">Market</span>
      </span>
    </span>
  );
}
