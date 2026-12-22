"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Bell, Boxes, CalendarDays, CircleCheck, Package, Radar, RefreshCw, ShoppingCart, Store, TrendingUp, Wallet,
} from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Button, Card, DemoBadge, EmptyState, StatTile } from "@/components/ui";
import { PriceChart, ScanChart, StockChart } from "@/components/charts";
import { api, formatDateTime, formatMoney, timeAgo } from "@/lib/api";

type Overview = {
  generated_at: string;
  demo_data_present: boolean;
  last_scan_at: string | null;
  counts: Record<
    "products_total" | "products_monitored" | "shops_total" | "shops_active" | "products_in_stock" | "sets_total" | "unread_alerts" | "opportunities" | "potential_profit_cents" | "purchases_active" | "purchases_ready" | "units_on_hand" | "inventory_cost_cents",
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

export default function OverviewPage() {
  const admin = Boolean(useAuth().status?.is_platform_admin);
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await api<Overview>("/api/overview"));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load the overview");
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- load dashboard data on mount
    void load();
  }, [load]);

  if (error) return <Alert>{error}</Alert>;
  if (!data) return <p className="text-sm text-zinc-500">Loading overview…</p>;

  const { counts, charts } = data;
  const isEmpty = counts.products_total === 0 && counts.shops_total === 0 && counts.sets_total === 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Overview</h1>
          <p className="text-sm text-zinc-500">
            Updated {formatDateTime(data.generated_at)} · last scan {timeAgo(data.last_scan_at)}
          </p>
        </div>
        <Button variant="secondary" onClick={() => void load()} className="flex items-center gap-2">
          <RefreshCw size={14} aria-hidden /> Refresh
        </Button>
      </div>

      {data.demo_data_present && (
        <Alert kind="info">
          <strong>Demo data is loaded.</strong> Rows marked <DemoBadge /> are fictional examples, not real prices or stock.
          Remove them in <Link className="underline" href="/settings">Settings</Link>.
        </Alert>
      )}
      {isEmpty && (
        <Alert kind="info">
          Nothing is being monitored yet. Choose a product in the <Link className="underline" href="/products">Product Manager</Link> and
          link a shop to it. {admin && <>To look around first, load demo data from <Link className="underline" href="/settings">Settings</Link>.</>}
        </Alert>
      )}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
        <StatTile label="Monitored products" value={counts.products_monitored} icon={Package}
          hint={`${counts.products_total} products in catalogue`} />
        <StatTile label="Shops" value={counts.shops_total} icon={Store} hint={`${counts.shops_active} actively monitored`} />
        <StatTile label="In stock now" value={counts.products_in_stock} icon={CircleCheck} hint="Products in stock at ≥1 shop (latest check)" />
        <StatTile label="Upcoming releases" value={data.upcoming_releases.length} icon={CalendarDays} hint="Sets with a future release date" />
        <StatTile label="New stock alerts" value={counts.unread_alerts} icon={Bell} hint="Unread restock / new listing / price drop alerts" />
        <StatTile label="Opportunities" value={<span className="flex items-center gap-1.5">{counts.opportunities}{counts.opportunities_include_demo && <DemoBadge />}</span>} icon={Radar} hint="Rated Interesting or Excellent" />
        <StatTile label="Potential profit" value={formatMoney(counts.potential_profit_cents)} icon={TrendingUp} hint="Theoretical: normal scenario × desired quantity" />
        <StatTile label="Inventory value" value={counts.inventory_value_cents == null ? formatMoney(counts.inventory_cost_cents) : formatMoney(counts.inventory_value_cents)} icon={Boxes}
          hint={counts.inventory_value_cents == null ? `${counts.units_on_hand} units on hand, at cost (no market value known)` : `${counts.units_on_hand} units on hand · cost ${formatMoney(counts.inventory_cost_cents)}`} />
        <StatTile label="Available budget" value={counts.budget_total_cents == null ? "Not set" : formatMoney(counts.budget_remaining_cents)} icon={Wallet}
          hint={counts.budget_total_cents == null ? "Set a total budget on the Purchases page" : `Of ${formatMoney(counts.budget_total_cents)} total, after reserved and spent`} />
        <StatTile label="Open purchases" value={counts.purchases_active} icon={ShoppingCart} hint={`${counts.purchases_ready} ready for your review or confirmed`} />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Stock availability" subtitle="Share of shop checks that found the product in stock, per day (last 30 days)">
          {charts.stock_availability.length ? <StockChart data={charts.stock_availability} /> : <EmptyState>No stock checks recorded yet.</EmptyState>}
        </Card>
        <Card title="Average retail price" subtitle="Average shop price across all observed products, per day">
          {charts.average_retail_price.length ? <PriceChart data={charts.average_retail_price} /> : <EmptyState>No prices recorded yet.</EmptyState>}
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card title="Upcoming releases">
          {data.upcoming_releases.length ? (
            <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {data.upcoming_releases.map((r) => (
                <li key={r.id} className="flex items-center justify-between gap-2 py-2 text-sm">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 font-medium">{r.is_demo && <DemoBadge />}<span className="truncate">{r.name}</span></div>
                    <div className="text-xs text-zinc-500">{r.code} · {r.language} · {r.release_date}</div>
                  </div>
                  <span className="shrink-0 text-xs text-zinc-500">in {r.days_until} d</span>
                </li>
              ))}
            </ul>
          ) : <EmptyState>No upcoming releases added.</EmptyState>}
        </Card>

        <Card title="Recent price changes">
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
                          {formatMoney(c.new_price_cents, c.currency)} {down ? "▼" : "▲"}
                        </span>
                      </span>
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : <EmptyState>No price changes in the last 30 days.</EmptyState>}
        </Card>

        <Card title="Recent scanner activity">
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
                    {s.result === "success" ? "✓ OK" : "✕ Error"}
                  </span>
                </li>
              ))}
            </ul>
          ) : <EmptyState>No scans or manual checks yet.</EmptyState>}
        </Card>
      </div>

      <Card title="Scanner activity" subtitle="Scans per day, split by result">
        {charts.scanner_activity.length ? <ScanChart data={charts.scanner_activity} /> : <EmptyState>No scans recorded yet.</EmptyState>}
      </Card>
    </div>
  );
}
