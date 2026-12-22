import type { Metadata } from "next";
import { LegalText } from "@/components/LegalText";

export const metadata: Metadata = { title: "Datenschutzerklärung Warteliste · LootTracker" };

export default function Page() {
  return <LegalText name="wachtlijst-de" lang="de" back="/warteliste" />;
}
