"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Bell, Boxes, CalendarDays, CircleCheck, Package, Radar, RefreshCw, ShoppingCart, Store, Target, TrendingUp, Wallet,
} from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Button, Card, DemoBadge, EmptyState, LoadError, Loading, StatTile, Amount } from "@/components/ui";
import { PriceChart, ScanChart, StockChart } from "@/components/charts";
import { api, formatDate, formatDateTime, formatMoney, timeAgo, formatPct } from "@/lib/api";
import { useAutoRefresh } from "@/lib/useApi";

type Overview = {
  generated_at: string;
  demo_data_present: boolean;
  last_scan_at: string | null;
  counts: Record<
    "products_total" | "products_monitored" | "shops_total" | "shops_active" | "products_in_stock" | "sets_total" | "unread_alerts" | "opportunities" | "potential_profit_cents" | "purchases_active" | "purchases_ready" | "units_on_hand" | "inventory_cost_cents" | "profit_month_cents" | "revenue_month_cents",
    number
  > & { opportunities_include_demo: boolean; budget_remaining_cents: number | null; budget_total_cents: number | null; inventory_value_cents: number | null };
  pending_modules: Record<string, string>;
  upcoming_releases: { id: number; name: string; code: string; language: string; release_date: string; days_until: number; is_demo: boolean }[];
  recent_price_changes: { product: string; shop: string | null; kind: string; old_price_cents: number; new_price_cents: number; currency: string; observed_at: string; source: string; is_demo: boolean }[];
  recent_scans: { id: number; shop: string | null; product: string | null; result: string; message: string | null; started_at: string; is_demo: boolean }[];
  charts: {
    stock_availability: { date: string; in_stock: number; observations: number }[];
    average_retail_price: { date: string; avg_price_cents: number; observations: number }[];
    scanner_activity: { date: string; success: number; error: number }[];
  };
};

const More = ({ href }: { href: string }) => <Link href={href} className="text-xs font-medium text-blue-600 hover:underline dark:text-blue-400">Alles</Link>;

/** What is worth doing now. Empty when there is nothing, so it never becomes noise. */
function Todo({ data }: { data: Overview }) {
  const { counts } = data;
  const used = counts.budget_total_cents && counts.budget_remaining_cents !== null ? counts.budget_remaining_cents / counts.budget_total_cents : 1;
  const soon = data.upcoming_releases.filter((r) => r.days_until <= 7);
  const items: [text: string, href: string][] = [];
  if (counts.unread_alerts) items.push([counts.unread_alerts === 1 ? "Bekijk 1 nieuwe melding" : `Bekijk ${counts.unread_alerts} nieuwe meldingen`, "/stock#meldingen"]);
  if (counts.purchases_ready) items.push([counts.purchases_ready === 1 ? "Er staat 1 aankoop klaar" : `Er staan ${counts.purchases_ready} aankopen klaar`, "/purchases"]);
  if (soon.length) items.push([`${soon[0].name} komt ${soon[0].days_until === 0 ? "vandaag" : soon[0].days_until === 1 ? "morgen" : `over ${soon[0].days_until} dagen`} uit${soon.length > 1 ? ` (en nog ${soon.length - 1})` : ""}`, "/releases"]);
  if (used < 0) items.push(["Je zit over je budget heen", "/budget"]);
  else if (used < 0.2) items.push([`Nog maar ${formatMoney(counts.budget_remaining_cents)} budget over`, "/budget"]);
  if (!items.length) return null;
  return (
    <Card title="Nu te doen">
      <ul className="flex flex-wrap gap-2">
        {items.map(([text, href]) => <li key={text}><Link href={href} className="inline-block rounded-full border border-blue-300 bg-blue-50 px-3 py-1.5 text-sm text-blue-800 hover:bg-blue-100 dark:border-blue-900 dark:bg-blue-950/50 dark:text-blue-200">{text}</Link></li>)}
      </ul>
    </Card>
  );
}

export default function OverviewPage() {
  const admin = Boolean(useAuth().status?.is_platform_admin);
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await api<Overview>("/api/overview"));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Het overzicht kon niet worden geladen");
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- load dashboard data on mount
    void load();
  }, [load]);
  useAutoRefresh(load, 120_000);
  useEffect(() => { document.title = "Overzicht · LootTracker"; }, []);

  if (error && !data) return <LoadError text={error} retry={load} />;
  if (!data) return <Loading rows={5} />;

  const { counts, charts } = data;
  const isEmpty = counts.products_total === 0 && counts.shops_total === 0 && counts.sets_total === 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Overzicht</h1>
          <p className="text-sm text-zinc-500">
            Bijgewerkt {formatDateTime(data.generated_at)} · laatste controle {timeAgo(data.last_scan_at)}
          </p>
        </div>
        <Button variant="secondary" onClick={() => void load()} className="flex items-center gap-2">
          <RefreshCw size={14} aria-hidden /> Vernieuwen
        </Button>
      </div>

      {data.demo_data_present && (
        <Alert kind="info">
          <strong>Er staan voorbeeldgegevens in de app.</strong> Regels met <DemoBadge /> zijn verzonnen, geen echte prijzen of voorraad.
          Verwijder ze bij <Link className="underline" href="/settings">Instellingen</Link>.
        </Alert>
      )}
      {isEmpty && (
        <Alert kind="info">
          Je volgt nog niets. Kies een product bij <Link className="underline" href="/products">Producten</Link> en
          koppel er een winkel aan. {admin && <>Eerst rondkijken? Laad voorbeeldgegevens bij <Link className="underline" href="/settings">Instellingen</Link>.</>}
        </Alert>
      )}

      <Todo data={data} />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4">
        <StatTile label="Gevolgde producten" value={counts.products_monitored} icon={Package} href="/products"
          hint={`${counts.products_total} producten in je lijst`} />
        <StatTile label="Winkels" value={counts.shops_total} icon={Store} href="/shops" hint={`${counts.shops_active} automatisch gecontroleerd`} />
        <StatTile label="Nu op voorraad" value={counts.products_in_stock} icon={CircleCheck} href="/stock?status=in_stock" hint="Producten die bij minstens één winkel te koop zijn" />
        <StatTile label="Komende releases" value={data.upcoming_releases.length} icon={CalendarDays} href="/releases" hint="Sets die nog uitkomen" />
        <StatTile label="Nieuwe meldingen" value={counts.unread_alerts} icon={Bell} href="/stock#meldingen" hint="Ongelezen: weer op voorraad, nieuw of goedkoper" />
        <StatTile label="Kansen" value={<span className="flex items-center gap-1.5">{counts.opportunities}{counts.opportunities_include_demo && <DemoBadge />}</span>} icon={Radar} href="/opportunities" hint="Beoordeeld als interessant of uitstekend" />
        <StatTile label="Winst deze maand" value={<Amount cents={counts.profit_month_cents} />} icon={TrendingUp} href="/inventory" hint={counts.revenue_month_cents ? `Uit ${formatMoney(counts.revenue_month_cents)} omzet` : "Deze maand nog niets verkocht"} />
        <StatTile label="Mogelijke winst" value={formatMoney(counts.potential_profit_cents)} icon={Target} href="/opportunities" hint="Schatting: normale prijs × gewenst aantal" />
        <StatTile label="Waarde voorraad" value={counts.inventory_value_cents == null ? formatMoney(counts.inventory_cost_cents) : formatMoney(counts.inventory_value_cents)} icon={Boxes} href="/inventory"
          hint={counts.inventory_value_cents == null ? `${counts.units_on_hand} stuks, tegen inkoopprijs (marktwaarde onbekend)` : `${counts.units_on_hand} stuks · ingekocht voor ${formatMoney(counts.inventory_cost_cents)}`} />
        <StatTile label="Budget over" value={counts.budget_total_cents == null ? "Geen limiet" : formatMoney(counts.budget_remaining_cents)} icon={Wallet} href="/budget"
          hint={counts.budget_total_cents == null ? "Stel een totaalbudget in bij Budget" : `Van ${formatMoney(counts.budget_total_cents)}, na gereserveerd en uitgegeven`} />
        <StatTile label="Open aankopen" value={counts.purchases_active} icon={ShoppingCart} href="/purchases" hint={`${counts.purchases_ready} klaar om te bekijken of bevestigd`} />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Beschikbaarheid" subtitle="Hoe vaak een product op voorraad was bij een controle, per dag (30 dagen)">
          {charts.stock_availability.length ? <StockChart data={charts.stock_availability} /> : <EmptyState>Nog geen controles gedaan.</EmptyState>}
        </Card>
        <Card title="Gemiddelde winkelprijs" subtitle="Gemiddelde over alle gevolgde producten, per dag">
          {charts.average_retail_price.length ? <PriceChart data={charts.average_retail_price} /> : <EmptyState>Nog geen prijzen bekend.</EmptyState>}
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Komende releases" action={<More href="/releases" />}>
          {data.upcoming_releases.length ? (
            <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {data.upcoming_releases.map((r) => (
                <li key={r.id} className="flex items-center justify-between gap-2 py-2 text-sm">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 font-medium">{r.is_demo && <DemoBadge />}<span className="truncate">{r.name}</span></div>
                    <div className="text-xs text-zinc-500">{r.code} · {r.language} · {formatDate(r.release_date)}</div>
                  </div>
                  <span className="shrink-0 text-xs text-zinc-500">{r.days_until === 0 ? "vandaag" : r.days_until === 1 ? "morgen" : `over ${r.days_until} dagen`}</span>
                </li>
              ))}
            </ul>
          ) : <EmptyState>Nog geen komende releases toegevoegd.</EmptyState>}
        </Card>

        <Card title="Laatste prijswijzigingen" action={<More href="/prices" />}>
          {data.recent_price_changes.length ? (
            <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {data.recent_price_changes.map((c, i) => {
                const down = c.new_price_cents < c.old_price_cents;
                return (
                  <li key={i} className="py-2 text-sm">
                    <div className="flex items-center gap-1.5 font-medium">{c.is_demo && <DemoBadge />}<span className="truncate">{c.product}</span></div>
                    <div className="truncate text-xs text-zinc-500">{c.shop ?? c.source} · {timeAgo(c.observed_at)}</div>
                    <div className="text-xs">
                      <span className="tabular-nums text-zinc-500">
                        {formatMoney(c.old_price_cents, c.currency)} →{" "}
                        <span className={down ? "font-semibold text-green-700 dark:text-green-400" : "font-semibold text-red-700 dark:text-red-400"}>
                          {formatMoney(c.new_price_cents, c.currency)} {down ? "▼" : "▲"} {formatPct(Math.abs(c.new_price_cents / c.old_price_cents - 1) * 100)}
                        </span>
                      </span>
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : <EmptyState>Geen prijswijzigingen in de laatste 30 dagen.</EmptyState>}
        </Card>

        <Card title="Laatste controles" action={<More href="/stock" />}>
          {data.recent_scans.length ? (
            <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {data.recent_scans.map((s) => (
                <li key={s.id} className="flex items-start justify-between gap-2 py-2 text-sm">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">{s.is_demo && <DemoBadge />}<span className="truncate">{s.product ?? "—"}</span></div>
                    <div className="truncate text-xs text-zinc-500">{s.shop ?? "—"} · {timeAgo(s.started_at)}{s.message ? ` · ${s.message}` : ""}</div>
                  </div>
                  <span className={`shrink-0 rounded px-1.5 py-0.5 text-[11px] font-medium ${s.result === "success"
                    ? "bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300"
                    : "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300"}`}>
                    {s.result === "success" ? "✓ Gelukt" : "✕ Mislukt"}
                  </span>
                </li>
              ))}
            </ul>
          ) : <EmptyState>Nog geen controles gedaan.</EmptyState>}
        </Card>
      </div>

      <Card title="Controles per dag" subtitle="Hoeveel controles lukten en mislukten">
        {charts.scanner_activity.length ? <ScanChart data={charts.scanner_activity} /> : <EmptyState>Nog geen controles gedaan.</EmptyState>}
      </Card>
    </div>
  );
}
