"use client";

import * as React from "react";
import { useAgentT } from "@/lib/i18n/agent";
import { initialDeal, reduceDeal, type DealState } from "./deal-model";
import { DEMO_BUDGET, DEMO_QTY, demoScript } from "./demo-script";

/**
 * Plays the offline demo script through the real Deal reducer. State is derived from "how many events have
 * fired", so switching language re-renders every line in the new language without restarting the run.
 */
export function useDemoDeal({ autoplay = true }: { autoplay?: boolean } = {}) {
  const { g } = useAgentT();
  const script = React.useMemo(() => demoScript(g), [g]);
  const [count, setCount] = React.useState(0);
  const [approved, setApproved] = React.useState(false);
  const [run, setRun] = React.useState(autoplay ? 1 : 0);
  const t0 = React.useRef(0);

  React.useEffect(() => {
    if (!run) return;
    t0.current = performance.now();
    setCount(0);
    setApproved(false);
    const timers = script.map((s, i) => window.setTimeout(() => setCount((c) => Math.max(c, i + 1)), s.at));
    return () => timers.forEach(clearTimeout);
    // Only a new run restarts the timers; a language change keeps the position.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run]);

  const deal: DealState = React.useMemo(() => {
    let s = script.slice(0, count).reduce((acc, x) => reduceDeal(acc, x.e), initialDeal(DEMO_BUDGET, DEMO_QTY));
    if (approved) s = reduceDeal(s, { type: "approved" });
    return s;
  }, [script, count, approved]);

  const next = script[count];
  const typing = !!next && next.e.type === "message" && next.e.msg.role === "agent";

  return {
    deal,
    typing,
    finished: count >= script.length,
    replay: () => setRun((r) => r + 1),
    skip: () => setCount(script.length),
    approve: () => setApproved(true),
  };
}
