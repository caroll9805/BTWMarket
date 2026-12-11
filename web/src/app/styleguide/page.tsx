import type { Metadata } from "next";
import { StyleHeader } from "@/components/styleguide/header";
import { Hero } from "@/components/styleguide/hero";
import {
  ColorSection,
  ComponentsSection,
  DataSection,
  FeedbackSection,
  MotionSection,
  StructureSection,
  SurfacesSection,
  TypeSection,
} from "@/components/styleguide/sections";
import { Logo } from "@/components/brand/logo";

export const metadata: Metadata = { title: "Design system" };

export default function StyleguidePage() {
  return (
    <>
      <StyleHeader />
      <main>
        <Hero />
        <StructureSection />
        <ColorSection />
        <TypeSection />
        <SurfacesSection />
        <ComponentsSection />
        <DataSection />
        <FeedbackSection />
        <MotionSection />
      </main>
      <footer className="border-t border-hairline">
        <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-10 text-caption text-faint sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <Logo />
          <span>BTWMarket design system · demo data only</span>
        </div>
      </footer>
    </>
  );
}
