import type { Metadata } from "next";
import { MonitorShell } from "@/components/monitor/shell";

export const metadata: Metadata = { title: "Monitor" };

export default function MonitorLayout({ children }: { children: React.ReactNode }) {
  return <MonitorShell>{children}</MonitorShell>;
}
