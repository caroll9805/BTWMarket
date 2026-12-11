import { SiteHeader } from "@/components/site/site-header";
import { LandingHero } from "@/components/landing/hero";
import { ClosingCta, DataEngine, HowItWorks, MonitorPreview, Pricing, SiteFooter, Suppliers } from "@/components/landing/sections";

export default function Home() {
  return (
    <>
      <SiteHeader />
      <main>
        <LandingHero />
        <HowItWorks />
        <DataEngine />
        <MonitorPreview />
        <Suppliers />
        <Pricing />
        <ClosingCta />
      </main>
      <SiteFooter />
    </>
  );
}
