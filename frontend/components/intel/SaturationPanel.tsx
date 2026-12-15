"use client";

import { Badge, Card, DemoBadge, EmptyState, Table } from "@/components/ui";
import { timeAgo } from "@/lib/api";
import { useApi } from "@/lib/useApi";

type Saturation = {
  product_id: number; product: string; language: string; level: "low" | "medium" | "high" | "unknown"; reasons: string[];
  listings_now: number | null; listing_trend_pct: number | null; sales_last_14d: number; sales_prev_14d: number;
  sales_per_week: number | null; weeks_of_supply: number | null; ask_vs_sale_gap_pct: number | null; own_units: number;
  last_listing_check_at: string | null; is_demo: boolean;
};

const LEVEL: Record<Saturation["level"], { label: string; tone: "green" | "amber" | "red" | "gray" }> = {
  low: { label: "Low", tone: "green" }, medium: { label: "Medium", tone: "amber" }, high: { label: "High", tone: "red" }, unknown: { label: "Unknown", tone: "gray" },
};
const pct = (v: number | null) => v === null ? "—" : `${v > 0 ? "+" : ""}${v}%`;

export function SaturationPanel() {
  const { data } = useApi<Saturation[]>("/api/intel/saturation");
  const rows = (data ?? []).filter((r) => r.level !== "unknown");
  const unknown = (data ?? []).length - rows.length;
  return (
    <Card title="Market Saturation Detector" subtitle="Is the market filling up? Compares the number of listings (verified listing counts) with recorded completed sales. Weeks of supply = listings ÷ sales per week.">
      {data && rows.length === 0 && <EmptyState>Not enough data yet: record listing counts (eBay refresh) and completed sales to see saturation.</EmptyState>}
      {rows.length > 0 && (
        <Table>
          <thead><tr><th>Product</th><th>Saturation</th><th className="text-right">Listings</th><th className="text-right">Listings trend</th><th className="text-right">Sales 14d (prev)</th><th className="text-right">Weeks of supply</th><th className="text-right">Asking vs sold</th><th className="text-right">You own</th><th>Why</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.product_id}>
              <td><span className="font-medium">{r.product}</span> <span className="text-xs text-zinc-500">({r.language})</span> {r.is_demo && <DemoBadge />}
                {r.last_listing_check_at && <div className="text-xs text-zinc-500">listings checked {timeAgo(r.last_listing_check_at)}</div>}</td>
              <td><Badge tone={LEVEL[r.level].tone}>{LEVEL[r.level].label}</Badge></td>
              <td className="text-right tabular-nums">{r.listings_now ?? "—"}</td>
              <td className="text-right tabular-nums">{pct(r.listing_trend_pct)}</td>
              <td className="text-right tabular-nums">{r.sales_last_14d} ({r.sales_prev_14d})</td>
              <td className="text-right tabular-nums">{r.weeks_of_supply ?? "—"}</td>
              <td className="text-right tabular-nums">{pct(r.ask_vs_sale_gap_pct)}</td>
              <td className="text-right tabular-nums">{r.own_units}</td>
              <td className="max-w-sm text-xs text-zinc-600 dark:text-zinc-400">{r.reasons.join(" · ")}</td>
            </tr>
          ))}</tbody>
        </Table>
      )}
      {unknown > 0 && <p className="mt-2 text-xs text-zinc-500">{unknown} product(s) have no listing counts or sales yet and are not shown.</p>}
      <p className="mt-1 text-xs text-zinc-500">Sales speed only counts the completed sales recorded in this app, so it is a lower bound of the real market.</p>
    </Card>
  );
}
