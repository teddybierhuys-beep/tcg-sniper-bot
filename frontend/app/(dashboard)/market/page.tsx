"use client";

import { SaturationPanel } from "@/components/intel/SaturationPanel";

import { useState } from "react";
import { ExternalLink, RefreshCw, Trash2 } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, DemoBadge, EmptyState, Input, PageHeader, Select, Table } from "@/components/ui";
import { api, eurosToCents, formatDate, formatMoney, timeAgo } from "@/lib/api";
import type { MarketSummary } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type Row = MarketSummary & { product_id: number; product: string; language: string; is_monitored: boolean; is_demo: boolean };
type Obs = { id: number; source: string; kind: string; price_cents: number; shipping_cents: number | null; currency: string;
  condition: string | null; country: string | null; url: string | null; title: string | null; match_confidence: string;
  observed_at: string; notes: string | null; is_demo: boolean; editable: boolean };
type Detail = MarketSummary & { product_id: number; product: string; observations: Obs[] };
type Sources = { ebay_browse_configured: boolean; notes: Record<string, string> };

const SOURCE_LABEL: Record<string, string> = { cardmarket: "Cardmarket", ebay: "eBay", ebay_browse: "eBay (API)", vinted: "Vinted", marktplaats: "Marktplaats", other: "Other" };

function AddObservation({ productId, onAdded }: { productId: number; onAdded: () => void }) {
  const [f, setF] = useState({ source: "cardmarket", kind: "completed_sale", price: "", shipping: "", date: new Date().toISOString().slice(0, 10), url: "", country: "" });
  const [error, setError] = useState<string | null>(null);
  return (
    <form className="space-y-2 rounded-lg border border-dashed border-zinc-300 p-3 dark:border-zinc-700" onSubmit={async (e) => {
      e.preventDefault();
      const price = eurosToCents(f.price), ship = eurosToCents(f.shipping);
      if (price === null || Number.isNaN(price) || Number.isNaN(ship)) return setError("Enter prices like 89,95");
      try {
        await api(`/api/market/${productId}/observations`, { method: "POST", body: JSON.stringify({
          source: f.source, kind: f.kind, price_cents: price, shipping_cents: ship, url: f.url || null,
          country: f.country ? f.country.toUpperCase() : null, // Midday on the chosen day, but never later than now.
          observed_at: new Date(Math.min(new Date(f.date + "T12:00:00").getTime(), Date.now())).toISOString() }) });
        setF({ ...f, price: "", shipping: "", url: "" }); setError(null); onAdded();
      } catch (err) { setError(err instanceof Error ? err.message : "Could not save"); }
    }}>
      <div className="text-sm font-medium">Add a price you saw</div>
      <div className="grid gap-2 sm:grid-cols-4">
        <Select label="Source" value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })}>
          {["cardmarket", "ebay", "vinted", "marktplaats", "other"].map((s) => <option key={s} value={s}>{SOURCE_LABEL[s]}</option>)}
        </Select>
        <Select label="Type" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>
          <option value="completed_sale">Completed sale</option>
          <option value="asking">Asking price (listing)</option>
        </Select>
        <Input label="Price (€)" value={f.price} onChange={(e) => setF({ ...f, price: e.target.value })} inputMode="decimal" required />
        <Input label={f.kind === "completed_sale" ? "Sale date" : "Seen on"} type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} required />
      </div>
      <div className="grid gap-2 sm:grid-cols-[1fr_8rem_6rem]">
        <Input label="Link (optional)" type="url" value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} />
        <Input label="Shipping (€)" value={f.shipping} onChange={(e) => setF({ ...f, shipping: e.target.value })} inputMode="decimal" />
        <Input label="Country" value={f.country} maxLength={2} onChange={(e) => setF({ ...f, country: e.target.value })} placeholder="NL" />
      </div>
      <p className="text-xs text-zinc-500">Only enter prices for exactly this product (same language and variant, sealed). A completed sale is a price someone actually paid; a listing is only what a seller asks.</p>
      {error && <Alert>{error}</Alert>}
      <Button type="submit" variant="secondary">Add</Button>
    </form>
  );
}

function DetailView({ productId, sources, onChanged }: { productId: number; sources: Sources | null; onChanged: () => void }) {
  const { data, error, reload } = useApi<Detail>(`/api/market/${productId}?days=90`);
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);
  const refresh = () => { void reload(); onChanged(); };
  if (error) return <Alert>{error}</Alert>;
  if (!data) return <p className="text-sm text-zinc-500">Loading…</p>;
  const s = data.completed_sales, a = data.asking;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
          <div className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Completed sales (90 days)</div>
          {s ? <dl className="mt-1 grid grid-cols-2 text-sm"><dt>Median</dt><dd className="font-semibold">{formatMoney(s.median_cents)}</dd>
            <dt>Average</dt><dd>{formatMoney(s.average_cents)}</dd><dt>Range</dt><dd>{formatMoney(s.lowest_cents)} – {formatMoney(s.highest_cents)}</dd>
            <dt>Sales</dt><dd>{s.count}</dd></dl> : <p className="mt-1 text-sm text-zinc-500">No verified sales recorded.</p>}
        </div>
        <div className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
          <div className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Asking prices (90 days)</div>
          {a ? <dl className="mt-1 grid grid-cols-2 text-sm"><dt>Lowest</dt><dd className="font-semibold">{formatMoney(a.lowest_cents)}</dd>
            <dt>Highest</dt><dd>{formatMoney(a.highest_cents)}</dd><dt>Median</dt><dd>{formatMoney(a.median_cents)}</dd>
            <dt>Listings seen</dt><dd>{a.count}</dd></dl> : <p className="mt-1 text-sm text-zinc-500">No listings recorded.</p>}
          <p className="mt-1 text-[11px] text-zinc-500">Asking prices are not sales and are never used as resale value.</p>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" disabled={!sources?.ebay_browse_configured} className="flex items-center gap-1.5" onClick={async () => {
          try {
            const r = await api<{ method: string; listings_found: number; new_listings_stored: number }>(`/api/market/${productId}/refresh`, { method: "POST" });
            setMsg({ kind: "success", text: `eBay: ${r.listings_found} listings via ${r.method}; ${r.new_listings_stored} new stored.` }); refresh();
          } catch (e) { setMsg({ kind: "error", text: e instanceof Error ? e.message : "Failed" }); }
        }}><RefreshCw size={14} /> Fetch eBay listings</Button>
        {!sources?.ebay_browse_configured && <span className="text-xs text-zinc-500">eBay is not connected. Enter the prices you see below.</span>}
      </div>
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      <AddObservation productId={productId} onAdded={refresh} />
      <div>
        <div className="mb-1 text-sm font-medium">Observations</div>
        {data.observations.length === 0 ? <p className="text-sm text-zinc-500">None yet.</p> : (
          <ul className="max-h-80 divide-y divide-zinc-100 overflow-y-auto dark:divide-zinc-800">
            {data.observations.map((o) => (
              <li key={o.id} className={`flex flex-wrap items-center gap-2 py-1.5 text-sm ${o.match_confidence === "rejected" ? "opacity-50" : ""}`}>
                {o.is_demo && <DemoBadge />}
                <Badge tone={o.kind === "completed_sale" ? "green" : "gray"}>{o.kind === "completed_sale" ? "Sale" : "Asking"}</Badge>
                <span className="font-medium tabular-nums">{formatMoney(o.price_cents, o.currency)}</span>
                <span className="text-xs text-zinc-500">{SOURCE_LABEL[o.source] ?? o.source} · {formatDate(o.observed_at)}{o.country ? ` · ${o.country}` : ""}</span>
                {o.title && <span className="truncate text-xs text-zinc-500">“{o.title}”</span>}
                {o.match_confidence === "keyword" && <Badge tone="amber" title="Found by name search. Check it is exactly this product.">needs review</Badge>}
                <div className="flex-1" />
                {o.url && <a href={o.url} target="_blank" rel="noopener noreferrer" className="text-blue-600 dark:text-blue-400" aria-label="Open listing"><ExternalLink size={14} /></a>}
                {o.match_confidence === "keyword" && o.editable && <>
                  <button className="text-xs text-green-700 hover:underline dark:text-green-400" onClick={async () => { await api(`/api/market/observations/${o.id}`, { method: "PATCH", body: JSON.stringify({ match_confidence: "verified" }) }); refresh(); }}>Same product</button>
                  <button className="text-xs text-red-700 hover:underline dark:text-red-400" onClick={async () => { await api(`/api/market/observations/${o.id}`, { method: "PATCH", body: JSON.stringify({ match_confidence: "rejected" }) }); refresh(); }}>Not this</button>
                </>}
                {o.editable && <button aria-label="Delete observation" className="text-zinc-400 hover:text-red-600" onClick={async () => { await api(`/api/market/observations/${o.id}`, { method: "DELETE" }); refresh(); }}><Trash2 size={13} /></button>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

export default function MarketPage() {
  const [days, setDays] = useState("30");
  const { data, error, reload } = useApi<Row[]>(`/api/market?days=${days}`);
  const { data: sources } = useApi<Sources>("/api/market/sources");
  const [open, setOpen] = useState<Row | null>(null);
  return (
    <div className="space-y-5">
      <PageHeader title="Market Intelligence"
        description="What these products actually sell for. Completed sales and asking prices are kept strictly apart, and only verified matches of the exact product count."
        actions={<div className="w-36"><Select aria-label="Period" value={days} onChange={(e) => setDays(e.target.value)}>
          <option value="7">Last 7 days</option><option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="365">Last year</option>
        </Select></div>} />
      {sources && (
        <Alert kind="info">
          Data sources: Cardmarket has no open API for new users and eBay&apos;s sold-price API is restricted, so <strong>sold prices are entered by you</strong>.
          {sources.ebay_browse_configured ? " eBay current listings can be fetched automatically." : " eBay current listings can be fetched automatically once eBay API keys are set."}
        </Alert>
      )}
      {error && <Alert>{error}</Alert>}
      {data && data.length === 0 && <EmptyState>No products yet.</EmptyState>}
      {data && data.length > 0 && (
        <Table>
          <thead><tr><th>Product</th><th className="text-right">Median sale</th><th>Sales</th><th className="text-right">Lowest asking</th><th>Listings</th><th>Volatility</th><th>Sources</th><th>Latest data</th></tr></thead>
          <tbody>
            {data.map((r) => (
              <tr key={r.product_id} onClick={() => setOpen(r)} className="cursor-pointer hover:bg-zinc-50 dark:hover:bg-zinc-800/40">
                <td><div className="flex items-center gap-1.5 font-medium">{(r.is_demo || r.includes_demo) && <DemoBadge />}{r.product}</div><div className="text-xs text-zinc-500">{r.language}</div></td>
                <td className="text-right font-semibold tabular-nums">{formatMoney(r.completed_sales?.median_cents)}</td>
                <td>{r.completed_sales?.count ?? 0}</td>
                <td className="text-right tabular-nums">{formatMoney(r.asking?.lowest_cents)}</td>
                <td>{r.latest_listing_stats?.listing_count ?? r.asking?.count ?? 0}</td>
                <td>{r.completed_sales?.volatility_pct != null ? `${r.completed_sales.volatility_pct}%` : "—"}</td>
                <td className="text-xs">{r.sources.map((s) => SOURCE_LABEL[s] ?? s).join(", ") || "—"}{r.has_unverified && <div><Badge tone="amber">to review</Badge></div>}</td>
                <td className="text-xs">{r.last_observation_at ? timeAgo(r.last_observation_at) : "no data"}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
      <SaturationPanel />
      {open && (
        <Modal title={`Market: ${open.product}`} wide onClose={() => setOpen(null)}>
          <DetailView productId={open.product_id} sources={sources} onChanged={() => void reload()} />
        </Modal>
      )}
    </div>
  );
}
