"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { FollowBox } from "@/components/follow/FollowBox";
import { Card, Loading, PageHeader } from "@/components/ui";
import { hasLink } from "@/lib/follow";

/** Also opened by the share button of a phone (app/manifest.ts): most apps put the link in "text". */
function Follow() {
  const params = useSearchParams();
  const shared = [params.get("url"), params.get("text")].filter(Boolean).join("\n");
  const initial = hasLink(shared) ? shared : params.get("title") ?? shared;
  return (
    <div className="mx-auto max-w-xl space-y-5">
      <PageHeader title="Product volgen" description="Je krijgt een melding zodra het op voorraad komt." />
      <Card><FollowBox key={params.toString()} initial={initial} /></Card>
    </div>
  );
}

export default function FollowPage() {
  return <Suspense fallback={<Loading />}><Follow /></Suspense>;
}
