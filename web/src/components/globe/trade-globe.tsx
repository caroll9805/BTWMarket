"use client";

import * as React from "react";
import createGlobe, { type Arc, type Marker } from "cobe";
import { useTheme } from "next-themes";
import { useReducedMotion } from "framer-motion";
import { cn } from "@/lib/utils";

export type TradeRoute = { id: string; from: [number, number]; label: string };

export const TASHKENT: [number, number] = [41.3111, 69.2797];

export const ROUTES: TradeRoute[] = [
  { id: "yiwu", from: [29.3069, 120.0751], label: "Yiwu" },
  { id: "guangzhou", from: [23.1291, 113.2644], label: "Guangzhou" },
  { id: "istanbul", from: [41.0082, 28.9784], label: "Istanbul" },
  { id: "hamburg", from: [53.5511, 9.9937], label: "Hamburg" },
  { id: "milan", from: [45.4642, 9.19], label: "Milan" },
  { id: "moscow", from: [55.7558, 37.6173], label: "Moskva" },
  { id: "almaty", from: [43.222, 76.8512], label: "Almaty" },
];

const CYAN: [number, number, number] = [0.13, 0.83, 0.93];
const EMERALD: [number, number, number] = [0.2, 0.83, 0.6];

/** Longitude/latitude → cobe angles so a location faces the viewer. */
function focusAngles(lat: number, lon: number): [number, number] {
  return [Math.PI - ((lon * Math.PI) / 180 - Math.PI / 2), (lat * Math.PI) / 180];
}

/**
 * Interactive WebGL globe: trade routes arc from China, Turkey, Europe and Russia
 * into Tashkent. Every few seconds one route "closes a deal" and pulses emerald.
 * Drag to rotate. Respects prefers-reduced-motion (no idle sway, no pulses).
 */
export function TradeGlobe({
  className,
  onDeal,
  dealEveryMs = 3200,
}: {
  className?: string;
  onDeal?: (route: TradeRoute) => void;
  dealEveryMs?: number;
}) {
  const canvasRef = React.useRef<HTMLCanvasElement>(null);
  const wrapRef = React.useRef<HTMLDivElement>(null);
  const { resolvedTheme } = useTheme();
  const reduce = useReducedMotion();
  const onDealRef = React.useRef(onDeal);
  onDealRef.current = onDeal;
  const [ready, setReady] = React.useState(false);

  React.useEffect(() => {
    const canvas = canvasRef.current;
    const wrap = wrapRef.current;
    if (!canvas || !wrap) return;
    const dark = resolvedTheme !== "light";
    // Light theme needs a deeper cyan/emerald to read against the pale globe.
    const ARC: [number, number, number] = dark ? CYAN : [0.03, 0.57, 0.7];
    const DEAL: [number, number, number] = dark ? EMERALD : [0.02, 0.6, 0.42];

    const [basePhi, baseTheta] = focusAngles(42, 62);
    let width = wrap.offsetWidth;
    let phi = basePhi;
    let dragOffset = 0;
    let dragStart: number | null = null;
    let dragStartOffset = 0;
    let t = 0;
    let active: { idx: number; start: number } | null = null;
    let raf = 0;

    const buildArcs = (now: number): Arc[] =>
      ROUTES.map((r, i) => {
        let color = ARC;
        if (active && active.idx === i) {
          const k = Math.min(1, (now - active.start) / 1400);
          const glow = Math.sin(k * Math.PI); // 0 → 1 → 0
          const lift = dark ? 1 : 0;
          color = [
            ARC[0] + (DEAL[0] - ARC[0]) * glow + glow * 0.3 * lift,
            ARC[1] + (DEAL[1] - ARC[1]) * glow + glow * 0.15 * lift,
            ARC[2] + (DEAL[2] - ARC[2]) * glow + glow * 0.2 * lift,
          ];
        }
        return { from: r.from, to: TASHKENT, color, id: r.id };
      });

    const buildMarkers = (now: number): Marker[] => {
      const pulse = active ? Math.sin(Math.min(1, (now - active.start) / 1400) * Math.PI) : 0;
      return [
        { location: TASHKENT, size: 0.07 + pulse * 0.05, color: pulse > 0.05 ? DEAL : ARC, id: "tashkent" },
        ...ROUTES.map((r) => ({ location: r.from, size: 0.035, id: r.id })),
      ];
    };

    const globe = createGlobe(canvas, {
      devicePixelRatio: Math.min(window.devicePixelRatio || 1, 2),
      width: width,
      height: width,
      phi,
      theta: baseTheta * 0.55,
      dark: dark ? 1 : 0,
      diffuse: dark ? 1.4 : 1.1,
      mapSamples: 20000,
      mapBrightness: dark ? 5.5 : 7,
      mapBaseBrightness: dark ? 0.02 : 0,
      baseColor: dark ? [0.1, 0.14, 0.22] : [0.96, 0.97, 1],
      markerColor: ARC,
      glowColor: dark ? [0.06, 0.16, 0.24] : [0.82, 0.92, 1],
      opacity: dark ? 0.92 : 0.95,
      arcs: buildArcs(0),
      arcColor: ARC,
      arcWidth: dark ? 0.6 : 0.8,
      arcHeight: 0.28,
      markers: buildMarkers(0),
      markerElevation: 0.01,
    });

    const loop = (now: number) => {
      if (!reduce) t += 0.0035;
      // Gentle sway around the Eurasia view rather than a full spin, so Tashkent stays in frame.
      phi = basePhi + Math.sin(t) * 0.35 + dragOffset;
      if (active && now - active.start > 1400) active = null;
      globe.update({ phi, arcs: buildArcs(now), markers: buildMarkers(now) });
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    setReady(true);

    const dealTimer = reduce
      ? undefined
      : window.setInterval(() => {
          const idx = Math.floor(Math.random() * ROUTES.length);
          active = { idx, start: performance.now() };
          onDealRef.current?.(ROUTES[idx]);
        }, dealEveryMs);

    const onResize = () => {
      width = wrap.offsetWidth;
      globe.update({ width, height: width });
    };
    const ro = new ResizeObserver(onResize);
    ro.observe(wrap);

    const down = (e: PointerEvent) => {
      dragStart = e.clientX;
      dragStartOffset = dragOffset;
      canvas.setPointerCapture(e.pointerId);
      canvas.style.cursor = "grabbing";
    };
    const move = (e: PointerEvent) => {
      if (dragStart === null) return;
      dragOffset = dragStartOffset + (e.clientX - dragStart) / 220;
    };
    const up = () => {
      dragStart = null;
      canvas.style.cursor = "grab";
    };
    canvas.addEventListener("pointerdown", down);
    canvas.addEventListener("pointermove", move);
    canvas.addEventListener("pointerup", up);
    canvas.addEventListener("pointercancel", up);

    return () => {
      cancelAnimationFrame(raf);
      if (dealTimer) clearInterval(dealTimer);
      ro.disconnect();
      canvas.removeEventListener("pointerdown", down);
      canvas.removeEventListener("pointermove", move);
      canvas.removeEventListener("pointerup", up);
      canvas.removeEventListener("pointercancel", up);
      globe.destroy();
    };
  }, [resolvedTheme, reduce, dealEveryMs]);

  return (
    <div ref={wrapRef} className={cn("relative aspect-square w-full", className)}>
      <canvas
        ref={canvasRef}
        role="img"
        aria-label="Globe showing trade routes from China, Turkey, Europe and Russia into Tashkent"
        className={cn(
          "size-full cursor-grab touch-pan-y transition-opacity duration-1000 [contain:layout_paint_size]",
          ready ? "opacity-100" : "opacity-0",
        )}
      />
    </div>
  );
}
