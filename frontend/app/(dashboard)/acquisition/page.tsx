"use client";

import { useState } from "react";
import Link from "next/link";
import { Alert, Badge, Button, Card, DemoBadge, EmptyState, Input, PageHeader, Select, StatTile, Table } from "@/components/ui";
import { api, formatDateTime, formatMoney } from "@/lib/api";
import type { PlanLine, PlanPreview, PlanSummary, Product, SavedPlan, SourceComparison } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { Coins, PackageCheck, Store, TrendingUp } from "lucide-react";

const STRATEGY = { cheapest: "Cheapest total", fewest_shops: "Fewest shops" } as const;

function Lines({ lines }: { lines: PlanLine[] }) {
  return (
    <Table>
      <thead><tr><th>Shop</th><th className="text-right">Qty</th><th className="text-right">Per unit</th><th className="text-right">Shipping</th><th className="text-right">Line total</th><th>Limit</th><th>Notes</th></tr></thead>
      <tbody>{lines.map((l) => (
        <tr key={l.shop_id}>
          <td className="font-medium">{l.shop} {l.is_demo && <DemoBadge />}</td>
          <td className="text-right tabular-nums">{l.quantity}</td>
          <td className="text-right tabular-nums">{formatMoney(l.unit_price_cents)}</td>
          <td className="text-right tabular-nums">{formatMoney(l.shipping_cents)}</td>
          <td className="text-right font-medium tabular-nums">{formatMoney(l.line_total_cents)}</td>
          <td className="text-xs text-zinc-500">{l.limit_reason ?? "none recorded"}</td>
          <td className="text-xs text-zinc-500">{l.notes?.join(" · ")}</td>
        </tr>
      ))}</tbody>
    </Table>
  );
}

function Summary({ s }: { s: PlanSummary }) {
  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatTile label="Units planned" icon={PackageCheck} value={`${s.planned_units} / ${s.requested}`} hint={s.shortfall ? `${s.shortfall} short` : "Full quantity covered"} />
        <StatTile label="Shops" icon={Store} value={s.shops_used} hint={`Excluded: ${s.excluded.length}`} />
        <StatTile label="Total cost" icon={Coins} value={formatMoney(s.total_cents)} hint={`Avg ${formatMoney(s.avg_unit_cost_cents)} per unit incl. ${formatMoney(s.shipping_cents)} shipping`} />
        <StatTile label="Expected profit" icon={TrendingUp} value={formatMoney(s.expected_profit_cents)} hint={s.expected_roi_pct != null ? `${s.expected_roi_pct}% ROI · ${s.profit_basis}` : s.profit_basis} />
      </div>
      {s.includes_demo && <Alert kind="info">This plan uses demo stock data. It is for exploring the app only.</Alert>}
      {s.warnings.map((w) => <Alert key={w} kind="info">{w}</Alert>)}
      {s.excluded.length > 0 && (
        <div className="text-sm"><span className="font-medium">Left out: </span>
          {s.excluded.map((e) => <span key={e.shop_id} className="mr-3 text-zinc-500">{e.shop} ({e.reason})</span>)}</div>
      )}
    </div>
  );
}

function Planner({ products, onSaved }: { products: Product[]; onSaved: () => void }) {
  const [product, setProduct] = useState("");
  const [qty, setQty] = useState("5");
  const [strategy, setStrategy] = useState<keyof typeof STRATEGY>("cheapest");
  const [preview, setPreview] = useState<PlanPreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const body = () => JSON.stringify({ product_id: Number(product), quantity: Number(qty), strategy });
  return (
    <Card title="Plan a multi-shop purchase" subtitle="Spreads the quantity over shops with stock, within each shop's limit, your maximum quantity and your budget. Shops that forbid resale are left out.">
      <form className="grid items-end gap-3 sm:grid-cols-[2fr_1fr_1fr_auto]" onSubmit={async (e) => {
        e.preventDefault();
        try { setPreview(await api<PlanPreview>("/api/acquisition/preview", { method: "POST", body: body() })); setError(null); }
        catch (err) { setError(err instanceof Error ? err.message : "Failed"); }
      }}>
        <Select label="Product" value={product} onChange={(e) => setProduct(e.target.value)} required>
          <option value="">Choose…</option>
          {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language}){p.is_demo ? " · demo" : ""}</option>)}
        </Select>
        <Input label="Quantity" type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} required />
        <Select label="Strategy" value={strategy} onChange={(e) => setStrategy(e.target.value as keyof typeof STRATEGY)}>
          {Object.entries(STRATEGY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
        <Button type="submit">Calculate</Button>
      </form>
      {error && <div className="mt-3"><Alert>{error}</Alert></div>}
      {preview && (
        <div className="mt-5 space-y-4">
          <Summary s={preview.summary} />
          {preview.lines.length > 0 ? <Lines lines={preview.lines} /> : <EmptyState>No shop can supply this right now.</EmptyState>}
          {preview.lines.length > 0 && (
            <div className="flex justify-end">
              <Button onClick={async () => {
                try { await api("/api/acquisition/plans", { method: "POST", body: body() }); setPreview(null); onSaved(); }
                catch (err) { setError(err instanceof Error ? err.message : "Failed"); }
              }}>Save as draft plan</Button>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}

function Bulk({ products }: { products: Product[] }) {
  const [product, setProduct] = useState("");
  const [qty, setQty] = useState("24");
  const [data, setData] = useState<SourceComparison | null>(null);
  const [error, setError] = useState<string | null>(null);
  return (
    <Card title="Bulk purchase: retail vs wholesale" subtitle="Compares buying a larger quantity at retail shops with the supplier quotes you recorded in the Wholesale Finder.">
      <form className="grid items-end gap-3 sm:grid-cols-[2fr_1fr_auto]" onSubmit={async (e) => {
        e.preventDefault();
        try { setData(await api<SourceComparison>(`/api/acquisition/compare?product_id=${product}&quantity=${qty}`)); setError(null); }
        catch (err) { setError(err instanceof Error ? err.message : "Failed"); }
      }}>
        <Select label="Product" value={product} onChange={(e) => setProduct(e.target.value)} required>
          <option value="">Choose…</option>
          {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language}){p.is_demo ? " · demo" : ""}</option>)}
        </Select>
        <Input label="Quantity" type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} required />
        <Button type="submit">Compare</Button>
      </form>
      {error && <div className="mt-3"><Alert>{error}</Alert></div>}
      {data && (
        <div className="mt-5 space-y-3">
          {data.cheapest ? <Alert kind="success">Lowest cost per unit: {data.cheapest.text}</Alert> : <Alert kind="info">No source can supply this quantity right now.</Alert>}
          <Table>
            <thead><tr><th>Source</th><th className="text-right">Units</th><th className="text-right">Total</th><th className="text-right">Per unit</th><th className="text-right">Exp. profit</th><th>Notes</th></tr></thead>
            <tbody>
              <tr><td className="font-medium">Retail shops ({data.retail.summary.shops_used})</td>
                <td className="text-right tabular-nums">{data.retail.summary.planned_units}</td>
                <td className="text-right tabular-nums">{formatMoney(data.retail.summary.total_cents)}</td>
                <td className="text-right tabular-nums">{formatMoney(data.retail.summary.avg_unit_cost_cents)}</td>
                <td className="text-right tabular-nums">{formatMoney(data.retail.summary.expected_profit_cents)}</td>
                <td className="text-xs text-zinc-500">{data.retail.summary.warnings.join(" ")}</td></tr>
              {data.quotes.map((q) => (
                <tr key={q.quote_id} className={q.usable ? "" : "opacity-60"}>
                  <td className="font-medium">{q.supplier} <span className="text-xs font-normal text-zinc-500">{q.description}</span> {q.verified ? <Badge tone="green">verified</Badge> : <Badge tone="amber">lead</Badge>}</td>
                  <td className="text-right tabular-nums">{q.units}</td>
                  <td className="text-right tabular-nums">{formatMoney(q.total_cents)}</td>
                  <td className="text-right tabular-nums">{formatMoney(q.avg_unit_cost_cents)}</td>
                  <td className="text-right tabular-nums">{formatMoney(q.expected_profit_cents)}</td>
                  <td className="text-xs text-zinc-500">{q.problems.join(" · ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </Table>
          {data.quotes.length === 0 && <p className="text-xs text-zinc-500">No supplier quotes for this product yet. Add them in the <Link className="underline" href="/wholesale">Wholesale Finder</Link>.</p>}
        </div>
      )}
    </Card>
  );
}

export default function AcquisitionPage() {
  const { data: products } = useApi<Product[]>("/api/products");
  const { data: plans, reload } = useApi<SavedPlan[]>("/api/acquisition/plans");
  const [tab, setTab] = useState<"plan" | "bulk">("plan");
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const act = async (path: string, method: string, success: string) => {
    try { await api(path, { method }); setMsg({ kind: "success", text: success }); void reload(); }
    catch (err) { setMsg({ kind: "error", text: err instanceof Error ? err.message : "Failed" }); }
  };
  return (
    <div className="space-y-5">
      <PageHeader title="Multi-Shop Acquisition"
        description="Plan how to buy several units across shops without breaking any shop's purchase limit. Plans are advice: confirming one creates purchases for you to review and buy yourself." />
      <div className="flex w-fit gap-1 rounded-lg border border-zinc-200 p-1 text-sm dark:border-zinc-800" role="tablist">
        {(["plan", "bulk"] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={`rounded-md px-3 py-1.5 ${tab === t ? "bg-zinc-200 font-medium dark:bg-zinc-800" : "text-zinc-500"}`}>
            {t === "plan" ? "Multi-shop plan" : "Bulk purchase"}
          </button>
        ))}
      </div>
      {products && (tab === "plan" ? <Planner products={products} onSaved={() => { setMsg({ kind: "success", text: "Plan saved as draft." }); void reload(); }} /> : <Bulk products={products} />)}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}

      <Card title="Saved plans" subtitle="Confirming a plan creates one purchase per shop on the Purchase Manager, where every check runs again.">
        {plans && plans.length === 0 && <EmptyState>No plans saved yet.</EmptyState>}
        <div className="space-y-5">
          {plans?.map((p) => (
            <div key={p.id} className="space-y-3 border-b border-zinc-100 pb-5 last:border-0 last:pb-0 dark:border-zinc-800">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-semibold">#{p.id} · {p.desired_quantity}× {p.product}</span>
                  <span className="ml-2 text-xs text-zinc-500">{STRATEGY[p.strategy as keyof typeof STRATEGY] ?? p.strategy} · {formatDateTime(p.created_at)}</span>
                  <Badge tone={p.status === "confirmed" ? "green" : p.status === "draft" ? "blue" : "gray"}>{p.status}</Badge>
                  {p.summary.includes_demo && <DemoBadge />}
                </div>
                <div className="flex gap-2">
                  {p.status === "draft" && <Button onClick={() => void act(`/api/acquisition/plans/${p.id}/confirm`, "POST", "Plan confirmed: purchases created. Review them on the Purchase Manager.")}>Confirm plan</Button>}
                  {p.status === "draft" && <Button variant="secondary" onClick={() => void act(`/api/acquisition/plans/${p.id}/cancel`, "POST", "Plan cancelled.")}>Cancel</Button>}
                  {p.status === "confirmed" && <Link href="/purchases" className="rounded-md border border-zinc-300 px-3 py-2 text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800">Open purchases</Link>}
                  <Button variant="danger" onClick={() => void act(`/api/acquisition/plans/${p.id}`, "DELETE", "Plan deleted.")}>Delete</Button>
                </div>
              </div>
              <p className="text-sm text-zinc-500">{p.summary.planned_units} units at {p.summary.shops_used} shops · {formatMoney(p.summary.total_cents)} total · expected profit {formatMoney(p.summary.expected_profit_cents)}. Prices are from when the plan was made.</p>
              <Lines lines={p.lines} />
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
