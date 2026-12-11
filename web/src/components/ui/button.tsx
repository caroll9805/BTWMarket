"use client";

import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { motion, useMotionValue, useSpring, useReducedMotion } from "framer-motion";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

export const buttonVariants = cva(
  "relative inline-flex select-none items-center justify-center gap-2 whitespace-nowrap font-medium transition-[background,box-shadow,color,border-color] duration-200 disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        // The single primary action of a screen.
        primary:
          "bg-accent text-accent-fg shadow-[0_0_0_1px_rgb(34_211_238/0.5),0_8px_30px_-8px_rgb(34_211_238/0.6),inset_0_1px_0_rgb(255_255_255/0.4)] hover:shadow-[0_0_0_1px_rgb(34_211_238/0.7),0_10px_40px_-6px_rgb(34_211_238/0.75),inset_0_1px_0_rgb(255_255_255/0.5)]",
        secondary:
          "glass-strong text-fg hover:border-hairline-strong hover:bg-[var(--surface-2)]",
        ghost: "text-muted hover:text-fg hover:bg-sunken",
        danger:
          "bg-critical-soft text-critical border border-[color-mix(in_oklab,var(--critical)_30%,transparent)] hover:bg-[color-mix(in_oklab,var(--critical)_18%,transparent)]",
      },
      size: {
        sm: "h-8 rounded-[10px] px-3 text-caption",
        md: "h-10 rounded-[var(--radius-control)] px-4 text-ui",
        lg: "h-12 rounded-[14px] px-6 text-body",
        icon: "size-10 rounded-[var(--radius-control)]",
      },
    },
    defaultVariants: { variant: "secondary", size: "md" },
  },
);

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> &
  VariantProps<typeof buttonVariants> & {
    asChild?: boolean;
    loading?: boolean;
  };

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild, loading, children, disabled, ...props }, ref) => {
    if (asChild) {
      // Slot needs exactly one child: no spinner slot when rendering as a link
      return (
        <Slot ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props}>
          {children}
        </Slot>
      );
    }
    const Comp = "button";
    return (
      <Comp
        ref={ref}
        className={cn(buttonVariants({ variant, size }), className)}
        disabled={disabled || loading}
        aria-busy={loading || undefined}
        {...props}
      >
        {loading ? <Loader2 className="animate-spin" aria-hidden /> : null}
        {children}
      </Comp>
    );
  },
);
Button.displayName = "Button";

/** Primary button that leans toward the cursor (magnetic), springing back on leave. */
export function MagneticButton({
  strength = 0.28,
  className,
  ...props
}: ButtonProps & { strength?: number }) {
  const ref = React.useRef<HTMLDivElement>(null);
  const reduce = useReducedMotion();
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const sx = useSpring(x, { stiffness: 260, damping: 18, mass: 0.4 });
  const sy = useSpring(y, { stiffness: 260, damping: 18, mass: 0.4 });

  function onMove(e: React.PointerEvent) {
    if (reduce || !ref.current) return;
    const r = ref.current.getBoundingClientRect();
    x.set((e.clientX - (r.left + r.width / 2)) * strength);
    y.set((e.clientY - (r.top + r.height / 2)) * strength);
  }
  function reset() {
    x.set(0);
    y.set(0);
  }

  return (
    <motion.div
      ref={ref}
      onPointerMove={onMove}
      onPointerLeave={reset}
      style={{ x: sx, y: sy }}
      className="inline-block"
    >
      <Button variant="primary" className={className} {...props} />
    </motion.div>
  );
}
