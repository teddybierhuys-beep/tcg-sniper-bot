"use client";

import { Badge, Card, DemoBadge, EmptyState, Table } from "@/components/ui";
import { formatDateTime, parseTime, timeAgo } from "@/lib/api";
import { useApi } from "@/lib/useApi";

type Restock = {
  product_id: number; product: string; language: string; shop_id: number; shop: string; observations: number;
  current_status: string; restock_count: number; last_restock_at: string | null; median_check_interval_minutes: number | null;
  avg_days_between_restocks: number | null; typical_weekday: { day: string; share: number } | null;
  typical_hour: { hour: number; share: number } | null; avg_in_stock_minutes: number | null; next_restock_estimate: string | null;
  confidence: "none" | "too_little_data" | "low" | "medium"; is_demo: boolean;
};

const DAYS: Record<string, string> = { Monday: "maandag", Tuesday: "dinsdag", Wednesday: "woensdag", Thursday: "donderdag", Friday: "vrijdag", Saturday: "zaterdag", Sunday: "zondag" };const CONF: Record<Restock["confidence"], { label: string; tone: "gray" | "amber" | "blue" }> = {
  none: { label: "nog niet gezien", tone: "gray" }, too_little_data: { label: "te weinig gegevens", tone: "gray" },
  low: { label: "grove schatting", tone: "amber" }, medium: { label: "redelijk zeker", tone: "blue" },
};

const duration = (m: number | null) => m === null ? "—" : m < 120 ? `${m} min` : m < 2880 ? `${Math.round(m / 60)} uur` : `${Math.round(m / 1440)} dagen`;

export function RestockPanel() {
  const { data } = useApi<Restock[]>("/api/intel/restocks");
  return (
    <Card title="Wanneer komt er nieuwe voorraad?" subtitle="De app zoekt patronen in eerdere controles. Daar zijn minstens 3 aanvullingen voor nodig, en het blijft een schatting.">
      {data && data.length === 0 && <EmptyState>Nog geen voorraadgeschiedenis.</EmptyState>}
      {data && data.length > 0 && (
        <Table>
          <thead><tr><th>Product</th><th>Winkel</th><th className="text-right">Aangevuld</th><th>Laatste keer</th><th>Meestal op</th><th className="text-right">Elke</th><th className="text-right">Blijft liggen</th><th>Volgende keer (schatting)</th><th>Hoe zeker?</th></tr></thead>
          <tbody>{data.map((r) => (
            <tr key={`${r.product_id}-${r.shop_id}`}>
              <td><span className="font-medium">{r.product}</span> <span className="text-xs text-zinc-500">({r.language})</span> {r.is_demo && <DemoBadge />}</td>
              <td>{r.shop}</td>
              <td className="text-right tabular-nums">{r.restock_count}</td>
              <td className="text-xs">{r.last_restock_at ? timeAgo(r.last_restock_at) : "—"}</td>
              <td className="text-xs">{r.typical_weekday ? `${DAYS[r.typical_weekday.day] ?? r.typical_weekday.day} (${Math.round(r.typical_weekday.share * 100)}%)` : "—"}{r.typical_hour ? `, rond ${String(r.typical_hour.hour).padStart(2, "0")}:00` : ""}</td>
              <td className="text-right tabular-nums">{r.avg_days_between_restocks !== null ? `${r.avg_days_between_restocks} dagen` : "—"}</td>
              <td className="text-right tabular-nums">{duration(r.avg_in_stock_minutes)}</td>
              <td className="text-xs">{!r.next_restock_estimate ? "—" : parseTime(r.next_restock_estimate) > new Date() ? formatDateTime(r.next_restock_estimate)
                : <span className="text-zinc-500">verwacht op {formatDateTime(r.next_restock_estimate)}, nog niet gezien</span>}</td>
              <td className="text-xs"><Badge tone={CONF[r.confidence].tone}>{CONF[r.confidence].label}</Badge>
                <div className="text-zinc-500">{r.observations} controles{r.median_check_interval_minutes !== null ? `, ongeveer elke ${duration(r.median_check_interval_minutes)}` : ""}</div></td>
            </tr>
          ))}</tbody>
        </Table>
      )}
      <p className="mt-2 text-xs text-zinc-500">Tijden zijn Nederlandse tijd. Hoe vaker er wordt gecontroleerd, hoe preciezer het moment.</p>
    </Card>
  );
}
