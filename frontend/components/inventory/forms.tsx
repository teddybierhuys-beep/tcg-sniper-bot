"use client";

import { useState } from "react";
import { Alert, Amount, Button, FormActions, Input, Select, Textarea } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatMoney, isoToLocalInput, localInputToIso, platformLabel } from "@/lib/api";
import type { Lot, Product, SaleRow, Shop } from "@/lib/types";
import { useApi } from "@/lib/useApi";

export const PLATFORMS = ["whatnot", "cardmarket", "ebay", "vinted", "marktplaats", "local", "other"];
const money = (v: string) => eurosToCents(v);
const LAST_SHOP = "lt-last-shop";

function lastShop(): string {
  try { return localStorage.getItem(LAST_SHOP) ?? ""; } catch { return ""; }
}

export function AddLot({ onDone }: { onDone: () => void }) {
  const { data: products } = useApi<Product[]>("/api/products");
  const { data: shops } = useApi<Shop[]>("/api/shops");
  const [f, setF] = useState({ product: "", shop: lastShop(), qty: "1", price: "", ship: "", when: "", location: "", notes: "" });
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  const price = money(f.price), shipping = money(f.ship) ?? 0;
  const total = price !== null && !Number.isNaN(price) && !Number.isNaN(shipping) && Number(f.qty) > 0 ? price * Number(f.qty) + shipping : null;
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      const price = money(f.price), ship = money(f.ship) ?? 0;
      if (price === null || Number.isNaN(price) || Number.isNaN(ship)) { setError("Vul prijzen in zoals 54,99"); return; }
      try {
        await api("/api/inventory/lots", { method: "POST", body: JSON.stringify({
          product_id: Number(f.product), shop_id: f.shop ? Number(f.shop) : null, quantity: Number(f.qty), unit_price_cents: price,
          shipping_cents: ship, ordered_at: localInputToIso(f.when), location: f.location || null, notes: f.notes || null }) });
        try { localStorage.setItem(LAST_SHOP, f.shop); } catch { /* private mode */ }
        onDone();
      } catch (err) { setError(err instanceof Error ? err.message : "Opslaan is niet gelukt"); }
    }}>
      <p className="text-sm text-zinc-500">Voor alles wat je al hebt of ergens anders kocht. Bestellingen die je bij Aankopen vastlegt, komen hier vanzelf bij. Telt mee als uitgegeven budget.</p>
      <Select label="Product" value={f.product} onChange={set("product")} required>
        <option value="">Kies…</option>
        {products?.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language})</option>)}
      </Select>
      <Select label="Gekocht bij (mag leeg)" value={f.shop} onChange={set("shop")}>
        <option value="">Onbekend of ergens anders</option>
        {shops?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
      </Select>
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Aantal" type="number" min={1} value={f.qty} onChange={set("qty")} required />
        <Input label="Prijs per stuk (€)" inputMode="decimal" value={f.price} onChange={set("price")} required />
        <Input label="Verzendkosten (€)" inputMode="decimal" value={f.ship} onChange={set("ship")} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Gekocht op (leeg = nu)" type="datetime-local" value={f.when} onChange={set("when")} />
        <Input label="Waar ligt het?" value={f.location} onChange={set("location")} placeholder="Bijv. kast A, plank 2" />
      </div>
      <Textarea label="Notities" maxLength={2000} value={f.notes} onChange={set("notes")} />
      {total !== null && <p className="text-sm" role="status">Totaal betaald: <strong>{formatMoney(total)}</strong>{Number(f.qty) > 1 && <span className="text-zinc-500"> ({formatMoney(Math.round(total / Number(f.qty)))} per stuk, met verzending)</span>}</p>}
      {error && <Alert>{error}</Alert>}
      <FormActions><Button type="submit">Toevoegen aan voorraad</Button></FormActions>
    </form>
  );
}

/** Corrects a stock line. What a registered order cost stays as it was recorded. */
export function EditLot({ lot, onDone }: { lot: Lot; onDone: () => void }) {
  const own = lot.source === "manual";
  const [f, setF] = useState({ qty: String(lot.quantity), price: centsToEuros(lot.unit_price_cents), ship: centsToEuros(lot.shipping_cents),
    when: isoToLocalInput(lot.ordered_at), location: lot.location ?? "", notes: lot.notes ?? "" });
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      const price = money(f.price), ship = money(f.ship) ?? 0;
      if (own && (price === null || Number.isNaN(price) || Number.isNaN(ship))) { setError("Vul prijzen in zoals 54,99"); return; }
      try {
        await api(`/api/inventory/lots/${lot.id}`, { method: "PATCH", body: JSON.stringify({
          location: f.location || null, notes: f.notes || null,
          ...(own ? { quantity: Number(f.qty), unit_price_cents: price, shipping_cents: ship, ordered_at: localInputToIso(f.when) } : {}) }) });
        onDone();
      } catch (err) { setError(err instanceof Error ? err.message : "Opslaan is niet gelukt"); }
    }}>
      {own ? <>
        <div className="grid gap-3 sm:grid-cols-3">
          <Input label="Aantal gekocht" type="number" min={Math.max(1, lot.sold)} value={f.qty} onChange={set("qty")} required hint={lot.sold ? `Al ${lot.sold} verkocht` : undefined} />
          <Input label="Prijs per stuk (€)" inputMode="decimal" value={f.price} onChange={set("price")} required />
          <Input label="Verzendkosten (€)" inputMode="decimal" value={f.ship} onChange={set("ship")} />
        </div>
        <Input label="Gekocht op" type="datetime-local" value={f.when} onChange={set("when")} />
      </> : <p className="text-sm text-zinc-500">Deze regel komt uit een vastgelegde bestelling. Aantal en prijs blijven daarom zoals ze zijn.</p>}
      <Input label="Waar ligt het?" value={f.location} onChange={set("location")} maxLength={120} placeholder="Bijv. kast A, plank 2" />
      <Textarea label="Notities" value={f.notes} onChange={set("notes")} maxLength={2000} />
      {error && <Alert>{error}</Alert>}
      <FormActions><Button type="submit">Opslaan</Button></FormActions>
    </form>
  );
}

export type PlatformFees = { key: string; name: string; commission_pct: number; payment_pct: number; fixed_fee_cents: number; commission_cap_cents: number | null; enabled: boolean };
const LAST_PLATFORM = "lt-last-platform";

/** What the platform keeps of a sale, with the percentages from the page Verkoopplatformen. */
function platformFees(p: PlatformFees | undefined, price: number, quantity: number): number {
  if (!p) return 0;
  const commission = Math.min(price * p.commission_pct / 100, p.commission_cap_cents ?? Infinity);
  return Math.round((commission + price * p.payment_pct / 100 + p.fixed_fee_cents) * quantity);
}

function lastPlatform(): string {
  try { return localStorage.getItem(LAST_PLATFORM) ?? "whatnot"; } catch { return "whatnot"; }
}

/** Records a sale, or corrects one that was already saved. */
export function SellForm({ lot, platforms, sale, onDone }: { lot: Lot; platforms: PlatformFees[]; sale?: SaleRow; onDone: () => void }) {
  const [f, setF] = useState(() => sale ? {
    qty: String(sale.quantity), price: centsToEuros(sale.sale_price_cents), platform: sale.platform, fees: centsToEuros(sale.fees_cents),
    ship: centsToEuros(sale.shipping_cost_cents), other: centsToEuros(sale.other_costs_cents), when: isoToLocalInput(sale.sold_at), ref: sale.reference ?? "",
  } : ({ qty: "1", price: centsToEuros(lot.unit_value_cents), platform: lastPlatform(), fees: "", ship: "", other: "", when: "", ref: "" }));
  const left = lot.remaining + (sale?.quantity ?? 0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  const price = money(f.price), qty = Number(f.qty) || 0, ship = money(f.ship) ?? 0, other = money(f.other) ?? 0;
  const known = price !== null && !Number.isNaN(price);
  // Empty = calculated from the platform's rates; a typed amount always wins.
  const calculated = known ? platformFees(platforms.find((p) => p.key === f.platform), price, qty) : 0;
  const fees = money(f.fees) ?? calculated;
  const profit = known && ![fees, ship, other].some(Number.isNaN) && qty > 0
    ? price * qty - fees - ship - other - lot.unit_cost_cents * qty : null;
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      if (!known || [fees, ship, other].some(Number.isNaN)) { setError("Vul bedragen in zoals 79,95"); return; }
      setBusy(true);
      try {
        await api(sale ? `/api/sales/${sale.id}` : `/api/inventory/lots/${lot.id}/sales`, { method: sale ? "PUT" : "POST", body: JSON.stringify({
          quantity: qty, sale_price_cents: price, platform: f.platform, fees_cents: fees, shipping_cost_cents: ship,
          other_costs_cents: other, sold_at: localInputToIso(f.when), reference: f.ref || null, notes: sale?.notes ?? null }) });
        try { localStorage.setItem(LAST_PLATFORM, f.platform); } catch { /* private mode */ }
        onDone();
      } catch (err) { setError(err instanceof Error ? err.message : "Opslaan is niet gelukt"); }
      finally { setBusy(false); }
    }}>
      <p className="text-sm text-zinc-500">{sale ? `Er kunnen er hoogstens ${left} verkocht zijn` : `Nog ${left} op voorraad`} · ingekocht voor {formatMoney(lot.unit_cost_cents)} per stuk, met verzending.</p>
      <div className="grid gap-3 sm:grid-cols-3">
        <div>
          <Input label="Aantal verkocht" type="number" min={1} max={left} value={f.qty} onChange={set("qty")} required />
          {left > 1 && Number(f.qty) !== left && <button type="button" className="mt-1 text-xs text-blue-600 hover:underline dark:text-blue-400" onClick={() => setF({ ...f, qty: String(left) })}>Alle {left}</button>}
        </div>
        <Input label="Prijs per stuk (€)" inputMode="decimal" value={f.price} onChange={set("price")} required />
        <Select label="Platform" value={f.platform} onChange={set("platform")}>
          {PLATFORMS.map((p) => <option key={p} value={p}>{platformLabel(p)}</option>)}
        </Select>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Platformkosten totaal (€)" inputMode="decimal" value={f.fees} onChange={set("fees")}
          placeholder={centsToEuros(calculated)} hint="Leeg = berekend met de tarieven bij Verkoopplatformen" />
        <Input label="Verzendkosten voor jou (€)" inputMode="decimal" value={f.ship} onChange={set("ship")} />
        <Input label="Overige kosten (€)" inputMode="decimal" value={f.other} onChange={set("other")} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Verkocht op (leeg = nu)" type="datetime-local" value={f.when} onChange={set("when")} />
        <Input label="Bestelnummer (mag leeg)" value={f.ref} onChange={set("ref")} />
      </div>
      {profit !== null && (
        <p className="rounded-md bg-zinc-50 px-3 py-2 text-sm dark:bg-zinc-950/50" role="status">
          Je houdt over: <strong><Amount cents={profit} /></strong>{qty > 1 && <> ({formatMoney(Math.round(profit / qty))} per stuk)</>}
          <span className="text-zinc-500"> (omzet {formatMoney(price! * qty)}, platformkosten {formatMoney(fees)}, inkoop {formatMoney(lot.unit_cost_cents * qty)})</span>
        </p>
      )}
      {profit !== null && profit < 0 && <Alert kind="info">Je verkoopt met verlies. Klopt de prijs?</Alert>}
      {error && <Alert>{error}</Alert>}
      <FormActions><Button type="submit" disabled={busy}>{busy ? "Opslaan…" : "Verkoop opslaan"}</Button></FormActions>
    </form>
  );
}
