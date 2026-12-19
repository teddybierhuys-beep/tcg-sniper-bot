import { HelpPage, helpMetadata } from "@/components/help/HelpPage";

export const metadata = helpMetadata("en");

export default function Page() {
  return <HelpPage lang="en" />;
}
