"use client";

import * as React from "react";
import { animate, motion, useInView, useReducedMotion, type Variants } from "framer-motion";
import { cn } from "@/lib/utils";

const container: Variants = {
  hidden: {},
  show: { transition: { staggerChildren: 0.06, delayChildren: 0.04 } },
};
const item: Variants = {
  hidden: { opacity: 0, y: 14, filter: "blur(4px)" },
  show: {
    opacity: 1,
    y: 0,
    filter: "blur(0px)",
    transition: { duration: 0.55, ease: [0.16, 1, 0.3, 1] },
  },
};

/** Staggered fade-up for its <FadeUp> children once scrolled into view. */
export function Stagger({ className, children, as = "div" }: { className?: string; children: React.ReactNode; as?: "div" | "section" | "ul" }) {
  const Comp = motion[as];
  return (
    <Comp className={className} variants={container} initial="hidden" whileInView="show" viewport={{ once: true, margin: "-60px" }}>
      {children}
    </Comp>
  );
}
export function FadeUp({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <motion.div className={className} variants={item}>
      {children}
    </motion.div>
  );
}

/** Counts up to `value` when it enters the viewport and re-animates on change. */
export function AnimatedNumber({
  value,
  format = (n) => Math.round(n).toLocaleString("ru-RU").replace(/ /g, " "),
  duration = 1.2,
  className,
}: {
  value: number;
  format?: (n: number) => string;
  duration?: number;
  className?: string;
}) {
  const ref = React.useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true });
  const reduce = useReducedMotion();
  const from = React.useRef(0);

  React.useEffect(() => {
    const el = ref.current;
    if (!el || !inView) return;
    if (reduce) {
      el.textContent = format(value);
      from.current = value;
      return;
    }
    const controls = animate(from.current, value, {
      duration,
      ease: [0.16, 1, 0.3, 1],
      onUpdate: (v) => (el.textContent = format(v)),
    });
    from.current = value;
    return () => controls.stop();
  }, [value, inView, reduce, duration, format]);

  return (
    <span ref={ref} className={cn("num", className)} aria-live="polite">
      {format(0)}
    </span>
  );
}

/**
 * Shows `value` immediately and, when it changes, ticks from the old value to the new one
 * (prices during negotiation). Unlike AnimatedNumber it never starts from zero.
 */
export function TickingNumber({ value, format, duration = 0.9, className }: { value: number; format: (n: number) => string; duration?: number; className?: string }) {
  const ref = React.useRef<HTMLSpanElement>(null);
  const reduce = useReducedMotion();
  const prev = React.useRef(value);
  const fmt = React.useRef(format);
  fmt.current = format;

  React.useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const from = prev.current;
    prev.current = value;
    if (reduce || from === value) {
      el.textContent = fmt.current(value);
      return;
    }
    const controls = animate(from, value, { duration, ease: [0.16, 1, 0.3, 1], onUpdate: (v) => (el.textContent = fmt.current(v)) });
    return () => {
      controls.stop();
      el.textContent = fmt.current(value);
    };
  }, [value, reduce, duration]);

  return (
    <span ref={ref} className={cn("num", className)}>
      {format(value)}
    </span>
  );
}
