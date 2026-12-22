"use client";

import { useState } from "react";
import { PriceHistoryChart, type PricePoint } from "@/components/charts";
import { Button, Card, DemoBadge, EmptyState, LoadError, Loading, PageHeader, Select, Table, StatTile } from "@/components/ui";
import { formatDate, formatMoney, timeAgo, formatPct } from "@/lib/api";
import type { Product } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { ExportButton } from "@/components/List";
import { excelDate, inEuros, useSaved } from "@/lib/list";
import { ArrowDown, ArrowUp, Tag, TrendingUp } from "lucide-react";

type History = {
  product_id: number; product: string; days: number; series: PricePoint[];
  observations: { retail: number; completed_sales: number; asking: number }; last_update: string | null;
  shops: { id: number; name: string }[]; sources: string[]; includes_demo: boolean;
};

const SOURCE_LABEL: Record<string, string> = { cardmarket: "Cardmarket", ebay: "eBay", ebay_browse: "eBay (vraagprijzen)", vinted: "Vinted", marktplaats: "Marktplaats", other: "Anders" };

/** The chart in a few numbers: how the sold price moved, and the best shop price in this period. */
function PriceFacts({ data }: { data: History }) {
  const sold = data.series.filter((r) => r.median_sale_cents !== null);
  const shop = data.series.filter((r) => r.lowest_retail_cents !== null);
  if (!sold.length && !shop.length) return null;
  const first = sold[0]?.median_sale_cents ?? null, last = sold[sold.length - 1]?.median_sale_cents ?? null;
  const change = first && last && sold.length > 1 ? (last / first - 1) * 100 : null;
  const best = shop.length ? shop.reduce((a, b) => (b.lowest_retail_cents! < a.lowest_retail_cents! ? b : a)) : null;
  const top = sold.length ? sold.reduce((a, b) => (b.median_sale_cents! > a.median_sale_cents! ? b : a)) : null;
  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <StatTile label="Laatst verkocht voor" icon={Tag} value={formatMoney(last)} hint={sold.length ? formatDate(sold[sold.length - 1].date) : "Geen verkopen in deze periode"} />
      <StatTile label="Verandering" icon={TrendingUp} value={change === null ? "—" : `${change > 0 ? "+" : ""}${formatPct(change)}`} hint="Eerste en laatste verkoop in deze periode" />
      <StatTile label="Hoogste verkoopprijs" icon={ArrowUp} value={formatMoney(top?.median_sale_cents)} hint={top ? formatDate(top.date) : undefined} />
      <StatTile label="Laagste winkelprijs" icon={ArrowDown} value={formatMoney(best?.lowest_retail_cents)} hint={best ? formatDate(best.date) : "Geen winkelprijzen in deze periode"} />
    </div>
  );
}

export default function PricesPage() {
  const { data: products } = useApi<Product[]>("/api/products");
  const [pid, setPid] = useSaved("verloop-product", "");
  const [days, setDays] = useSaved("verloop-periode", "30");
  const [shop, setShop] = useState("");
  const [source, setSource] = useState("");
  const [table, setTable] = useSaved("verloop-tabel", false);
  const selected = (products?.some((p) => String(p.id) === pid) ? pid : "") || (products?.[0]?.id?.toString() ?? "");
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
        <><PriceFacts data={data} /><Card title={data.product} subtitle={`${data.observations.completed_sales} verkopen · ${data.observations.asking} vraagprijzen · ${data.observations.retail} winkelprijzen · laatst bijgewerkt ${timeAgo(data.last_update)}`}
          action={<div className="flex flex-wrap items-center justify-end gap-2">{data.includes_demo && <DemoBadge />}<Button variant="secondary" className="!px-2 !py-1 text-xs" onClick={() => setTable(!table)}>{table ? "Toon grafiek" : "Toon tabel"}</Button>
            <ExportButton name="prijsverloop" rows={data.series} columns={[["Datum", (r) => excelDate(r.date)], ["Verkocht (midden)", (r) => inEuros(r.median_sale_cents)], ["Verkocht (gemiddeld)", (r) => inEuros(r.avg_sale_cents)],
              ["Laagste vraagprijs", (r) => inEuros(r.lowest_listing_cents)], ["Laagste winkelprijs", (r) => inEuros(r.lowest_retail_cents)], ["Verkopen", (r) => r.sales]]} /></div>}>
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
        </Card></>
      )}
    </div>
  );
}
