"use client";

import { useMemo, useState } from "react";
import { Coins, Percent, Receipt, TrendingUp } from "lucide-react";
import { ExportButton, FilterSummary, SearchBox, SortSelect, SortTh } from "@/components/List";
import { SellForm, type PlatformFees } from "@/components/inventory/forms";
import { Modal } from "@/components/Modal";
import { Amount, Card, DemoBadge, EmptyState, Select, StatTile, Table } from "@/components/ui";
import { api, formatDate, formatMoney, formatPct, parseTime, platformLabel } from "@/lib/api";
import { confirmAction, toast } from "@/lib/feedback";
import { excelDate, inEuros, matches, useSaved, useSort } from "@/lib/list";
import type { Lot, SaleRow } from "@/lib/types";

type Sale = SaleRow & { lot: Lot };

const PERIODS: Record<string, string> = {
  all: "Alles", week: "Deze week", month: "Deze maand", last: "Vorige maand", quarter: "Laatste 90 dagen", year: "Dit jaar", lastyear: "Vorig jaar",
};

/** Start and end (not included) of a period, in the time zone of the person who looks. */
export function periodRange(period: string, now = new Date()): [Date | null, Date | null] {
  const y = now.getFullYear(), m = now.getMonth(), d = now.getDate();
  if (period === "week") return [new Date(y, m, d - ((now.getDay() + 6) % 7)), null];
  if (period === "month") return [new Date(y, m, 1), null];
  if (period === "last") return [new Date(y, m - 1, 1), new Date(y, m, 1)];
  if (period === "quarter") return [new Date(y, m, d - 90), null];
  if (period === "year") return [new Date(y, 0, 1), null];
  if (period === "lastyear") return [new Date(y - 1, 0, 1), new Date(y, 0, 1)];
  return [null, null];
}

type Group = { name: string; quantity: number; revenue: number; profit: number };

function groupBy(sales: Sale[], name: (s: Sale) => string): Group[] {
  const groups = new Map<string, Group>();
  for (const s of sales) {
    const g = groups.get(name(s)) ?? { name: name(s), quantity: 0, revenue: 0, profit: 0 };
    g.quantity += s.quantity; g.revenue += s.revenue_cents; g.profit += s.profit_cents;
    groups.set(g.name, g);
  }
  return [...groups.values()].sort((a, b) => b.profit - a.profit);
}

function GroupList({ groups }: { groups: Group[] }) {
  const most = Math.max(...groups.map((g) => Math.abs(g.profit)), 1);
  return (
    <ul className="space-y-3">
      {groups.slice(0, 5).map((g) => (
        <li key={g.name} className="text-sm">
          <div className="flex justify-between gap-3"><span className="min-w-0 truncate">{g.name}</span><span className="shrink-0 font-medium tabular-nums"><Amount cents={g.profit} /></span></div>
          <div className="mt-1 h-1.5 rounded-full bg-zinc-200 dark:bg-zinc-800" aria-hidden>
            <div className={`h-1.5 rounded-full ${g.profit < 0 ? "bg-red-600 dark:bg-red-400" : "bg-blue-600 dark:bg-blue-400"}`} style={{ width: `${Math.abs(g.profit) / most * 100}%` }} />
          </div>
          <div className="mt-0.5 text-xs text-zinc-500">{g.quantity} verkocht · {formatMoney(g.revenue)} omzet{g.revenue > 0 ? ` · ${formatPct(g.profit / g.revenue * 100)} marge` : ""}</div>
        </li>
      ))}
      {groups.length > 5 && <li className="text-xs text-zinc-500">En nog {groups.length - 5} andere.</li>}
    </ul>
  );
}

/** Everything that was sold, per period and platform, with what it earned. */
export function SalesTab({ lots, platforms, reload }: { lots: Lot[]; platforms: PlatformFees[]; reload: () => void }) {
  const [period, setPeriod] = useSaved("verkopen-periode", "all");
  const [platform, setPlatform] = useSaved("verkopen-platform", "");
  const [query, setQuery] = useSaved("verkopen-zoek", "");
  const [editing, setEditing] = useState<Sale | null>(null);

  const all = useMemo<Sale[]>(() => lots.flatMap((lot) => lot.sales.map((s) => ({ ...s, lot })))
    .sort((a, b) => parseTime(b.sold_at).getTime() - parseTime(a.sold_at).getTime()), [lots]);
  const found = useMemo(() => {
    const [from, to] = periodRange(period);
    return all.filter((s) => {
      const when = parseTime(s.sold_at);
      return (!from || when >= from) && (!to || when < to) && (!platform || s.platform === platform) && matches(query, s.lot.product, s.reference, s.notes);
    });
  }, [all, period, platform, query]);
  const [rows, sort] = useSort("verkopen", found, {
    when: (s) => parseTime(s.sold_at).getTime(), product: (s) => s.lot.product, platform: (s) => platformLabel(s.platform), quantity: (s) => s.quantity,
    revenue: (s) => s.revenue_cents, costs: (s) => s.selling_costs_cents, profit: (s) => s.profit_cents,
  });

  if (!all.length) return <EmptyState>Nog niets verkocht. Klik bij een voorraadregel op “Verkocht” zodra je iets verkoopt.</EmptyState>;

  const sum = (read: (s: Sale) => number) => found.reduce((total, s) => total + read(s), 0);
  const revenue = sum((s) => s.revenue_cents), profit = sum((s) => s.profit_cents), costs = sum((s) => s.selling_costs_cents), units = sum((s) => s.quantity);
  const used = [...new Set(all.map((s) => s.platform))];
  const filtered = period !== "all" || platform !== "" || query !== "";

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
        <SearchBox value={query} onChange={setQuery} placeholder="Product of bestelnummer…" className="col-span-2 sm:w-64" />
        <div className="sm:w-44"><Select aria-label="Periode" value={period} onChange={(e) => setPeriod(e.target.value)}>
          {Object.entries(PERIODS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </Select></div>
        <div className="sm:w-44"><Select aria-label="Platform" value={platform} onChange={(e) => setPlatform(e.target.value)}>
          <option value="">Alle platformen</option>
          {used.map((p) => <option key={p} value={p}>{platformLabel(p)}</option>)}
        </Select></div>
        <SortSelect sort={sort} options={[["when", false, "Oudste eerst"], ["profit", true, "Meeste winst"], ["profit", false, "Minste winst"], ["revenue", true, "Hoogste omzet"]]} />
        <div className="hidden flex-1 sm:block" />
        <ExportButton name="verkopen" rows={rows} columns={[
          ["Verkocht op", (s) => excelDate(s.sold_at)], ["Product", (s) => s.lot.product], ["Taal", (s) => s.lot.language], ["Platform", (s) => platformLabel(s.platform)],
          ["Aantal", (s) => s.quantity], ["Prijs per stuk", (s) => inEuros(s.sale_price_cents)], ["Omzet", (s) => inEuros(s.revenue_cents)],
          ["Platformkosten", (s) => inEuros(s.fees_cents)], ["Verzendkosten", (s) => inEuros(s.shipping_cost_cents)], ["Overige kosten", (s) => inEuros(s.other_costs_cents)],
          ["Inkoop", (s) => inEuros(s.cost_basis_cents)], ["Winst", (s) => inEuros(s.profit_cents)], ["Bestelnummer", (s) => s.reference], ["Notitie", (s) => s.notes],
        ]} />
      </div>
      <FilterSummary shown={found.length} total={all.length} one="verkoop" many="verkopen" clear={filtered ? () => { setPeriod("all"); setPlatform(""); setQuery(""); } : undefined} />
      {found.length === 0 ? <EmptyState>Geen verkopen met deze filters.</EmptyState> : <>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatTile label="Omzet" icon={Coins} value={formatMoney(revenue)} hint={`${units} ${units === 1 ? "stuk" : "stuks"} verkocht`} />
          <StatTile label="Verkoopkosten" icon={Receipt} value={formatMoney(costs)} hint="Platform, verzending en overig" />
          <StatTile label="Winst" icon={TrendingUp} value={<Amount cents={profit} />} hint={`Gemiddeld ${formatMoney(units ? Math.round(profit / units) : 0)} per stuk`} />
          <StatTile label="Marge" icon={Percent} value={revenue > 0 ? formatPct(profit / revenue * 100) : "—"} hint="Winst als deel van de omzet" />
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          <Card title="Winst per platform"><GroupList groups={groupBy(found, (s) => platformLabel(s.platform))} /></Card>
          <Card title="Winst per product"><GroupList groups={groupBy(found, (s) => `${s.lot.product} (${s.lot.language})`)} /></Card>
        </div>
        <Table label="Verkopen">
          <thead><tr><SortTh by="product" sort={sort}>Product</SortTh><SortTh by="when" sort={sort}>Verkocht op</SortTh><SortTh by="platform" sort={sort}>Platform</SortTh>
            <SortTh by="quantity" sort={sort} right>Aantal</SortTh><SortTh by="revenue" sort={sort} right>Omzet</SortTh><SortTh by="costs" sort={sort} right>Kosten</SortTh>
            <SortTh by="profit" sort={sort} right>Winst</SortTh><th></th></tr></thead>
          <tbody>{rows.map((s) => (
            <tr key={s.id}>
              <td><span className="font-medium">{s.lot.product}</span> <span className="text-xs text-zinc-500">({s.lot.language})</span> {s.is_demo && <DemoBadge />}
                {(s.reference || s.notes) && <div className="text-xs text-zinc-500">{[s.reference, s.notes].filter(Boolean).join(" · ")}</div>}</td>
              <td className="whitespace-nowrap">{formatDate(s.sold_at)}</td>
              <td>{platformLabel(s.platform)}</td>
              <td className="text-right tabular-nums">{s.quantity}</td>
              <td className="text-right tabular-nums">{formatMoney(s.revenue_cents)}</td>
              <td className="text-right tabular-nums">{formatMoney(s.selling_costs_cents)}</td>
              <td className="text-right font-medium tabular-nums"><Amount cents={s.profit_cents} /></td>
              <td className="whitespace-nowrap text-right text-xs"><SaleButtons sale={s} lot={s.lot} onEdit={() => setEditing(s)} reload={reload} /></td>
            </tr>
          ))}</tbody>
        </Table>
      </>}
      {editing && <Modal wide title={`Verkoop aanpassen: ${editing.lot.product}`} onClose={() => setEditing(null)}>
        <SellForm lot={editing.lot} sale={editing} platforms={platforms} onDone={() => { setEditing(null); toast("Verkoop aangepast."); reload(); }} /></Modal>}
    </div>
  );
}

export function SaleButtons({ sale, lot, onEdit, reload }: { sale: SaleRow; lot: Lot; onEdit: () => void; reload: () => void }) {
  return (
    <span className="inline-flex gap-3">
      <button className="text-xs text-blue-600 hover:underline dark:text-blue-400" onClick={onEdit}>aanpassen</button>
      <button className="text-xs text-red-600 hover:underline dark:text-red-400" onClick={async () => {
        if (!(await confirmAction(`Deze verkoop van ${sale.quantity}× ${lot.product} verwijderen? De stuks komen terug in je voorraad.`))) return;
        await api(`/api/sales/${sale.id}`, { method: "DELETE" });
        toast("Verkoop verwijderd.");
        reload();
      }}>verwijderen</button>
    </span>
  );
}
