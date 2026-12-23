"use client";

import { SaturationPanel } from "@/components/intel/SaturationPanel";

import { useState, useMemo } from "react";
import { ExternalLink, RefreshCw, Trash2 } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, DemoBadge, EmptyState, Input, LoadError, Loading, PageHeader, Select, Table, Checkbox } from "@/components/ui";
import { api, eurosToCents, formatDate, formatMoney, formatPct, timeAgo, isoToLocalInput, parseTime } from "@/lib/api";
import type { MarketSummary } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { confirmAction, toast } from "@/lib/feedback";
import { ExportButton, FilterSummary, SearchBox, SortSelect, SortTh } from "@/components/List";
import { excelDate, inEuros, matches, useSaved, useSort } from "@/lib/list";

type Row = MarketSummary & { product_id: number; product: string; language: string; is_monitored: boolean; is_demo: boolean };
type Obs = { id: number; source: string; kind: string; price_cents: number; shipping_cents: number | null; currency: string;
  condition: string | null; country: string | null; url: string | null; title: string | null; match_confidence: string;
  observed_at: string; notes: string | null; is_demo: boolean; editable: boolean };
type Detail = MarketSummary & { product_id: number; product: string; observations: Obs[] };
type Sources = { ebay_browse_configured: boolean; notes: Record<string, string> };

const SOURCE_LABEL: Record<string, string> = { cardmarket: "Cardmarket", ebay: "eBay", ebay_browse: "eBay (API)", vinted: "Vinted", marktplaats: "Marktplaats", other: "Anders" };

const LAST_SOURCE = "lt-last-source";
function lastSource(): string {
  try { return localStorage.getItem(LAST_SOURCE) ?? "cardmarket"; } catch { return "cardmarket"; }
}

function AddObservation({ productId, onAdded }: { productId: number; onAdded: () => void }) {
  const [f, setF] = useState({ source: lastSource(), kind: "completed_sale", price: "", shipping: "", date: isoToLocalInput(new Date().toISOString()).slice(0, 10), url: "", country: "" });
  const [error, setError] = useState<string | null>(null);
  return (
    <form className="space-y-2 rounded-lg border border-dashed border-zinc-300 p-3 dark:border-zinc-700" onSubmit={async (e) => {
      e.preventDefault();
      const price = eurosToCents(f.price), ship = eurosToCents(f.shipping);
      if (price === null || Number.isNaN(price) || Number.isNaN(ship)) return setError("Vul prijzen in zoals 89,95");
      try {
        await api(`/api/market/${productId}/observations`, { method: "POST", body: JSON.stringify({
          source: f.source, kind: f.kind, price_cents: price, shipping_cents: ship, url: f.url || null,
          country: f.country ? f.country.toUpperCase() : null, // Midday on the chosen day, but never later than now.
          observed_at: new Date(Math.min(new Date(f.date + "T12:00:00").getTime(), Date.now())).toISOString() }) });
        setF({ ...f, price: "", shipping: "", url: "" }); setError(null); toast("Prijs toegevoegd."); onAdded();
        try { localStorage.setItem(LAST_SOURCE, f.source); } catch { /* private mode */ }
      } catch (err) { setError(err instanceof Error ? err.message : "Opslaan is niet gelukt"); }
    }}>
      <div className="text-sm font-medium">Voeg een prijs toe die je hebt gezien</div>
      <div className="grid gap-2 sm:grid-cols-4">
        <Select label="Bron" value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })}>
          {["cardmarket", "ebay", "vinted", "marktplaats", "other"].map((s) => <option key={s} value={s}>{SOURCE_LABEL[s]}</option>)}
        </Select>
        <Select label="Soort" value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>
          <option value="completed_sale">Verkocht</option>
          <option value="asking">Vraagprijs (te koop)</option>
        </Select>
        <Input label="Prijs (€)" value={f.price} onChange={(e) => setF({ ...f, price: e.target.value })} inputMode="decimal" required />
        <Input label={f.kind === "completed_sale" ? "Verkocht op" : "Gezien op"} type="date" max={isoToLocalInput(new Date().toISOString()).slice(0, 10)} value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} required />
      </div>
      <div className="grid gap-2 sm:grid-cols-[1fr_8rem_6rem]">
        <Input label="Link (mag leeg)" type="url" value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} />
        <Input label="Verzending (€)" value={f.shipping} onChange={(e) => setF({ ...f, shipping: e.target.value })} inputMode="decimal" />
        <Input label="Land" value={f.country} maxLength={2} onChange={(e) => setF({ ...f, country: e.target.value })} placeholder="NL" />
      </div>
      <p className="text-xs text-zinc-500">Vul alleen prijzen in van precies dit product (zelfde taal en variant, dicht). Verkocht is wat iemand echt betaalde; een vraagprijs is alleen wat een verkoper vraagt.</p>
      {error && <Alert>{error}</Alert>}
      <Button type="submit" variant="secondary">Toevoegen</Button>
    </form>
  );
}

function DetailView({ productId, sources, onChanged }: { productId: number; sources: Sources | null; onChanged: () => void }) {
  const { data, error, reload } = useApi<Detail>(`/api/market/${productId}?days=90`);
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);
  const refresh = () => { void reload(); onChanged(); };
  if (error && !data) return <LoadError text={error} retry={reload} />;
  if (!data) return <Loading />;
  const s = data.completed_sales, a = data.asking;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
          <div className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Verkocht (90 dagen)</div>
          {s ? <dl className="mt-1 grid grid-cols-2 text-sm"><dt>Middelste prijs</dt><dd className="font-semibold">{formatMoney(s.median_cents)}</dd>
            <dt>Gemiddeld</dt><dd>{formatMoney(s.average_cents)}</dd><dt>Laagste tot hoogste</dt><dd>{formatMoney(s.lowest_cents)} – {formatMoney(s.highest_cents)}</dd>
            <dt>Verkopen</dt><dd>{s.count}</dd></dl> : <p className="mt-1 text-sm text-zinc-500">Nog geen verkopen bekend.</p>}
        </div>
        <div className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
          <div className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Vraagprijzen (90 dagen)</div>
          {a ? <dl className="mt-1 grid grid-cols-2 text-sm"><dt>Laagste</dt><dd className="font-semibold">{formatMoney(a.lowest_cents)}</dd>
            <dt>Hoogste</dt><dd>{formatMoney(a.highest_cents)}</dd><dt>Middelste prijs</dt><dd>{formatMoney(a.median_cents)}</dd>
            <dt>Advertenties gezien</dt><dd>{a.count}</dd></dl> : <p className="mt-1 text-sm text-zinc-500">Nog geen advertenties bekend.</p>}
          <p className="mt-1 text-[11px] text-zinc-500">Een vraagprijs is geen verkoop en telt nooit mee als verkoopwaarde.</p>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" disabled={!sources?.ebay_browse_configured} className="flex items-center gap-1.5" onClick={async () => {
          try {
            const r = await api<{ method: string; listings_found: number; new_listings_stored: number }>(`/api/market/${productId}/refresh`, { method: "POST" });
            setMsg({ kind: "success", text: `eBay: ${r.listings_found} advertenties gevonden, ${r.new_listings_stored} nieuw opgeslagen.` }); refresh();
          } catch (e) { setMsg({ kind: "error", text: e instanceof Error ? e.message : "Dat is niet gelukt" }); }
        }}><RefreshCw size={14} /> eBay ophalen</Button>
        {!sources?.ebay_browse_configured && <span className="text-xs text-zinc-500">eBay is niet gekoppeld. Vul hieronder de prijzen in die je ziet.</span>}
      </div>
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      <AddObservation productId={productId} onAdded={refresh} />
      <div>
        <div className="mb-1 text-sm font-medium">Alle prijzen</div>
        {data.observations.length === 0 ? <p className="text-sm text-zinc-500">Nog geen prijzen.</p> : (
          <ul className="max-h-80 divide-y divide-zinc-100 overflow-y-auto dark:divide-zinc-800">
            {data.observations.map((o) => (
              <li key={o.id} className={`flex flex-wrap items-center gap-2 py-1.5 text-sm ${o.match_confidence === "rejected" ? "opacity-50" : ""}`}>
                {o.is_demo && <DemoBadge />}
                <Badge tone={o.kind === "completed_sale" ? "green" : "gray"}>{o.kind === "completed_sale" ? "Verkocht" : "Vraagprijs"}</Badge>
                <span className="font-medium tabular-nums">{formatMoney(o.price_cents, o.currency)}</span>
                <span className="text-xs text-zinc-500">{SOURCE_LABEL[o.source] ?? o.source} · {formatDate(o.observed_at)}{o.country ? ` · ${o.country}` : ""}</span>
                {o.title && <span className="truncate text-xs text-zinc-500">“{o.title}”</span>}
                {o.match_confidence === "keyword" && <Badge tone="amber" title="Gevonden op naam. Kijk of het precies dit product is.">even nakijken</Badge>}
                <div className="flex-1" />
                {o.url && <a href={o.url} target="_blank" rel="noopener noreferrer" className="text-blue-600 dark:text-blue-400" aria-label="Advertentie openen"><ExternalLink size={14} /></a>}
                {o.match_confidence === "keyword" && o.editable && <>
                  <button className="text-xs text-green-700 hover:underline dark:text-green-400" onClick={async () => { await api(`/api/market/observations/${o.id}`, { method: "PATCH", body: JSON.stringify({ match_confidence: "verified" }) }); refresh(); }}>Klopt</button>
                  <button className="text-xs text-red-700 hover:underline dark:text-red-400" onClick={async () => { await api(`/api/market/observations/${o.id}`, { method: "PATCH", body: JSON.stringify({ match_confidence: "rejected" }) }); refresh(); }}>Klopt niet</button>
                </>}
                {o.editable && <button aria-label="Prijs verwijderen" className="text-zinc-400 hover:text-red-600" onClick={async () => { if (!(await confirmAction("Deze prijs verwijderen?"))) return; await api(`/api/market/observations/${o.id}`, { method: "DELETE" }); refresh(); }}><Trash2 size={13} /></button>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

export default function MarketPage() {
  const [days, setDays] = useSaved("markt-periode", "30");
  const [query, setQuery] = useSaved("markt-zoek", "");
  const [missing, setMissing] = useState(false);
  const { data, error, reload } = useApi<Row[]>(`/api/market?days=${days}`);
  const { data: sources } = useApi<Sources>("/api/market/sources");
  const [open, setOpen] = useState<Row | null>(null);
  const without = (data ?? []).filter((r) => !r.completed_sales).length;
  const found = useMemo(() => (data ?? []).filter((r) => (!missing || !r.completed_sales) && matches(query, r.product, r.language)), [data, query, missing]);
  const [rows, sort] = useSort("markt", found, {
    product: (r) => r.product, sold: (r) => r.completed_sales?.median_cents, count: (r) => r.completed_sales?.count ?? 0, asking: (r) => r.asking?.lowest_cents,
    ads: (r) => r.latest_listing_stats?.listing_count ?? r.asking?.count ?? 0, swing: (r) => r.completed_sales?.volatility_pct, last: (r) => (r.last_observation_at ? parseTime(r.last_observation_at).getTime() : null),
  });
  return (
    <div className="space-y-5">
      <PageHeader title="Marktprijzen"
        description="Waar producten echt voor verkocht worden. Verkopen en vraagprijzen staan los van elkaar. Klik op een product om prijzen toe te voegen."
        actions={<div className="w-36"><Select aria-label="Periode" value={days} onChange={(e) => setDays(e.target.value)}>
          <option value="7">7 dagen</option><option value="30">30 dagen</option><option value="90">90 dagen</option><option value="365">1 jaar</option>
        </Select></div>} />
      {sources && (
        <Alert kind="info">
          Cardmarket en eBay geven verkochte prijzen niet automatisch door. <strong>Vul verkochte prijzen dus zelf in.</strong>
          {sources.ebay_browse_configured ? " Vraagprijzen van eBay haalt de app wel op." : ""}
        </Alert>
      )}
      {error && <LoadError text={error} retry={reload} />}
      {!data && !error && <Loading />}
      {data && data.length === 0 && <EmptyState>Nog geen producten.</EmptyState>}
      {data && data.length > 0 && <>
        <div className="flex flex-wrap items-center gap-2">
          <SearchBox value={query} onChange={setQuery} placeholder="Product…" className="w-full sm:w-64" />
          <SortSelect sort={sort} options={[["sold", true, "Hoogste prijs"], ["count", true, "Meeste verkopen"], ["last", false, "Langst niet bijgewerkt"], ["product", false, "Naam A-Z"]]} />
          <div className="hidden flex-1 sm:block" />
          <ExportButton name="marktprijzen" rows={rows} columns={[
            ["Product", (r) => r.product], ["Taal", (r) => r.language], ["Verkocht voor (midden)", (r) => inEuros(r.completed_sales?.median_cents)], ["Gemiddeld", (r) => inEuros(r.completed_sales?.average_cents)],
            ["Verkopen", (r) => r.completed_sales?.count ?? 0], ["Laagste vraagprijs", (r) => inEuros(r.asking?.lowest_cents)], ["Schommeling %", (r) => r.completed_sales?.volatility_pct],
            ["Laatst bekend", (r) => (r.last_observation_at ? excelDate(r.last_observation_at) : "")]]} />
        </div>
        {without > 0 && <Checkbox label={`Alleen producten zonder verkoopprijs (${without})`} checked={missing} onChange={(e) => setMissing(e.target.checked)} />}
        <FilterSummary shown={rows.length} total={data.length} one="product" many="producten" clear={query || missing ? () => { setQuery(""); setMissing(false); } : undefined} />
      </>}
      {rows.length > 0 && (
        <Table>
          <thead><tr><SortTh by="product" sort={sort}>Product</SortTh><SortTh by="sold" sort={sort} right>Verkocht voor</SortTh><SortTh by="count" sort={sort}>Verkopen</SortTh><SortTh by="asking" sort={sort} right>Laagste vraagprijs</SortTh><SortTh by="ads" sort={sort}>Advertenties</SortTh><SortTh by="swing" sort={sort}>Schommeling</SortTh><th>Bronnen</th><SortTh by="last" sort={sort}>Laatst bekend</SortTh></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.product_id} tabIndex={0} onKeyDown={(e) => { if (e.key === "Enter") setOpen(r); }} onClick={() => setOpen(r)} className="cursor-pointer hover:bg-zinc-50 dark:hover:bg-zinc-800/40">
                <td><div className="flex items-center gap-1.5 font-medium">{(r.is_demo || r.includes_demo) && <DemoBadge />}{r.product}</div><div className="text-xs text-zinc-500">{r.language}</div></td>
                <td className="text-right font-semibold tabular-nums">{formatMoney(r.completed_sales?.median_cents)}</td>
                <td>{r.completed_sales?.count ?? 0}</td>
                <td className="text-right tabular-nums">{formatMoney(r.asking?.lowest_cents)}</td>
                <td>{r.latest_listing_stats?.listing_count ?? r.asking?.count ?? 0}</td>
                <td>{r.completed_sales?.volatility_pct != null ? `${formatPct(r.completed_sales.volatility_pct)}` : "—"}</td>
                <td className="text-xs">{r.sources.map((s) => SOURCE_LABEL[s] ?? s).join(", ") || "—"}{r.has_unverified && <div><Badge tone="amber">nakijken</Badge></div>}</td>
                <td className="text-xs">{r.last_observation_at ? timeAgo(r.last_observation_at) : "geen gegevens"}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
      <SaturationPanel />
      {open && (
        <Modal title={`Prijzen: ${open.product}`} wide onClose={() => setOpen(null)}>
          <DetailView productId={open.product_id} sources={sources} onChanged={() => void reload()} />
        </Modal>
      )}
    </div>
  );
}
