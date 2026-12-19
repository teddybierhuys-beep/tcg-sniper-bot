import type { Metadata } from "next";
import { WaitlistPage } from "@/components/waitlist/WaitlistPage";

export const metadata: Metadata = { title: "LootTracker wachtlijst", description: "Weet per kaart wat je écht verdient. Zet je op de wachtlijst." };

export default function Page() {
  return <WaitlistPage lang="nl" />;
}
