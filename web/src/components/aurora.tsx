import { cn } from "@/lib/utils";

/** Slow-drifting indigo → cyan → emerald aurora plus film grain. Purely decorative. */
export function Aurora({ className }: { className?: string }) {
  return (
    <div aria-hidden className={cn("pointer-events-none absolute inset-0 overflow-hidden", className)}>
      <div
        className="absolute -inset-[20%] opacity-90 blur-3xl"
        style={{
          background:
            "radial-gradient(40% 35% at 30% 30%, var(--aurora-a), transparent 70%), radial-gradient(35% 30% at 65% 40%, var(--aurora-b), transparent 70%), radial-gradient(40% 30% at 55% 75%, var(--aurora-c), transparent 70%)",
          animation: "aurora 22s ease-in-out infinite",
        }}
      />
      {/* fine grid that fades out toward the edges */}
      <div
        className="absolute inset-0"
        style={{
          backgroundImage:
            "linear-gradient(var(--hairline) 1px, transparent 1px), linear-gradient(90deg, var(--hairline) 1px, transparent 1px)",
          backgroundSize: "56px 56px",
          maskImage: "radial-gradient(ellipse 60% 50% at 50% 40%, #000 30%, transparent 80%)",
          WebkitMaskImage: "radial-gradient(ellipse 60% 50% at 50% 40%, #000 30%, transparent 80%)",
          opacity: 0.5,
        }}
      />
      <svg className="absolute inset-0 size-full" style={{ opacity: "var(--grain-opacity)" }}>
        <filter id="grain">
          <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" stitchTiles="stitch" />
        </filter>
        <rect width="100%" height="100%" filter="url(#grain)" />
      </svg>
    </div>
  );
}
