"use client";

import { Fragment, useState } from "react";
import { Boxes, ChevronDown, ChevronRight, Coins, Plus, Tag, TrendingUp } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, DemoBadge, EmptyState, Input, PageHeader, Select, StatTile, Table, Textarea } from "@/components/ui";
import { api, eurosToCents, formatDate, formatMoney, localInputToIso } from "@/lib/api";
import type { InventoryData, Lot, Product, Shop } from "@/lib/types";
import { useApi } from "@/lib/useApi";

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
      if (price === null || Number.isNaN(price) || Number.isNaN(ship)) { setError("Enter prices like 54,99"); return; }
      try {
        await api("/api/inventory/lots", { method: "POST", body: JSON.stringify({
          product_id: Number(f.product), shop_id: f.shop ? Number(f.shop) : null, quantity: Number(f.qty), unit_price_cents: price,
          shipping_cents: ship, ordered_at: localInputToIso(f.when), location: f.location || null, notes: f.notes || null }) });
        onDone();
      } catch (err) { setError(err instanceof Error ? err.message : "Could not save"); }
    }}>
      <p className="text-sm text-zinc-500">For stock you already own or bought outside the Purchase Manager. Orders registered in the Purchase Manager appear here automatically. This counts as spent budget.</p>
      <Select label="Product" value={f.product} onChange={set("product")} required>
        <option value="">Choose…</option>
        {products?.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language})</option>)}
      </Select>
      <Select label="Bought at (optional)" value={f.shop} onChange={set("shop")}>
        <option value="">Unknown / elsewhere</option>
        {shops?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
      </Select>
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Quantity" type="number" min={1} value={f.qty} onChange={set("qty")} required />
        <Input label="Price per unit (€)" inputMode="decimal" value={f.price} onChange={set("price")} required />
        <Input label="Shipping paid (€)" inputMode="decimal" value={f.ship} onChange={set("ship")} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Bought on (empty = now)" type="datetime-local" value={f.when} onChange={set("when")} />
        <Input label="Storage location" value={f.location} onChange={set("location")} placeholder="e.g. Shelf A" />
      </div>
      <Textarea label="Notes" value={f.notes} onChange={set("notes")} />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Add to inventory</Button></div>
    </form>
  );
}

function SellForm({ lot, onDone }: { lot: Lot; onDone: () => void }) {
  const [f, setF] = useState({ qty: "1", price: lot.unit_value_cents ? String(lot.unit_value_cents / 100).replace(".", ",") : "", platform: "cardmarket", fees: "", ship: "", other: "", when: "", ref: "" });
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      const price = money(f.price), fees = money(f.fees) ?? 0, ship = money(f.ship) ?? 0, other = money(f.other) ?? 0;
      if (price === null || [price, fees, ship, other].some(Number.isNaN)) { setError("Enter amounts like 79,95"); return; }
      try {
        await api(`/api/inventory/lots/${lot.id}/sales`, { method: "POST", body: JSON.stringify({
          quantity: Number(f.qty), sale_price_cents: price, platform: f.platform, fees_cents: fees, shipping_cost_cents: ship,
          other_costs_cents: other, sold_at: localInputToIso(f.when), reference: f.ref || null }) });
        onDone();
      } catch (err) { setError(err instanceof Error ? err.message : "Could not save"); }
    }}>
      <p className="text-sm text-zinc-500">{lot.remaining} unit(s) in stock · cost {formatMoney(lot.unit_cost_cents)} per unit (incl. inbound shipping).</p>
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Units sold" type="number" min={1} max={lot.remaining} value={f.qty} onChange={set("qty")} required />
        <Input label="Price per unit (€)" inputMode="decimal" value={f.price} onChange={set("price")} required />
        <Select label="Platform" value={f.platform} onChange={set("platform")}>
          {PLATFORMS.map((p) => <option key={p} value={p}>{p}</option>)}
        </Select>
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Fees paid (€, total)" inputMode="decimal" value={f.fees} onChange={set("fees")} />
        <Input label="Shipping you paid (€)" inputMode="decimal" value={f.ship} onChange={set("ship")} />
        <Input label="Other costs (€)" inputMode="decimal" value={f.other} onChange={set("other")} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Sold on (empty = now)" type="datetime-local" value={f.when} onChange={set("when")} />
        <Input label="Reference (optional)" value={f.ref} onChange={set("ref")} />
      </div>
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Record sale</Button></div>
    </form>
  );
}

export default function InventoryPage() {
  const { data, error, reload } = useApi<InventoryData>("/api/inventory");
  const [adding, setAdding] = useState(false);
  const [selling, setSelling] = useState<Lot | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [showSold, setShowSold] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const s = data?.summary;
  const lots = (data?.lots ?? []).filter((l) => showSold || l.remaining > 0);
  const del = async (path: string) => {
    try { await api(path, { method: "DELETE" }); setMsg(null); void reload(); }
    catch (err) { setMsg(err instanceof Error ? err.message : "Failed"); }
  };
  return (
    <div className="space-y-5">
      <PageHeader title="Inventory Manager"
        description="What you own, what it cost, what it's worth and what you made. Value uses verified completed sales when available, otherwise your expected resale price (marked as estimate)."
        actions={<Button onClick={() => setAdding(true)}><Plus size={15} className="mr-1 inline" />Add stock you own</Button>} />
      {s && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <StatTile label="Units on hand" icon={Boxes} value={s.units_on_hand} hint={`${s.units_sold} sold so far`} />
          <StatTile label="Cost of stock" icon={Coins} value={formatMoney(s.cost_on_hand_cents)} hint="What the units on hand cost you, incl. shipping" />
          <StatTile label="Estimated value" icon={Tag} value={<span className="flex items-center gap-1.5">{formatMoney(s.market_value_cents)}{s.includes_demo && <DemoBadge />}</span>}
            hint={`${s.units_valued_by_market} by market data · ${s.units_valued_by_estimate} by your estimate · ${s.units_without_value} unknown`} />
          <StatTile label="Profit" icon={TrendingUp} value={<Profit cents={s.realized_profit_cents} />}
            hint={`Realized from ${formatMoney(s.revenue_cents)} sales. Unrealized (after selling costs): ${formatMoney(s.unrealized_profit_cents)}`} />
        </div>
      )}
      {error && <Alert>{error}</Alert>}
      {msg && <Alert>{msg}</Alert>}
      <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4 accent-blue-600" checked={showSold} onChange={(e) => setShowSold(e.target.checked)} /> Show fully sold items</label>
      {data && lots.length === 0 && <EmptyState>Nothing in stock. Registered orders and stock you add yourself appear here.</EmptyState>}
      {lots.length > 0 && (
        <Table>
          <thead><tr><th></th><th>Product</th><th>From</th><th className="text-right">In stock</th><th className="text-right">Cost / unit</th><th className="text-right">Value / unit</th><th className="text-right">Unrealized</th><th className="text-right">Realized</th><th></th></tr></thead>
          <tbody>
            {lots.map((l) => (
              <Fragment key={l.id}>
                <tr className="cursor-pointer hover:bg-zinc-50 dark:hover:bg-zinc-800/40" onClick={() => setOpen(open === l.id ? null : l.id)}>
                  <td>{open === l.id ? <ChevronDown size={15} /> : <ChevronRight size={15} />}</td>
                  <td><span className="font-medium">{l.product}</span> <span className="text-xs text-zinc-500">({l.language})</span> {l.is_demo && <DemoBadge />}
                    <div className="text-xs text-zinc-500">{formatDate(l.ordered_at)}{l.location ? ` · ${l.location}` : ""}</div></td>
                  <td>{l.shop ?? "—"} <Badge tone={l.source === "app" ? "blue" : "gray"}>{l.source === "app" ? "order" : "added"}</Badge></td>
                  <td className="text-right tabular-nums">{l.remaining} / {l.quantity}</td>
                  <td className="text-right tabular-nums">{formatMoney(l.unit_cost_cents)}</td>
                  <td className="text-right tabular-nums">{formatMoney(l.unit_value_cents)}
                    {l.value_basis !== "market" && <div className="text-[11px] text-zinc-500">{l.value_basis === "estimate" ? "estimate" : "unknown"}</div>}</td>
                  <td className="text-right tabular-nums"><Profit cents={l.unrealized_profit_cents} /></td>
                  <td className="text-right tabular-nums">{l.sold ? <Profit cents={l.realized_profit_cents} /> : <span className="text-zinc-500">—</span>}</td>
                  <td className="text-right">{l.remaining > 0 && <Button variant="secondary" className="py-1" onClick={(e) => { e.stopPropagation(); setSelling(l); }}>Record sale</Button>}</td>
                </tr>
                {open === l.id && (
                  <tr><td colSpan={9} className="bg-zinc-50 dark:bg-zinc-950/40">
                    <div className="space-y-3 py-1">
                      <p className="text-xs text-zinc-500">Bought {l.quantity}× at {formatMoney(l.unit_price_cents)} + {formatMoney(l.shipping_cents)} shipping = {formatMoney(l.total_cents)}{l.order_reference ? ` · order ${l.order_reference}` : ""}. Value basis: {l.value_basis_text}.{l.notes ? ` Notes: ${l.notes}` : ""}</p>
                      {l.sales.length > 0 ? (
                        <table className="w-full text-sm [&_td]:py-1 [&_th]:py-1">
                          <thead><tr className="text-xs text-zinc-500"><th className="text-left">Sold</th><th className="text-left">Platform</th><th className="text-right">Units</th><th className="text-right">Revenue</th><th className="text-right">Costs</th><th className="text-right">Cost basis</th><th className="text-right">Profit</th><th></th></tr></thead>
                          <tbody>{l.sales.map((x) => (
                            <tr key={x.id}><td>{formatDate(x.sold_at)}</td><td>{x.platform}</td><td className="text-right">{x.quantity}</td>
                              <td className="text-right tabular-nums">{formatMoney(x.revenue_cents)}</td><td className="text-right tabular-nums">{formatMoney(x.selling_costs_cents)}</td>
                              <td className="text-right tabular-nums">{formatMoney(x.cost_basis_cents)}</td><td className="text-right tabular-nums"><Profit cents={x.profit_cents} /></td>
                              <td className="text-right"><button className="text-xs text-red-600 hover:underline" onClick={() => void del(`/api/sales/${x.id}`)}>delete</button></td></tr>
                          ))}</tbody>
                        </table>
                      ) : <p className="text-xs text-zinc-500">No sales recorded.</p>}
                      {l.source === "manual" && <button className="text-xs text-red-600 hover:underline" onClick={() => void del(`/api/inventory/lots/${l.id}`)}>Delete this item</button>}
                    </div>
                  </td></tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </Table>
      )}
      <p className="text-xs text-zinc-500">Unrealized profit subtracts the selling costs from Settings (fees, shipping, packaging, tax assumption). Tax treatment depends on your own situation.</p>
      {adding && <Modal wide title="Add stock you own" onClose={() => setAdding(false)}><AddLot onDone={() => { setAdding(false); void reload(); }} /></Modal>}
      {selling && <Modal wide title={`Record sale: ${selling.product}`} onClose={() => setSelling(null)}><SellForm lot={selling} onDone={() => { setSelling(null); void reload(); }} /></Modal>}
    </div>
  );
}
