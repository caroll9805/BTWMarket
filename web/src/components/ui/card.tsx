"use client";

import * as React from "react";
import { motion, useMotionTemplate, useMotionValue, useReducedMotion } from "framer-motion";
import { cn } from "@/lib/utils";

/**
 * Glass card with a cursor-following spotlight and a spring hover lift.
 * `interactive` adds the lift; the spotlight is always on (it is subtle).
 */
export function Card({
  className,
  children,
  interactive = false,
  strong = false,
  ...props
}: React.HTMLAttributes<HTMLDivElement> & { interactive?: boolean; strong?: boolean }) {
  const mx = useMotionValue(-400);
  const my = useMotionValue(-400);
  const reduce = useReducedMotion();
  const spot = useMotionTemplate`radial-gradient(420px circle at ${mx}px ${my}px, var(--spotlight), transparent 65%)`;
  const ring = useMotionTemplate`radial-gradient(260px circle at ${mx}px ${my}px, rgb(34 211 238 / 0.35), transparent 70%)`;

  return (
    <motion.div
      onPointerMove={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        mx.set(e.clientX - r.left);
        my.set(e.clientY - r.top);
      }}
      onPointerLeave={() => {
        mx.set(-400);
        my.set(-400);
      }}
      whileHover={interactive && !reduce ? { y: -4 } : undefined}
      transition={{ type: "spring", stiffness: 320, damping: 24 }}
      className={cn(
        "group relative overflow-hidden rounded-[var(--radius-card)]",
        strong ? "glass-strong" : "glass",
        className,
      )}
      {...(props as React.ComponentProps<typeof motion.div>)}
    >
      {/* hairline that lights up near the cursor */}
      <motion.div
        aria-hidden
        className="pointer-events-none absolute inset-0 rounded-[inherit] opacity-0 transition-opacity duration-300 group-hover:opacity-100"
        style={{
          background: ring,
          padding: 1,
          WebkitMask: "linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0)",
          WebkitMaskComposite: "xor",
          maskComposite: "exclude",
        }}
      />
      <motion.div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-0 transition-opacity duration-300 group-hover:opacity-100"
        style={{ background: spot }}
      />
      <div className="relative">{children}</div>
    </motion.div>
  );
}

export function CardHeader({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("flex flex-wrap items-start justify-between gap-3 p-5 pb-0 sm:p-6 sm:pb-0", className)} {...p} />;
}
export function CardBody({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-5 sm:p-6", className)} {...p} />;
}
export function CardTitle({ className, ...p }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <h3 className={cn("text-ui font-medium text-muted", className)} {...p} />;
}
