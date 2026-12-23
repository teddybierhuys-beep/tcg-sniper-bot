"use client";

import { useState } from "react";
import { ExternalLink, Trash2 } from "lucide-react";
import { Alert, Badge, Button, DemoBadge, Input, Select } from "@/components/ui";
import { api, eurosToCents, formatMoney, timeAgo } from "@/lib/api";
import type { Product, Shop, Watchlist } from "@/lib/types";
import { confirmAction } from "@/lib/feedback";

/** The shop a pasted link belongs to, so nobody has to pick it from the list. */
function shopOf(link: string, shops: Shop[]): Shop | undefined {
  const name = (u: string) => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return ""; } };
  const page = name(link.trim());
  return page ? shops.find((s) => { const site = name(s.website); return site && (page === site || page.endsWith(`.${site}`)); }) : undefined;
}

const METHOD: Record<string, string> = { official_api: "officiële koppeling", product_feed: "productlijst", public_page: "automatisch", manual: "met de hand", unsupported: "niet automatisch" };
const STOCK_LABEL: Record<string, { text: string; tone: "green" | "red" | "blue" | "gray" }> = {
  in_stock: { text: "Op voorraad", tone: "green" }, out_of_stock: { text: "Uitverkocht", tone: "red" },
  preorder: { text: "Pre-order", tone: "blue" }, unknown: { text: "Onbekend", tone: "gray" },
};

function ManualCheck({ w, onDone }: { w: Watchlist; onDone: () => void }) {
  const [status, setStatus] = useState("in_stock");
  const [price, setPrice] = useState("");
  const [error, setError] = useState<string | null>(null);
  async function save() {
    const cents = eurosToCents(price);
    if (Number.isNaN(cents)) return setError("Vul de prijs in zoals 54,99");
    try {
      await api(`/api/watchlists/${w.id}/manual-check`, { method: "POST", body: JSON.stringify({ stock_status: status, price_cents: cents }) });
      setPrice("");
      setError(null);
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Opslaan is niet gelukt");
    }
  }
  return (
    <div className="mt-2 flex flex-wrap items-end gap-2">
      <div className="w-36"><Select aria-label="Voorraad" value={status} onChange={(e) => setStatus(e.target.value)}>
        <option value="in_stock">Op voorraad</option><option value="out_of_stock">Uitverkocht</option>
        <option value="preorder">Pre-order</option><option value="unknown">Onbekend</option>
      </Select></div>
      <div className="w-28"><input aria-label="Prijs in euro" placeholder="Prijs €" value={price} onChange={(e) => setPrice(e.target.value)} inputMode="decimal"
        className="w-full rounded-md border border-zinc-300 bg-white px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-950" /></div>
      <Button type="button" variant="secondary" onClick={() => void save()}>Vastleggen</Button>
      {error && <span className="text-xs text-red-600">{error}</span>}
    </div>
  );
}

export function ShopLinks({ product, shops, onChange }: { product: Product; shops: Shop[]; onChange: () => void }) {
  const [shopId, setShopId] = useState("");
  const [url, setUrl] = useState("");
  const [limit, setLimit] = useState("");
  const [error, setError] = useState<string | null>(null);
  const linked = new Set(product.watchlists.map((w) => w.shop_id));

  async function add(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api(`/api/products/${product.id}/watchlists`, {
        method: "POST",
        body: JSON.stringify({ shop_id: Number(shopId), product_url: url || null, max_per_order: limit ? Number(limit) : null }),
      });
      setShopId(""); setUrl(""); setLimit(""); setError(null);
      onChange();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Toevoegen is niet gelukt");
    }
  }

  async function remove(w: Watchlist) {
    if (!(await confirmAction(`${w.shop_name} bij dit product weghalen?`, { yes: "Weghalen" }))) return;
    await api(`/api/watchlists/${w.id}`, { method: "DELETE" });
    onChange();
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-zinc-500">
        Welke winkels verkopen dit product? Winkels die het toestaan, controleert de app vanzelf zodra je de link van de
        productpagina plakt. Bij andere winkels open je de link zelf en bewaar je wat je ziet met “Vastleggen”.
      </p>
      {product.watchlists.length === 0 && <p className="text-sm text-zinc-500">Nog geen winkels gekoppeld.</p>}
      <ul className="space-y-3">
        {product.watchlists.map((w) => (
          <li key={w.id} className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium">{w.shop_name}</span>
              <Badge tone={w.is_active ? "green" : "gray"}>{w.is_active ? "volgt" : "uit"}</Badge>
              <Badge>{METHOD[w.shop_monitoring_method] ?? w.shop_monitoring_method}</Badge>
              {w.max_per_order && <Badge tone="amber">max {w.max_per_order} per bestelling</Badge>}
              <div className="flex-1" />
              {w.product_url && (
                <a href={w.product_url} target="_blank" rel="noopener noreferrer" className="flex items-center gap-1 text-sm text-blue-600 hover:underline dark:text-blue-400">
                  Open productpagina <ExternalLink size={13} />
                </a>
              )}
              <button onClick={() => void remove(w)} className="p-1 text-zinc-500 hover:text-red-600" aria-label={`${w.shop_name} weghalen`}><Trash2 size={15} /></button>
            </div>
            <div className="mt-1 text-xs text-zinc-500">
              {w.last_check ? (
                <span className="flex flex-wrap items-center gap-1.5">
                  {w.last_check.is_demo && <DemoBadge />}
                  Laatste controle {timeAgo(w.last_check.observed_at)} ({w.last_check.source === "manual" ? "zelf gedaan" : "automatisch"}):
                  <Badge tone={STOCK_LABEL[w.last_check.stock_status]?.tone ?? "gray"}>{STOCK_LABEL[w.last_check.stock_status]?.text ?? w.last_check.stock_status}</Badge>
                  {formatMoney(w.last_check.price_cents)}
                </span>
              ) : "Nog nooit gecontroleerd"}
            </div>
            <ManualCheck w={w} onDone={onChange} />
          </li>
        ))}
      </ul>
      <form onSubmit={add} className="space-y-2 rounded-lg border border-dashed border-zinc-300 p-3 dark:border-zinc-700">
        <div className="text-sm font-medium">Winkel koppelen: plak de link, de winkel wordt vanzelf gekozen</div>
        <div className="grid gap-2 sm:grid-cols-[2fr_1fr_8rem]">
          <Input label="" aria-label="Link naar de productpagina" type="url" placeholder="https://… link van het product" value={url} onChange={(e) => {
            setUrl(e.target.value);
            const shop = shopOf(e.target.value, shops);
            if (shop && !linked.has(shop.id)) setShopId(String(shop.id));
          }} />
          <Select aria-label="Winkel" value={shopId} onChange={(e) => setShopId(e.target.value)} required>
            <option value="">Kies een winkel…</option>
            {shops.filter((s) => !linked.has(s.id)).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </Select>
          <Input label="" aria-label="Max per bestelling" type="number" min={1} placeholder="Max aantal" value={limit} onChange={(e) => setLimit(e.target.value)} />
        </div>
        {error && <Alert>{error}</Alert>}
        <Button type="submit" variant="secondary" disabled={!shopId}>Winkel koppelen</Button>
      </form>
    </div>
  );
}
