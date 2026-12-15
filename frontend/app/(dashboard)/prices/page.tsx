"use client";

import { useState } from "react";
import { PriceHistoryChart, type PricePoint } from "@/components/charts";
import { Alert, Button, Card, DemoBadge, EmptyState, PageHeader, Select, Table } from "@/components/ui";
import { formatDate, formatMoney, timeAgo } from "@/lib/api";
import type { Product } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type History = {
  product_id: number; product: string; days: number; series: PricePoint[];
  observations: { retail: number; completed_sales: number; asking: number }; last_update: string | null;
  shops: { id: number; name: string }[]; sources: string[]; includes_demo: boolean;
};

export default function PricesPage() {
  const { data: products } = useApi<Product[]>("/api/products");
  const [pid, setPid] = useState<string>("");
  const [days, setDays] = useState("30");
  const [shop, setShop] = useState("");
  const [source, setSource] = useState("");
  const [table, setTable] = useState(false);
  const selected = pid || (products?.[0]?.id?.toString() ?? "");
  const qs = new URLSearchParams({ days, ...(shop ? { shop_id: shop } : {}), ...(source ? { source } : {}) });
  const { data, error } = useApi<History>(selected ? `/api/prices/${selected}?${qs}` : null);

  return (
    <div className="space-y-5">
      <PageHeader title="Price History" description="Sale prices, listings and shop prices over time, per product. Days without data are left out, not filled in." />
      {products && products.length === 0 && <EmptyState>No products yet.</EmptyState>}
      {products && products.length > 0 && (
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          <Select aria-label="Product" value={selected} onChange={(e) => { setPid(e.target.value); setShop(""); setSource(""); }}>
            {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language})</option>)}
          </Select>
          <Select aria-label="Period" value={days} onChange={(e) => setDays(e.target.value)}>
            <option value="7">7 days</option><option value="30">30 days</option><option value="90">90 days</option><option value="365">1 year</option><option value="3650">All</option>
          </Select>
          <Select aria-label="Shop" value={shop} onChange={(e) => setShop(e.target.value)}>
            <option value="">All shops</option>
            {data?.shops.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </Select>
          <Select aria-label="Market source" value={source} onChange={(e) => setSource(e.target.value)}>
            <option value="">All market sources</option>
            {["cardmarket", "ebay", "ebay_browse", "vinted", "marktplaats", "other"].map((s) => <option key={s} value={s}>{s}</option>)}
          </Select>
        </div>
      )}
      {error && <Alert>{error}</Alert>}
      {data && (
        <Card title={data.product} subtitle={`${data.observations.completed_sales} sales · ${data.observations.asking} listings · ${data.observations.retail} shop prices · last update ${timeAgo(data.last_update)}`}
          action={<div className="flex items-center gap-2">{data.includes_demo && <DemoBadge />}<Button variant="secondary" className="!px-2 !py-1 text-xs" onClick={() => setTable(!table)}>{table ? "Show chart" : "Show table"}</Button></div>}>
          {data.series.length === 0 ? <EmptyState>No price data in this period.</EmptyState> : table ? (
            <Table>
              <thead><tr><th>Date</th><th className="text-right">Median sale</th><th className="text-right">Avg sale</th><th className="text-right">Lowest listing</th><th className="text-right">Lowest shop</th><th>Observations</th></tr></thead>
              <tbody>{[...data.series].reverse().map((r) => (
                <tr key={r.date}><td>{formatDate(r.date)}</td><td className="text-right tabular-nums">{formatMoney(r.median_sale_cents)}</td>
                  <td className="text-right tabular-nums">{formatMoney(r.avg_sale_cents)}</td><td className="text-right tabular-nums">{formatMoney(r.lowest_listing_cents)}</td>
                  <td className="text-right tabular-nums">{formatMoney(r.lowest_retail_cents)}</td>
                  <td className="text-xs text-zinc-500">{r.sales} sales, {r.listings} listings, {r.retail_observations} shop</td></tr>
              ))}</tbody>
            </Table>
          ) : <PriceHistoryChart data={data.series} />}
        </Card>
      )}
    </div>
  );
}
