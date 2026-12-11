"use client";

import * as React from "react";
import createGlobe, { type Arc, type Marker } from "cobe";
import { useTheme } from "next-themes";
import { useReducedMotion } from "framer-motion";
import { TASHKENT } from "@/components/globe/trade-globe";
import { cn } from "@/lib/utils";

export type GlobeRoute = { id: string; from: [number, number]; pulse: number; muted?: boolean };

const PULSE_MS = 1500;

function focusAngles(lat: number, lon: number): [number, number] {
  return [Math.PI - ((lon * Math.PI) / 180 - Math.PI / 2), (lat * Math.PI) / 180];
}

/**
 * Mini globe for the Deal panel: one arc per contacted supplier into the buyer's city.
 * An arc pulses emerald whenever that supplier answers (its `pulse` counter goes up).
 */
export function DealGlobe({ routes, to = TASHKENT, className, label }: { routes: GlobeRoute[]; to?: [number, number]; className?: string; label: string }) {
  const canvasRef = React.useRef<HTMLCanvasElement>(null);
  const wrapRef = React.useRef<HTMLDivElement>(null);
  const { resolvedTheme } = useTheme();
  const reduce = useReducedMotion();
  const routesRef = React.useRef(routes);
  const pulses = React.useRef(new Map<string, { seen: number; start: number }>());
  const [ready, setReady] = React.useState(false);

  // Record a pulse start whenever a route's counter moves.
  React.useEffect(() => {
    routesRef.current = routes;
    const now = performance.now();
    for (const r of routes) {
      const p = pulses.current.get(r.id);
      if (!p) pulses.current.set(r.id, { seen: r.pulse, start: r.pulse > 0 ? now : -1e9 });
      else if (r.pulse !== p.seen) pulses.current.set(r.id, { seen: r.pulse, start: now });
    }
  }, [routes]);

  React.useEffect(() => {
    const canvas = canvasRef.current;
    const wrap = wrapRef.current;
    if (!canvas || !wrap) return;
    const dark = resolvedTheme !== "light";
    const ARC: [number, number, number] = dark ? [0.13, 0.83, 0.93] : [0.03, 0.57, 0.7];
    const HIT: [number, number, number] = dark ? [0.2, 0.83, 0.6] : [0.02, 0.6, 0.42];
    const MUTED: [number, number, number] = dark ? [0.35, 0.4, 0.5] : [0.6, 0.64, 0.72];
    const [basePhi, baseTheta] = focusAngles(44, 64);
    let width = wrap.offsetWidth;
    let t = 0;
    let raf = 0;

    const glow = (id: string, now: number) => {
      const p = pulses.current.get(id);
      if (!p || reduce) return 0;
      const k = (now - p.start) / PULSE_MS;
      return k < 0 || k > 1 ? 0 : Math.sin(k * Math.PI);
    };
    const mix = (a: number[], b: number[], k: number) => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k] as [number, number, number];

    const build = (now: number) => {
      const rs = routesRef.current;
      const arcs: Arc[] = rs.map((r) => ({ from: r.from, to, id: r.id, color: r.muted ? MUTED : mix(ARC, HIT, glow(r.id, now)) }));
      const any = Math.max(0, ...rs.map((r) => glow(r.id, now)));
      const markers: Marker[] = [
        { location: to, size: 0.06 + any * 0.04, color: any > 0.05 ? HIT : ARC, id: "buyer" },
        ...rs.map((r) => ({ location: r.from, size: 0.03 + glow(r.id, now) * 0.03, color: r.muted ? MUTED : mix(ARC, HIT, glow(r.id, now)), id: `m-${r.id}` })),
      ];
      return { arcs, markers };
    };

    const globe = createGlobe(canvas, {
      devicePixelRatio: Math.min(window.devicePixelRatio || 1, 2),
      width,
      height: width,
      phi: basePhi,
      theta: baseTheta * 0.6,
      dark: dark ? 1 : 0,
      diffuse: dark ? 1.4 : 1.1,
      mapSamples: 14000,
      mapBrightness: dark ? 5 : 7,
      mapBaseBrightness: dark ? 0.02 : 0,
      baseColor: dark ? [0.1, 0.14, 0.22] : [0.95, 0.97, 1],
      markerColor: ARC,
      glowColor: dark ? [0.06, 0.16, 0.24] : [0.82, 0.92, 1],
      opacity: dark ? 0.92 : 0.95,
      arcColor: ARC,
      arcWidth: dark ? 0.7 : 0.9,
      arcHeight: 0.25,
      markerElevation: 0.01,
      scale: 1.55, // zoomed in: most routes are regional (Central Asia, Russia, Turkey)
      ...build(0),
    });

    const loop = (now: number) => {
      if (!reduce) t += 0.003;
      globe.update({ phi: basePhi + Math.sin(t) * 0.25, width, height: width, ...build(now) });
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    setReady(true);
    const ro = new ResizeObserver(() => (width = wrap.offsetWidth));
    ro.observe(wrap);
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      globe.destroy();
    };
  }, [resolvedTheme, reduce, to]);

  return (
    <div ref={wrapRef} className={cn("relative aspect-square w-full overflow-hidden rounded-full shadow-[inset_0_0_0_1px_var(--hairline)]", className)}>
      <canvas
        ref={canvasRef}
        role="img"
        aria-label={label}
        className={cn("size-full transition-opacity duration-700 [contain:layout_paint_size]", ready ? "opacity-100" : "opacity-0")}
      />
    </div>
  );
}
