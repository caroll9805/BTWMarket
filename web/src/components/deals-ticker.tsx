import { ArrowUpRight } from "lucide-react";
import { DEALS } from "@/lib/demo-data";

/** Infinite marquee of deals in progress. Pauses on hover; static under reduced motion. */
export function DealsTicker() {
  const items = [...DEALS, ...DEALS];
  return (
    <div
      className="group relative overflow-hidden"
      style={{
        maskImage: "linear-gradient(90deg, transparent, #000 8%, #000 92%, transparent)",
        WebkitMaskImage: "linear-gradient(90deg, transparent, #000 8%, #000 92%, transparent)",
      }}
      aria-label="Deals in progress"
    >
      <ul
        className="flex w-max gap-3 group-hover:[animation-play-state:paused]"
        style={{ animation: "ticker 48s linear infinite" }}
      >
        {items.map((d, i) => (
          <li
            key={i}
            aria-hidden={i >= DEALS.length}
            className="glass flex shrink-0 items-center gap-3 rounded-full py-1.5 pl-2 pr-4 text-ui"
          >
            <span className="relative flex size-2 items-center justify-center">
              <span className="absolute size-2 rounded-full bg-success" style={{ animation: "pulse-ring 2s ease-out infinite" }} />
              <span className="size-2 rounded-full bg-success" />
            </span>
            <span className="text-muted">{d.route}</span>
            <span className="text-fg">{d.item}</span>
            <span className="num inline-flex items-center gap-0.5 font-medium text-success">
              <ArrowUpRight className="size-3.5 rotate-90" aria-hidden />−{d.saved.toFixed(1)}%
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
