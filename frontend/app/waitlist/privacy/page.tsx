import type { Metadata } from "next";
import { LegalText } from "@/components/LegalText";

export const metadata: Metadata = { title: "Waitlist privacy statement · LootTracker" };

export default function Page() {
  return <LegalText name="wachtlijst-en" lang="en" back="/waitlist" />;
}
