import type { Metadata } from "next";
import { WaitlistPage } from "@/components/waitlist/WaitlistPage";

export const metadata: Metadata = { title: "LootTracker Warteliste", description: "Wisse, was du pro Karte wirklich verdienst. Trag dich ein." };

export default function Page() {
  return <WaitlistPage lang="de" />;
}
