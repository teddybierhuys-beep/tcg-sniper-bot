"use client";

import { Badge, Card, DemoBadge, EmptyState, Table } from "@/components/ui";
import { formatPct, timeAgo } from "@/lib/api";
import { useApi } from "@/lib/useApi";

type Saturation = {
  product_id: number; product: string; language: string; level: "low" | "medium" | "high" | "unknown"; reasons: string[];
  listings_now: number | null; listing_trend_pct: number | null; sales_last_14d: number; sales_prev_14d: number;
  sales_per_week: number | null; weeks_of_supply: number | null; ask_vs_sale_gap_pct: number | null; own_units: number;
  last_listing_check_at: string | null; is_demo: boolean;
};

const LEVEL: Record<Saturation["level"], { label: string; tone: "green" | "amber" | "red" | "gray" }> = {
  low: { label: "Laag", tone: "green" }, medium: { label: "Gemiddeld", tone: "amber" }, high: { label: "Hoog", tone: "red" }, unknown: { label: "Onbekend", tone: "gray" },
};
const pct = (v: number | null) => v === null ? "—" : `${v > 0 ? "+" : ""}${formatPct(v)}`;

export function SaturationPanel() {
  const { data } = useApi<Saturation[]>("/api/intel/saturation");
  const rows = (data ?? []).filter((r) => r.level !== "unknown");
  const unknown = (data ?? []).length - rows.length;
  return (
    <Card title="Is er te veel aanbod?" subtitle="Vergelijkt het aantal advertenties met het aantal verkopen. Bij veel aanbod en weinig verkopen duurt verkopen langer.">
      {data && rows.length === 0 && <EmptyState>Nog te weinig gegevens. Voeg verkopen toe door hierboven op een product te klikken.</EmptyState>}
      {rows.length > 0 && (
        <Table>
          <thead><tr><th>Product</th><th>Aanbod</th><th className="text-right">Advertenties</th><th className="text-right">Verandering</th><th className="text-right">Verkocht 14 dgn (ervoor)</th><th className="text-right">Weken voorraad</th><th className="text-right">Vraag boven verkoop</th><th className="text-right">Jij hebt</th><th>Waarom</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.product_id}>
              <td><span className="font-medium">{r.product}</span> <span className="text-xs text-zinc-500">({r.language})</span> {r.is_demo && <DemoBadge />}
                {r.last_listing_check_at && <div className="text-xs text-zinc-500">advertenties bekeken {timeAgo(r.last_listing_check_at)}</div>}</td>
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
      {unknown > 0 && <p className="mt-2 text-xs text-zinc-500">{unknown === 1 ? "1 product heeft" : `${unknown} producten hebben`} nog geen gegevens en {unknown === 1 ? "staat" : "staan"} hier niet bij.</p>}
      <p className="mt-1 text-xs text-zinc-500">Alleen verkopen die in LootTracker staan tellen mee. In het echt wordt er dus meer verkocht.</p>
    </Card>
  );
}
