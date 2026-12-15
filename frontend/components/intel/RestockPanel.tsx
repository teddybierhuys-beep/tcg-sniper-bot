"use client";

import { Badge, Card, DemoBadge, EmptyState, Table } from "@/components/ui";
import { formatDateTime, timeAgo } from "@/lib/api";
import { useApi } from "@/lib/useApi";

type Restock = {
  product_id: number; product: string; language: string; shop_id: number; shop: string; observations: number;
  current_status: string; restock_count: number; last_restock_at: string | null; median_check_interval_minutes: number | null;
  avg_days_between_restocks: number | null; typical_weekday: { day: string; share: number } | null;
  typical_hour: { hour: number; share: number } | null; avg_in_stock_minutes: number | null; next_restock_estimate: string | null;
  confidence: "none" | "too_little_data" | "low" | "medium"; is_demo: boolean;
};

const CONF: Record<Restock["confidence"], { label: string; tone: "gray" | "amber" | "blue" }> = {
  none: { label: "no restocks seen", tone: "gray" }, too_little_data: { label: "too little data", tone: "gray" },
  low: { label: "low confidence", tone: "amber" }, medium: { label: "medium confidence", tone: "blue" },
};

const duration = (m: number | null) => m === null ? "—" : m < 120 ? `${m} min` : m < 2880 ? `${Math.round(m / 60)} h` : `${Math.round(m / 1440)} d`;

export function RestockPanel() {
  const { data } = useApi<Restock[]>("/api/intel/restocks");
  return (
    <Card title="Restock Intelligence" subtitle="Patterns found in the recorded stock history (scanner and manual checks). A restock is a change from out of stock to in stock. Patterns need at least 3 restocks and are never a guarantee.">
      {data && data.length === 0 && <EmptyState>No stock history yet.</EmptyState>}
      {data && data.length > 0 && (
        <Table>
          <thead><tr><th>Product</th><th>Shop</th><th className="text-right">Restocks</th><th>Last restock</th><th>Usual moment</th><th className="text-right">Every</th><th className="text-right">Stays in stock</th><th>Next (rough estimate)</th><th>Basis</th></tr></thead>
          <tbody>{data.map((r) => (
            <tr key={`${r.product_id}-${r.shop_id}`}>
              <td><span className="font-medium">{r.product}</span> <span className="text-xs text-zinc-500">({r.language})</span> {r.is_demo && <DemoBadge />}</td>
              <td>{r.shop}</td>
              <td className="text-right tabular-nums">{r.restock_count}</td>
              <td className="text-xs">{r.last_restock_at ? timeAgo(r.last_restock_at) : "—"}</td>
              <td className="text-xs">{r.typical_weekday ? `${r.typical_weekday.day}s (${Math.round(r.typical_weekday.share * 100)}%)` : "—"}{r.typical_hour ? `, around ${String(r.typical_hour.hour).padStart(2, "0")}:00` : ""}</td>
              <td className="text-right tabular-nums">{r.avg_days_between_restocks !== null ? `${r.avg_days_between_restocks} d` : "—"}</td>
              <td className="text-right tabular-nums">{duration(r.avg_in_stock_minutes)}</td>
              <td className="text-xs">{!r.next_restock_estimate ? "—" : new Date(r.next_restock_estimate) > new Date() ? formatDateTime(r.next_restock_estimate)
                : <span className="text-zinc-500">was due {formatDateTime(r.next_restock_estimate)}; not seen yet</span>}</td>
              <td className="text-xs"><Badge tone={CONF[r.confidence].tone}>{CONF[r.confidence].label}</Badge>
                <div className="text-zinc-500">{r.observations} checks{r.median_check_interval_minutes !== null ? `, every ~${duration(r.median_check_interval_minutes)}` : ""}</div></td>
            </tr>
          ))}</tbody>
        </Table>
      )}
      <p className="mt-2 text-xs text-zinc-500">Times are Amsterdam time. Restocks between two checks are only noticed at the next check, so a longer check interval makes the timing less precise.</p>
    </Card>
  );
}
