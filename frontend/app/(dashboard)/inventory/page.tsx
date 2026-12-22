"use client";

import { Fragment, useState } from "react";
import { Boxes, ChevronDown, ChevronRight, Coins, Plus, Tag, TrendingUp } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, DemoBadge, EmptyState, Input, LoadError, Loading, PageHeader, Select, StatTile, Table, Textarea } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatDate, formatMoney, localInputToIso, platformLabel } from "@/lib/api";
import type { InventoryData, Lot, Product, Shop } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { confirmAction, toast } from "@/lib/feedback";

const PLATFORMS = ["whatnot", "cardmarket", "ebay", "vinted", "marktplaats", "local", "other"];
const money = (v: string) => eurosToCents(v);

function Profit({ cents }: { cents: number | null }) {
  if (cents === null) return <span className="text-zinc-500">—</span>;
  return <span className={cents >= 0 ? "text-green-700 dark:text-green-400" : "text-red-700 dark:text-red-400"}>{formatMoney(cents)}</span>;
}

function AddLot({ onDone }: { onDone: () => void }) {
  const { data: products } = useApi<Product[]>("/api/products");
  const { data: shops } = useApi<Shop[]>("/api/shops");
  const [f, setF] = useState({ product: "", shop: "", qty: "1", price: "", ship: "", when: "", location: "", notes: "" });
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      const price = money(f.price), ship = money(f.ship) ?? 0;
      if (price === null || Number.isNaN(price) || Number.isNaN(ship)) { setError("Vul prijzen in zoals 54,99"); return; }
      try {
        await api("/api/inventory/lots", { method: "POST", body: JSON.stringify({
          product_id: Number(f.product), shop_id: f.shop ? Number(f.shop) : null, quantity: Number(f.qty), unit_price_cents: price,
          shipping_cents: ship, ordered_at: localInputToIso(f.when), location: f.location || null, notes: f.notes || null }) });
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
      <Textarea label="Notities" value={f.notes} onChange={set("notes")} />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Toevoegen aan voorraad</Button></div>
    </form>
  );
}

type PlatformFees = { key: string; name: string; commission_pct: number; payment_pct: number; fixed_fee_cents: number; commission_cap_cents: number | null; enabled: boolean };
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

function SellForm({ lot, platforms, onDone }: { lot: Lot; platforms: PlatformFees[]; onDone: () => void }) {
  const [f, setF] = useState(() => ({ qty: "1", price: centsToEuros(lot.unit_value_cents), platform: lastPlatform(), fees: "", ship: "", other: "", when: "", ref: "" }));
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
        await api(`/api/inventory/lots/${lot.id}/sales`, { method: "POST", body: JSON.stringify({
          quantity: qty, sale_price_cents: price, platform: f.platform, fees_cents: fees, shipping_cost_cents: ship,
          other_costs_cents: other, sold_at: localInputToIso(f.when), reference: f.ref || null }) });
        try { localStorage.setItem(LAST_PLATFORM, f.platform); } catch { /* private mode */ }
        onDone();
      } catch (err) { setError(err instanceof Error ? err.message : "Opslaan is niet gelukt"); }
      finally { setBusy(false); }
    }}>
      <p className="text-sm text-zinc-500">Nog {lot.remaining} op voorraad · ingekocht voor {formatMoney(lot.unit_cost_cents)} per stuk, met verzending.</p>
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Aantal verkocht" type="number" min={1} max={lot.remaining} value={f.qty} onChange={set("qty")} required />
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
          Je houdt over: <strong><Profit cents={profit} /></strong>
          <span className="text-zinc-500"> (omzet {formatMoney(price! * qty)}, platformkosten {formatMoney(fees)}, inkoop {formatMoney(lot.unit_cost_cents * qty)})</span>
        </p>
      )}
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit" disabled={busy}>{busy ? "Opslaan…" : "Verkoop opslaan"}</Button></div>
    </form>
  );
}

export default function InventoryPage() {
  const { data, error, reload } = useApi<InventoryData>("/api/inventory");
  const { data: platforms } = useApi<PlatformFees[]>("/api/platforms");
  const [adding, setAdding] = useState(false);
  const [selling, setSelling] = useState<Lot | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [showSold, setShowSold] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const s = data?.summary;
  const lots = (data?.lots ?? []).filter((l) => showSold || l.remaining > 0);
  const del = async (path: string, question: string, done: string) => {
    if (!(await confirmAction(question))) return;
    try { await api(path, { method: "DELETE" }); setMsg(null); toast(done); void reload(); }
    catch (err) { setMsg(err instanceof Error ? err.message : "Dat is niet gelukt"); }
  };
  return (
    <div className="space-y-5">
      <PageHeader title="Mijn voorraad"
        description="Wat je hebt, wat het kostte, wat het waard is en wat je verdiende. De waarde komt uit bekende verkopen, of anders uit je eigen schatting."
        actions={<Button onClick={() => setAdding(true)}><Plus size={15} className="mr-1 inline" />Voorraad toevoegen</Button>} />
      {s && (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatTile label="Op voorraad" icon={Boxes} value={s.units_on_hand} hint={`${s.units_sold} al verkocht`} />
          <StatTile label="Inkoopwaarde" icon={Coins} value={formatMoney(s.cost_on_hand_cents)} hint="Wat je voorraad kostte, met verzending" />
          <StatTile label="Geschatte waarde" icon={Tag} value={<span className="flex items-center gap-1.5">{formatMoney(s.market_value_cents)}{s.includes_demo && <DemoBadge />}</span>}
            hint={`${s.units_valued_by_market} uit verkopen · ${s.units_valued_by_estimate} jouw schatting · ${s.units_without_value} onbekend`} />
          <StatTile label="Winst" icon={TrendingUp} value={<Profit cents={s.realized_profit_cents} />}
            hint={`Uit ${formatMoney(s.revenue_cents)} omzet. Nog te verdienen: ${formatMoney(s.unrealized_profit_cents)}`} />
        </div>
      )}
      {error && <LoadError text={error} retry={reload} />}
      {!data && !error && <Loading />}
      {msg && <Alert>{msg}</Alert>}
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4 accent-blue-600" checked={showSold} onChange={(e) => setShowSold(e.target.checked)} /> Ook uitverkochte regels tonen</label>
      {data && lots.length === 0 && <EmptyState>Nog geen voorraad. Voeg toe wat je hebt, of leg een bestelling vast bij Aankopen.</EmptyState>}
      {lots.length > 0 && (
        <Table>
          <thead><tr><th></th><th>Product</th><th>Gekocht bij</th><th className="text-right">Voorraad</th><th className="text-right">Inkoop p.st.</th><th className="text-right">Waarde p.st.</th><th className="text-right">Nog te verdienen</th><th className="text-right">Verdiend</th><th></th></tr></thead>
          <tbody>
            {lots.map((l) => (
              <Fragment key={l.id}>
                <tr tabIndex={0} aria-expanded={open === l.id} onKeyDown={(e) => { if (e.key === "Enter" && e.target === e.currentTarget) setOpen(open === l.id ? null : l.id); }} className="cursor-pointer hover:bg-zinc-50 dark:hover:bg-zinc-800/40" onClick={() => setOpen(open === l.id ? null : l.id)}>
                  <td>{open === l.id ? <ChevronDown size={15} /> : <ChevronRight size={15} />}</td>
                  <td><span className="font-medium">{l.product}</span> <span className="text-xs text-zinc-500">({l.language})</span> {l.is_demo && <DemoBadge />}
                    <div className="text-xs text-zinc-500">{formatDate(l.ordered_at)}{l.location ? ` · ${l.location}` : ""}</div></td>
                  <td>{l.shop ?? "—"} <Badge tone={l.source === "app" ? "blue" : "gray"}>{l.source === "app" ? "bestelling" : "zelf toegevoegd"}</Badge></td>
                  <td className="text-right tabular-nums">{l.remaining} / {l.quantity}</td>
                  <td className="text-right tabular-nums">{formatMoney(l.unit_cost_cents)}</td>
                  <td className="text-right tabular-nums">{formatMoney(l.unit_value_cents)}
                    {l.value_basis !== "market" && <div className="text-[11px] text-zinc-500">{l.value_basis === "estimate" ? "schatting" : "onbekend"}</div>}</td>
                  <td className="text-right tabular-nums"><Profit cents={l.unrealized_profit_cents} /></td>
                  <td className="text-right tabular-nums">{l.sold ? <Profit cents={l.realized_profit_cents} /> : <span className="text-zinc-500">—</span>}</td>
                  <td className="text-right">{l.remaining > 0 && <Button variant="secondary" className="py-1" onClick={(e) => { e.stopPropagation(); setSelling(l); }}>Verkocht</Button>}</td>
                </tr>
                {open === l.id && (
                  <tr><td colSpan={9} className="bg-zinc-50 dark:bg-zinc-950/40">
                    <div className="space-y-3 py-1">
                      <p className="text-xs text-zinc-500">{l.quantity}× gekocht voor {formatMoney(l.unit_price_cents)} + {formatMoney(l.shipping_cents)} verzending = {formatMoney(l.total_cents)}{l.order_reference ? ` · bestelling ${l.order_reference}` : ""}. Waarde: {l.value_basis_text}.{l.notes ? ` Notitie: ${l.notes}` : ""}</p>
                      {l.sales.length > 0 ? (
                        <table className="w-full text-sm [&_td]:py-1 [&_th]:py-1">
                          <thead><tr className="text-xs text-zinc-500"><th className="text-left">Verkocht</th><th className="text-left">Platform</th><th className="text-right">Aantal</th><th className="text-right">Omzet</th><th className="text-right">Kosten</th><th className="text-right">Inkoop</th><th className="text-right">Winst</th><th></th></tr></thead>
                          <tbody>{l.sales.map((x) => (
                            <tr key={x.id}><td>{formatDate(x.sold_at)}</td><td>{platformLabel(x.platform)}</td><td className="text-right">{x.quantity}</td>
                              <td className="text-right tabular-nums">{formatMoney(x.revenue_cents)}</td><td className="text-right tabular-nums">{formatMoney(x.selling_costs_cents)}</td>
                              <td className="text-right tabular-nums">{formatMoney(x.cost_basis_cents)}</td><td className="text-right tabular-nums"><Profit cents={x.profit_cents} /></td>
                              <td className="text-right"><button className="text-xs text-red-600 hover:underline" onClick={() => void del(`/api/sales/${x.id}`, `Deze verkoop van ${x.quantity}× ${l.product} verwijderen? De stuks komen terug in je voorraad.`, "Verkoop verwijderd.")}>verwijderen</button></td></tr>
                          ))}</tbody>
                        </table>
                      ) : <p className="text-xs text-zinc-500">Nog niets van verkocht.</p>}
                      {l.source === "manual" && <button className="text-xs text-red-600 hover:underline" onClick={() => void del(`/api/inventory/lots/${l.id}`, `${l.quantity}× ${l.product} uit je voorraad verwijderen?`, "Voorraadregel verwijderd.")}>Deze regel verwijderen</button>}
                    </div>
                  </td></tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </Table>
      )}
      <p className="text-xs text-zinc-500">Bij “nog te verdienen” zijn de verkoopkosten uit Instellingen al afgetrokken.</p>
      {adding && <Modal wide title="Voorraad toevoegen" onClose={() => setAdding(false)}><AddLot onDone={() => { setAdding(false); toast("Toegevoegd aan je voorraad."); void reload(); }} /></Modal>}
      {selling && <Modal wide title={`Verkocht: ${selling.product}`} onClose={() => setSelling(null)}><SellForm lot={selling} platforms={platforms ?? []} onDone={() => { setSelling(null); toast("Verkoop opgeslagen."); void reload(); }} /></Modal>}
    </div>
  );
}
