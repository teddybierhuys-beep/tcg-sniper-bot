"use client";

import { Fragment, Suspense, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Boxes, ChevronDown, ChevronRight, Coins, Plus, Tag, TrendingUp } from "lucide-react";
import { CopyButton, ExportButton, FilterSummary, SearchBox, SortSelect, SortTh } from "@/components/List";
import { AddLot, EditLot, SellForm, type PlatformFees } from "@/components/inventory/forms";
import { SaleButtons, SalesTab } from "@/components/inventory/SalesTab";
import { Modal } from "@/components/Modal";
import { Alert, Amount, Badge, Button, DemoBadge, EmptyState, LoadError, Loading, PageHeader, Select, StatTile, Table } from "@/components/ui";
import { api, formatDate, formatMoney, formatPct, parseTime, platformLabel } from "@/lib/api";
import type { InventoryData, Lot, SaleRow } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { confirmAction, toast } from "@/lib/feedback";
import { excelDate, inEuros, matches, useSaved, useSort } from "@/lib/list";

const OLD_AFTER_DAYS = 90;
const daysHere = (lot: Lot) => Math.max(0, Math.floor((Date.now() - parseTime(lot.ordered_at).getTime()) / 86_400_000));
const FILTERS: Record<string, (l: Lot) => boolean> = {
  stock: (l) => l.remaining > 0,
  old: (l) => l.remaining > 0 && daysHere(l) >= OLD_AFTER_DAYS,
  loss: (l) => l.remaining > 0 && (l.unrealized_profit_cents ?? 0) < 0,
  unknown: (l) => l.remaining > 0 && l.unit_value_cents === null,
  sold: (l) => l.remaining === 0,
  all: () => true,
};

function Inventory() {
  const params = useSearchParams();
  const { data, error, reload } = useApi<InventoryData>("/api/inventory");
  const { data: platforms } = useApi<PlatformFees[]>("/api/platforms");
  const [savedTab, saveTab] = useSaved<"stock" | "sales">("voorraad-tab", "stock");
  const [searched, setSearched] = useState(params.has("zoek"));   // a search link is always about the stock itself
  const tab = searched ? "stock" : savedTab;
  const setTab = (next: "stock" | "sales") => { setSearched(false); saveTab(next); };
  const [adding, setAdding] = useState(params.has("nieuw"));
  const [selling, setSelling] = useState<Lot | null>(null);
  const [editing, setEditing] = useState<Lot | null>(null);
  const [editSale, setEditSale] = useState<{ lot: Lot; sale: SaleRow } | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [savedFilter, setFilter] = useSaved("voorraad-filter", "stock");
  const filter = savedFilter in FILTERS ? savedFilter : "stock";
  const [query, setQuery] = useState(params.get("zoek") ?? "");
  const [msg, setMsg] = useState<string | null>(null);
  const s = data?.summary;
  const all = useMemo(() => data?.lots ?? [], [data]);
  const found = useMemo(() => all.filter((l) => FILTERS[filter](l) && matches(query, l.product, l.language, l.shop, l.location, l.notes, l.order_reference)), [all, filter, query]);
  const [lots, sort] = useSort("voorraad", found, {
    product: (l) => l.product, shop: (l) => l.shop, left: (l) => l.remaining, cost: (l) => l.unit_cost_cents, value: (l) => l.unit_value_cents,
    open: (l) => l.unrealized_profit_cents, earned: (l) => (l.sold ? l.realized_profit_cents : null), days: (l) => daysHere(l),
  });
  const old = all.filter(FILTERS.old).length;
  const refresh = () => void reload();
  const del = async (path: string, question: string, done: string) => {
    if (!(await confirmAction(question))) return;
    try { await api(path, { method: "DELETE" }); setMsg(null); toast(done); refresh(); }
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
          <StatTile label="Geschatte waarde" icon={Tag} value={<span className="flex flex-wrap items-center gap-1.5">{formatMoney(s.market_value_cents)}{s.includes_demo && <DemoBadge />}</span>}
            hint={s.units_on_hand ? `${s.units_valued_by_market} uit verkopen · ${s.units_valued_by_estimate} jouw schatting · ${s.units_without_value} onbekend` : "Nog geen voorraad"} />
          <StatTile label="Winst" icon={TrendingUp} value={<Amount cents={s.realized_profit_cents} />}
            hint={`Uit ${formatMoney(s.revenue_cents)} omzet.${s.unrealized_profit_cents !== null ? ` Nog te verdienen: ${formatMoney(s.unrealized_profit_cents)}` : ""}`} />
        </div>
      )}
      {error && <LoadError text={error} retry={reload} />}
      {!data && !error && <Loading />}
      {msg && <Alert>{msg}</Alert>}
      {data && <div className="flex w-fit gap-1 rounded-lg border border-zinc-200 p-1 text-sm dark:border-zinc-800" role="tablist">
        {([["stock", "Voorraad"], ["sales", "Verkopen"]] as const).map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            className={`min-h-9 rounded-md px-4 py-1.5 ${tab === k ? "bg-zinc-200 font-medium dark:bg-zinc-800" : "text-zinc-500"}`}>{label}</button>
        ))}
      </div>}
      {data && tab === "sales" && <SalesTab lots={all} platforms={platforms ?? []} reload={refresh} />}
      {data && tab === "stock" && all.length === 0 && (
        <EmptyState action={<Button onClick={() => setAdding(true)}>Eerste voorraad toevoegen</Button>}>Nog geen voorraad. Voeg toe wat je hebt, of leg een bestelling vast bij Aankopen.</EmptyState>
      )}
      {data && tab === "stock" && all.length > 0 && <>
        {old > 0 && filter !== "old" && (
          <Alert kind="info">{old === 1 ? "1 regel ligt" : `${old} regels liggen`} al langer dan {OLD_AFTER_DAYS} dagen op de plank. <button className="font-medium underline" onClick={() => setFilter("old")}>Bekijk</button></Alert>
        )}
        <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
          <SearchBox value={query} onChange={setQuery} placeholder="Product, winkel of plek…" className="col-span-2 sm:w-72" />
          <div className="sm:w-52"><Select aria-label="Welke regels" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="stock">Nog op voorraad</option><option value="old">Ligt er al lang</option><option value="loss">Nu met verlies</option>
            <option value="unknown">Waarde onbekend</option><option value="sold">Uitverkocht</option><option value="all">Alles</option>
          </Select></div>
          <SortSelect sort={sort} options={[["product", false, "Naam A-Z"], ["open", true, "Meest te verdienen"], ["days", true, "Ligt er het langst"], ["value", true, "Hoogste waarde"], ["left", true, "Meeste stuks"]]} />
          <div className="hidden flex-1 sm:block" />
          <ExportButton name="voorraad" rows={lots} columns={[
            ["Product", (l) => l.product], ["Taal", (l) => l.language], ["Gekocht bij", (l) => l.shop], ["Gekocht op", (l) => excelDate(l.ordered_at)], ["Dagen", daysHere],
            ["Gekocht", (l) => l.quantity], ["Verkocht", (l) => l.sold], ["Op voorraad", (l) => l.remaining], ["Inkoop per stuk", (l) => inEuros(l.unit_cost_cents)],
            ["Inkoopwaarde", (l) => inEuros(l.cost_on_hand_cents)], ["Waarde per stuk", (l) => inEuros(l.unit_value_cents)], ["Waarde", (l) => inEuros(l.market_value_cents)],
            ["Nog te verdienen", (l) => inEuros(l.unrealized_profit_cents)], ["Verdiend", (l) => inEuros(l.realized_profit_cents)], ["Plek", (l) => l.location],
            ["Bestelnummer", (l) => l.order_reference], ["Notitie", (l) => l.notes],
          ]} />
        </div>
        <FilterSummary shown={found.length} total={all.length} one="regel" many="regels" clear={filter !== "stock" || query ? () => { setFilter("stock"); setQuery(""); } : undefined} />
        {lots.length === 0 && <EmptyState>Geen regels met deze filters.</EmptyState>}
      </>}
      {tab === "stock" && lots.length > 0 && (
        <Table label="Voorraad">
          <thead><tr><th></th><SortTh by="product" sort={sort}>Product</SortTh><SortTh by="shop" sort={sort}>Gekocht bij</SortTh><SortTh by="left" sort={sort} right>Voorraad</SortTh>
            <SortTh by="cost" sort={sort} right>Inkoop p.st.</SortTh><SortTh by="value" sort={sort} right>Waarde p.st.</SortTh><SortTh by="open" sort={sort} right>Nog te verdienen</SortTh>
            <SortTh by="earned" sort={sort} right>Verdiend</SortTh><th></th></tr></thead>
          <tbody>
            {lots.map((l) => (
              <Fragment key={l.id}>
                <tr tabIndex={0} aria-expanded={open === l.id} onKeyDown={(e) => { if (e.key === "Enter" && e.target === e.currentTarget) setOpen(open === l.id ? null : l.id); }} className="cursor-pointer hover:bg-zinc-50 dark:hover:bg-zinc-800/40" onClick={() => setOpen(open === l.id ? null : l.id)}>
                  <td>{open === l.id ? <ChevronDown size={15} /> : <ChevronRight size={15} />}</td>
                  <td><span className="font-medium">{l.product}</span> <span className="text-xs text-zinc-500">({l.language})</span> {l.is_demo && <DemoBadge />}
                    <div className="text-xs text-zinc-500">{formatDate(l.ordered_at)}{l.location ? ` · ${l.location}` : ""}
                      {l.remaining > 0 && daysHere(l) > 0 && <span className={daysHere(l) >= OLD_AFTER_DAYS ? "text-amber-700 dark:text-amber-400" : ""}> · {daysHere(l)} {daysHere(l) === 1 ? "dag" : "dagen"}</span>}</div></td>
                  <td>{l.shop ?? "—"} <Badge tone={l.source === "app" ? "blue" : "gray"}>{l.source === "app" ? "bestelling" : "zelf toegevoegd"}</Badge></td>
                  <td className="text-right tabular-nums">{l.remaining} / {l.quantity}</td>
                  <td className="text-right tabular-nums">{formatMoney(l.unit_cost_cents)}</td>
                  <td className="text-right tabular-nums">{formatMoney(l.unit_value_cents)}
                    {l.value_basis !== "market" && <div className="text-[11px] text-zinc-500">{l.value_basis === "estimate" ? "schatting" : "onbekend"}</div>}</td>
                  <td className="text-right tabular-nums"><Amount cents={l.unrealized_profit_cents} />
                    {l.unrealized_profit_cents !== null && l.cost_on_hand_cents > 0 && <div className="text-[11px] text-zinc-500">{formatPct(l.unrealized_profit_cents / l.cost_on_hand_cents * 100)} van je inkoop</div>}</td>
                  <td className="text-right tabular-nums">{l.sold ? <Amount cents={l.realized_profit_cents} /> : <span className="text-zinc-500">—</span>}</td>
                  <td className="text-right">{l.remaining > 0 && <Button variant="secondary" className="py-1" onClick={(e) => { e.stopPropagation(); setSelling(l); }}>Verkocht</Button>}</td>
                </tr>
                {open === l.id && (
                  <tr><td colSpan={9} className="bg-zinc-50 dark:bg-zinc-950/40">
                    <div className="space-y-3 py-1">
                      <p className="text-xs text-zinc-500">{l.quantity}× gekocht voor {formatMoney(l.unit_price_cents)} + {formatMoney(l.shipping_cents)} verzending = {formatMoney(l.total_cents)}{l.order_reference ? ` · bestelling ${l.order_reference}` : ""}{l.order_reference && <CopyButton text={l.order_reference} what="Bestelnummer" />}. Waarde: {l.value_basis_text}.{l.notes ? ` Notitie: ${l.notes}` : ""}</p>
                      {l.sales.length > 0 ? (
                        <div className="overflow-x-auto"><table className="w-full min-w-xl text-sm [&_td]:py-1 [&_th]:py-1">
                          <thead><tr className="text-xs text-zinc-500"><th className="text-left">Verkocht</th><th className="text-left">Platform</th><th className="text-right">Aantal</th><th className="text-right">Omzet</th><th className="text-right">Kosten</th><th className="text-right">Inkoop</th><th className="text-right">Winst</th><th></th></tr></thead>
                          <tbody>{l.sales.map((x) => (
                            <tr key={x.id}><td>{formatDate(x.sold_at)}</td><td>{platformLabel(x.platform)}</td><td className="text-right">{x.quantity}</td>
                              <td className="text-right tabular-nums">{formatMoney(x.revenue_cents)}</td><td className="text-right tabular-nums">{formatMoney(x.selling_costs_cents)}</td>
                              <td className="text-right tabular-nums">{formatMoney(x.cost_basis_cents)}</td><td className="text-right tabular-nums"><Amount cents={x.profit_cents} /></td>
                              <td className="text-right"><SaleButtons sale={x} lot={l} onEdit={() => setEditSale({ lot: l, sale: x })} reload={refresh} /></td></tr>
                          ))}</tbody>
                        </table></div>
                      ) : <p className="text-xs text-zinc-500">Nog niets van verkocht.</p>}
                      <div className="flex flex-wrap gap-4">
                      <button className="text-xs text-blue-600 hover:underline dark:text-blue-400" onClick={() => setEditing(l)}>Regel aanpassen</button>
                      {l.source === "manual" && <button className="text-xs text-red-600 hover:underline dark:text-red-400" onClick={() => void del(`/api/inventory/lots/${l.id}`, `${l.quantity}× ${l.product} uit je voorraad verwijderen?`, "Voorraadregel verwijderd.")}>Regel verwijderen</button>}</div>
                    </div>
                  </td></tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </Table>
      )}
      {tab === "stock" && lots.length > 0 && <p className="text-xs text-zinc-500">Bij “nog te verdienen” zijn de verkoopkosten uit Instellingen al afgetrokken.</p>}
      {adding && <Modal wide title="Voorraad toevoegen" onClose={() => setAdding(false)}><AddLot onDone={() => { setAdding(false); toast("Toegevoegd aan je voorraad."); refresh(); }} /></Modal>}
      {editing && <Modal wide title={`Aanpassen: ${editing.product}`} onClose={() => setEditing(null)}><EditLot lot={editing} onDone={() => { setEditing(null); toast("Voorraadregel aangepast."); refresh(); }} /></Modal>}
      {selling && <Modal wide title={`Verkocht: ${selling.product}`} onClose={() => setSelling(null)}><SellForm lot={selling} platforms={platforms ?? []} onDone={() => { setSelling(null); toast("Verkoop opgeslagen."); refresh(); }} /></Modal>}
      {editSale && <Modal wide title={`Verkoop aanpassen: ${editSale.lot.product}`} onClose={() => setEditSale(null)}>
        <SellForm lot={editSale.lot} sale={editSale.sale} platforms={platforms ?? []} onDone={() => { setEditSale(null); toast("Verkoop aangepast."); refresh(); }} /></Modal>}
    </div>
  );
}

function FromLink() {
  // A link with another search or action starts the page afresh.
  return <Inventory key={useSearchParams().toString()} />;
}

export default function InventoryPage() {
  return <Suspense fallback={<Loading />}><FromLink /></Suspense>;
}
