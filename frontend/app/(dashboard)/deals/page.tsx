"use client";

import { useState } from "react";
import { CheckCircle2, Eye, Plus, ScrollText, TrendingUp, XCircle } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, DemoBadge, EmptyState, PageHeader, Select, StatTile, Table, Textarea } from "@/components/ui";
import { api, formatDateTime, formatMoney } from "@/lib/api";
import type { Deal, DealsData, Product } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const DECISION: Record<Deal["decision"], { label: string; tone: "green" | "gray" | "blue" }> = {
  bought: { label: "Bought", tone: "green" }, skipped: { label: "Skipped", tone: "gray" }, watching: { label: "Watching", tone: "blue" },
};

function Signed({ cents }: { cents: number | null | undefined }) {
  if (cents === null || cents === undefined) return <span className="text-zinc-500">—</span>;
  return <span className={cents >= 0 ? "text-green-700 dark:text-green-400" : "text-red-700 dark:text-red-400"}>{cents > 0 ? "+" : ""}{formatMoney(cents)}</span>;
}

function Hindsight({ d }: { d: Deal }) {
  const r = d.retro;
  if (d.decision === "bought") {
    if (!r.units_sold) return <span className="text-xs text-zinc-500">{r.units_bought ?? 0} bought, none sold yet</span>;
    return <span className="text-xs">{r.units_sold}/{r.units_bought} sold · realized <Signed cents={r.realized_profit_cents} />
      {r.vs_expected_per_unit_cents !== undefined && <> · <Signed cents={r.vs_expected_per_unit_cents} /> per unit vs expected</>}</span>;
  }
  if (r.hypothetical_profit_per_unit_cents !== undefined)
    return <span className="text-xs">Would make <Signed cents={r.hypothetical_profit_per_unit_cents} /> per unit at today&apos;s median (hypothetical)</span>;
  return <span className="text-xs text-zinc-500">No verified sales data to compare with</span>;
}

function DecisionForm({ deal, onDone }: { deal?: Deal; onDone: () => void }) {
  const { data: products } = useApi<Product[]>(deal ? null : "/api/products");
  const [product, setProduct] = useState("");
  const [decision, setDecision] = useState(deal?.decision ?? "skipped");
  const [reason, setReason] = useState(deal?.reason ?? "");
  const [error, setError] = useState<string | null>(null);
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      try {
        if (deal) await api(`/api/deals/${deal.id}`, { method: "PATCH", body: JSON.stringify({ decision, reason: reason || null }) });
        else await api("/api/deals", { method: "POST", body: JSON.stringify({ product_id: Number(product), decision, reason: reason || null }) });
        onDone();
      } catch (err) { setError(err instanceof Error ? err.message : "Could not save"); }
    }}>
      {!deal && <>
        <Select label="Product" value={product} onChange={(e) => setProduct(e.target.value)} required>
          <option value="">Choose…</option>
          {products?.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language})</option>)}
        </Select>
        <p className="text-xs text-zinc-500">The current score, purchase price, expected resale and market median are saved with your decision.</p>
      </>}
      {deal?.decision !== "bought" && (
        <Select label="Decision" value={decision} onChange={(e) => setDecision(e.target.value as Deal["decision"])}>
          <option value="skipped">Skipped</option><option value="watching">Watching</option>
        </Select>
      )}
      <Textarea label="Why?" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. price too high, limit 1 per customer, waiting for restock" />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Save</Button></div>
    </form>
  );
}

export default function DealsPage() {
  const [filter, setFilter] = useState("");
  const { data, error, reload } = useApi<DealsData>(`/api/deals${filter ? `?decision=${filter}` : ""}`);
  const [editing, setEditing] = useState<Deal | "new" | null>(null);
  const s = data?.summary;
  return (
    <div className="space-y-5">
      <PageHeader title="Deal History"
        description="Every buy decision is saved automatically with the numbers at that moment; skipped and watched deals you record yourself. Later you can see how it turned out."
        actions={<Button onClick={() => setEditing("new")}><Plus size={15} className="mr-1 inline" />Record decision</Button>} />
      {s && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <StatTile label="Decisions" icon={ScrollText} value={s.total} hint={`${s.bought} bought · ${s.skipped} skipped · ${s.watching} watching`} />
          <StatTile label="Bought with sales" icon={CheckCircle2} value={s.deals_with_results} hint="Bought deals where you recorded at least one sale" />
          <StatTile label="Realized profit" icon={TrendingUp} value={<Signed cents={s.realized_profit_cents} />} hint="From bought deals" />
          <StatTile label="vs expectation" icon={Eye} value={<Signed cents={s.avg_vs_expected_per_unit_cents} />} hint="Average per unit: realized minus expected at the time" />
        </div>
      )}
      <div className="w-48"><Select aria-label="Filter by decision" value={filter} onChange={(e) => setFilter(e.target.value)}>
        <option value="">All decisions</option><option value="bought">Bought</option><option value="skipped">Skipped</option><option value="watching">Watching</option>
      </Select></div>
      {error && <Alert>{error}</Alert>}
      {data && data.deals.length === 0 && <EmptyState>No decisions recorded yet. Registering an order, or skipping a deal on the Opportunity Scanner, adds one here.</EmptyState>}
      {data && data.deals.length > 0 && (
        <Table>
          <thead><tr><th>When</th><th>Product</th><th>Decision</th><th className="text-right">Score then</th><th className="text-right">Buy price</th><th className="text-right">Exp. profit / unit</th><th className="text-right">Median then → now</th><th>Hindsight</th><th></th></tr></thead>
          <tbody>{data.deals.map((d) => (
            <tr key={d.id}>
              <td className="whitespace-nowrap text-xs">{formatDateTime(d.decided_at)}</td>
              <td><span className="font-medium">{d.product}</span> <span className="text-xs text-zinc-500">({d.language})</span> {d.is_demo && <DemoBadge />}
                <div className="text-xs text-zinc-500">{d.shop ?? ""}{d.reason ? `${d.shop ? " · " : ""}${d.reason}` : ""}</div></td>
              <td><Badge tone={DECISION[d.decision].tone}>{DECISION[d.decision].label}</Badge></td>
              <td className="text-right tabular-nums">{d.score ?? "—"}</td>
              <td className="text-right tabular-nums">{formatMoney(d.buy_price_cents)}</td>
              <td className="text-right tabular-nums">{formatMoney(d.expected_profit_cents)}{d.expected_profit_cents !== null && !d.resale_from_market && <div className="text-[11px] text-zinc-500">your estimate</div>}</td>
              <td className="whitespace-nowrap text-right tabular-nums">{formatMoney(d.market_median_cents)} → {formatMoney(d.retro.market_median_now_cents)}
                {d.retro.median_change_pct !== null && <div className="text-[11px] text-zinc-500">{d.retro.median_change_pct > 0 ? "+" : ""}{d.retro.median_change_pct}%</div>}</td>
              <td><Hindsight d={d} /></td>
              <td className="whitespace-nowrap text-right">
                <button className="text-xs text-blue-600 hover:underline dark:text-blue-400" onClick={() => setEditing(d)}>edit</button>{" "}
                <button className="text-xs text-red-600 hover:underline" aria-label={`Delete decision on ${d.product}`}
                  onClick={async () => { await api(`/api/deals/${d.id}`, { method: "DELETE" }); void reload(); }}><XCircle size={13} className="inline" /></button>
              </td>
            </tr>
          ))}</tbody>
        </Table>
      )}
      {editing && <Modal title={editing === "new" ? "Record a decision" : `Edit decision: ${editing.product}`} onClose={() => setEditing(null)}>
        <DecisionForm deal={editing === "new" ? undefined : editing} onDone={() => { setEditing(null); void reload(); }} /></Modal>}
    </div>
  );
}
