import type { Metadata } from "next";
import { AgentStyleView } from "./view";

export const metadata: Metadata = { title: "Agent — design system" };

export default function AgentStylePage() {
  return <AgentStyleView />;
}
