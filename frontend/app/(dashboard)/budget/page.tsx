"use client";

import { useState } from "react";
import { Lock, PiggyBank, ShoppingCart, Trash2, Wallet } from "lucide-react";
import { MonthlyChart, type MonthRow } from "@/components/charts";
import { Alert, Button, Card, EmptyState, Input, PageHeader, Select, StatTile, Table } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatMoney } from "@/lib/api";
import type { Budget, PokemonSet, Product, Shop } from "@/lib/types";
import { useApi } from "@/lib/useApi";

function Meter({ used, limit }: { used: number; limit: number }) {
  const pct = limit ? Math.min(100, (used / limit) * 100) : 100;
  const over = used > limit;
  return (
    <div className="h-1.5 w-full rounded-full bg-zinc-200 dark:bg-zinc-800" role="meter" aria-valuemin={0} aria-valuemax={limit} aria-valuenow={used} aria-label="Budget used">
      <div className={`h-1.5 rounded-full ${over ? "bg-red-600 dark:bg-red-400" : "bg-blue-600 dark:bg-blue-400"}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

export default function BudgetPage() {
  const { data: b, error, reload } = useApi<Budget>("/api/budget");
  const { data: months } = useApi<MonthRow[]>("/api/budget/monthly");
  const { data: sets } = useApi<PokemonSet[]>("/api/sets");
  const { data: products } = useApi<Product[]>("/api/products");
  const { data: shops } = useApi<Shop[]>("/api/shops");
  const [total, setTotal] = useState<string | null>(null);
  const [max, setMax] = useState<string | null>(null);
  const [scope, setScope] = useState<"set" | "product" | "shop">("set");
  const [item, setItem] = useState("");
  const [limit, setLimit] = useState("");
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const options = { set: sets ?? [], product: products ?? [], shop: shops ?? [] }[scope] as { id: number; name: string }[];

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); setMsg({ kind: "success", text: ok }); void reload(); }
    catch (err) { setMsg({ kind: "error", text: err instanceof Error ? err.message : "Failed" }); }
  };

  return (
    <div className="space-y-5">
      <PageHeader title="Budget Manager" description="Reserved = purchases you are reviewing or confirmed but not yet ordered. Spent = registered orders and stock you added. Purchases that would go over a budget are blocked by the Purchase Manager." />
      {error && <Alert>{error}</Alert>}
      {b && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <StatTile label="Total budget" icon={Wallet} value={b.total_cents == null ? "No limit" : formatMoney(b.total_cents)} hint={b.max_purchase_cents == null ? "No per-purchase limit" : `Max ${formatMoney(b.max_purchase_cents)} per purchase`} />
          <StatTile label="Reserved" icon={Lock} value={formatMoney(b.reserved_cents)} hint="Open purchases" />
          <StatTile label="Spent" icon={ShoppingCart} value={formatMoney(b.spent_cents)} hint="All registered purchases" />
          <StatTile label="Remaining" icon={PiggyBank} value={b.remaining_cents == null ? "—" : formatMoney(b.remaining_cents)} hint={b.total_cents == null ? "Set a total budget to track this" : "Total − reserved − spent"} />
        </div>
      )}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      <div className="grid gap-4 lg:grid-cols-2">
        {b && (
          <Card title="Limits" subtitle="Leave a field empty for no limit.">
            <form className="space-y-3" onSubmit={(e) => {
              e.preventDefault();
              const t = eurosToCents(total ?? centsToEuros(b.total_cents)), m = eurosToCents(max ?? centsToEuros(b.max_purchase_cents));
              if (Number.isNaN(t) || Number.isNaN(m)) { setMsg({ kind: "error", text: "Enter amounts like 500 or 499,99" }); return; }
              void run(() => api("/api/budget", { method: "PUT", body: JSON.stringify({ total_budget_cents: t, max_purchase_cents: m }) }), "Budget saved.");
            }}>
              <Input label="Total budget (€)" inputMode="decimal" value={total ?? centsToEuros(b.total_cents)} onChange={(e) => setTotal(e.target.value)} />
              <Input label="Maximum per purchase (€)" inputMode="decimal" value={max ?? centsToEuros(b.max_purchase_cents)} onChange={(e) => setMax(e.target.value)} />
              <div className="flex justify-end"><Button type="submit">Save limits</Button></div>
            </form>
          </Card>
        )}
        <Card title="Budget per set, product or shop" subtitle="Counts both reserved and spent money for that item.">
          <form className="grid items-end gap-2 sm:grid-cols-[1fr_2fr_1fr_auto]" onSubmit={(e) => {
            e.preventDefault();
            const c = eurosToCents(limit);
            if (c === null || Number.isNaN(c)) { setMsg({ kind: "error", text: "Enter an amount like 250" }); return; }
            void run(() => api("/api/budget/allocations", { method: "POST", body: JSON.stringify({ scope, scope_id: Number(item), limit_cents: c }) }).then(() => { setItem(""); setLimit(""); }), "Budget added.");
          }}>
            <Select label="Type" value={scope} onChange={(e) => { setScope(e.target.value as typeof scope); setItem(""); }}>
              <option value="set">Set</option><option value="product">Product</option><option value="shop">Shop</option>
            </Select>
            <Select label="Item" value={item} onChange={(e) => setItem(e.target.value)} required>
              <option value="">Choose…</option>
              {options.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </Select>
            <Input label="Limit (€)" inputMode="decimal" value={limit} onChange={(e) => setLimit(e.target.value)} required />
            <Button type="submit">Add</Button>
          </form>
          <div className="mt-4 space-y-3">
            {b?.allocations.length === 0 && <p className="text-sm text-zinc-500">No item budgets yet.</p>}
            {b?.allocations.map((a) => (
              <div key={a.id}>
                <div className="flex items-center justify-between text-sm">
                  <span><span className="text-xs uppercase text-zinc-500">{a.scope}</span> {a.name ?? "(deleted)"}</span>
                  <span className="flex items-center gap-2 tabular-nums">{formatMoney(a.used_cents)} / {formatMoney(a.limit_cents)}
                    <button aria-label={`Remove budget for ${a.name}`} className="text-zinc-400 hover:text-red-600"
                      onClick={() => void run(() => api(`/api/budget/allocations/${a.id}`, { method: "DELETE" }), "Budget removed.")}><Trash2 size={13} /></button></span>
                </div>
                <Meter used={a.used_cents} limit={a.limit_cents} />
                <div className="text-[11px] text-zinc-500">{a.remaining_cents >= 0 ? `${formatMoney(a.remaining_cents)} left` : `${formatMoney(-a.remaining_cents)} over`}</div>
              </div>
            ))}
          </div>
        </Card>
      </div>
      <Card title="Per month" subtitle="Money spent on purchases and revenue from recorded sales">
        {months && months.length > 0 ? (
          <div className="space-y-4">
            <MonthlyChart data={months} />
            <Table>
              <thead><tr><th>Month</th><th className="text-right">Spent</th><th className="text-right">Sales revenue</th><th className="text-right">Realized profit</th></tr></thead>
              <tbody>{months.map((m) => (
                <tr key={m.month}><td>{m.month}</td><td className="text-right tabular-nums">{formatMoney(m.spent_cents)}</td>
                  <td className="text-right tabular-nums">{formatMoney(m.revenue_cents)}</td><td className="text-right tabular-nums">{formatMoney(m.realized_profit_cents)}</td></tr>
              ))}</tbody>
            </Table>
          </div>
        ) : <EmptyState>No purchases or sales registered yet.</EmptyState>}
      </Card>
    </div>
  );
}
