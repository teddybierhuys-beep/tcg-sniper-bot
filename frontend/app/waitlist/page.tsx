import type { Metadata } from "next";
import { WaitlistPage } from "@/components/waitlist/WaitlistPage";

export const metadata: Metadata = { title: "LootTracker waitlist", description: "Know what you really earn on every card. Join the waitlist." };

export default function Page() {
  return <WaitlistPage lang="en" />;
}
