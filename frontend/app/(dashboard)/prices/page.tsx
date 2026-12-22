"use client";

import { useState } from "react";
import { PriceHistoryChart, type PricePoint } from "@/components/charts";
import { Button, Card, DemoBadge, EmptyState, LoadError, Loading, PageHeader, Select, Table } from "@/components/ui";
import { formatDate, formatMoney, timeAgo } from "@/lib/api";
import type { Product } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type History = {
  product_id: number; product: string; days: number; series: PricePoint[];
  observations: { retail: number; completed_sales: number; asking: number }; last_update: string | null;
  shops: { id: number; name: string }[]; sources: string[]; includes_demo: boolean;
};

const SOURCE_LABEL: Record<string, string> = { cardmarket: "Cardmarket", ebay: "eBay", ebay_browse: "eBay (vraagprijzen)", vinted: "Vinted", marktplaats: "Marktplaats", other: "Anders" };

export default function PricesPage() {
  const { data: products } = useApi<Product[]>("/api/products");
  const [pid, setPid] = useState<string>("");
  const [days, setDays] = useState("30");
  const [shop, setShop] = useState("");
  const [source, setSource] = useState("");
  const [table, setTable] = useState(false);
  const selected = pid || (products?.[0]?.id?.toString() ?? "");
  const qs = new URLSearchParams({ days, ...(shop ? { shop_id: shop } : {}), ...(source ? { source } : {}) });
  const { data, error, reload } = useApi<History>(selected ? `/api/prices/${selected}?${qs}` : null);

  return (
    <div className="space-y-5">
      <PageHeader title="Prijsverloop" description="Verkoopprijzen, vraagprijzen en winkelprijzen door de tijd. Dagen zonder gegevens blijven leeg." />
      {products && products.length === 0 && <EmptyState>Nog geen producten.</EmptyState>}
      {products && products.length > 0 && (
        <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
          <Select aria-label="Product" value={selected} onChange={(e) => { setPid(e.target.value); setShop(""); setSource(""); }}>
            {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language})</option>)}
          </Select>
          <Select aria-label="Periode" value={days} onChange={(e) => setDays(e.target.value)}>
            <option value="7">7 dagen</option><option value="30">30 dagen</option><option value="90">90 dagen</option><option value="365">1 jaar</option><option value="3650">Alles</option>
          </Select>
          <Select aria-label="Winkel" value={shop} onChange={(e) => setShop(e.target.value)}>
            <option value="">Alle winkels</option>
            {data?.shops.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </Select>
          <Select aria-label="Bron" value={source} onChange={(e) => setSource(e.target.value)}>
            <option value="">Alle bronnen</option>
            {["cardmarket", "ebay", "ebay_browse", "vinted", "marktplaats", "other"].map((s) => <option key={s} value={s}>{SOURCE_LABEL[s]}</option>)}
          </Select>
        </div>
      )}
      {error && <LoadError text={error} retry={reload} />}
      {selected && !data && !error && <Loading rows={2} />}
      {data && (
        <Card title={data.product} subtitle={`${data.observations.completed_sales} verkopen · ${data.observations.asking} vraagprijzen · ${data.observations.retail} winkelprijzen · laatst bijgewerkt ${timeAgo(data.last_update)}`}
          action={<div className="flex items-center gap-2">{data.includes_demo && <DemoBadge />}<Button variant="secondary" className="!px-2 !py-1 text-xs" onClick={() => setTable(!table)}>{table ? "Toon grafiek" : "Toon tabel"}</Button></div>}>
          {data.series.length === 0 ? <EmptyState>Geen prijzen in deze periode.</EmptyState> : table ? (
            <Table>
              <thead><tr><th>Datum</th><th className="text-right">Verkocht (midden)</th><th className="text-right">Verkocht (gem.)</th><th className="text-right">Laagste vraagprijs</th><th className="text-right">Laagste winkelprijs</th><th>Gebaseerd op</th></tr></thead>
              <tbody>{[...data.series].reverse().map((r) => (
                <tr key={r.date}><td>{formatDate(r.date)}</td><td className="text-right tabular-nums">{formatMoney(r.median_sale_cents)}</td>
                  <td className="text-right tabular-nums">{formatMoney(r.avg_sale_cents)}</td><td className="text-right tabular-nums">{formatMoney(r.lowest_listing_cents)}</td>
                  <td className="text-right tabular-nums">{formatMoney(r.lowest_retail_cents)}</td>
                  <td className="text-xs text-zinc-500">{r.sales} verkopen, {r.listings} vraagprijzen, {r.retail_observations} winkelprijzen</td></tr>
              ))}</tbody>
            </Table>
          ) : <PriceHistoryChart data={data.series} />}
        </Card>
      )}
    </div>
  );
}
