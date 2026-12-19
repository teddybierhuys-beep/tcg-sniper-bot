import { HelpPage, helpMetadata } from "@/components/help/HelpPage";

export const metadata = helpMetadata("de");

export default function Page() {
  return <HelpPage lang="de" />;
}
