"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { CheckCircle2, CircleAlert, ExternalLink, Info, Lock, PiggyBank, Plus, RefreshCw, ShieldCheck, ShoppingCart, TriangleAlert, Wallet } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, Card, Checkbox, DemoBadge, EmptyState, Input, PageHeader, Select, StatTile, Table } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatDateTime, formatMoney, localInputToIso, timeAgo } from "@/lib/api";
import type { Budget, Product, Purchase, PurchaseHistoryRow, PurchaseStatus, Shop } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const STATUS_LABEL: Record<PurchaseStatus, { label: string; tone: "gray" | "blue" | "green" | "amber" | "red" }> = {
  detected: { label: "Detected", tone: "gray" },
  evaluating: { label: "Needs attention", tone: "amber" },
  ready_for_review: { label: "Ready for your review", tone: "blue" },
  cart_prepared: { label: "In your cart", tone: "blue" },
  user_confirmed: { label: "Confirmed by you", tone: "green" },
  ordered: { label: "Ordered", tone: "green" },
  failed: { label: "Failed", tone: "red" },
  cancelled: { label: "Cancelled", tone: "gray" },
};

function Checks({ p }: { p: Purchase }) {
  return (
    <ul className="space-y-1">
      {p.checks.map((c) => {
        const Icon = c.blocking ? CircleAlert : c.ok ? CheckCircle2 : c.key === "thresholds" || c.key === "business_only" ? TriangleAlert : Info;
        const color = c.blocking ? "text-red-600 dark:text-red-400" : c.ok ? "text-green-600 dark:text-green-400" : "text-amber-600 dark:text-amber-400";
        return (
          <li key={c.key} className="flex gap-2 text-sm">
            <Icon size={15} className={`mt-0.5 shrink-0 ${color}`} aria-hidden />
            <span><span className="font-medium">{c.label}{c.blocking ? " — blocking" : ""}</span>
              <span className="block text-xs text-zinc-500">{c.detail}</span></span>
          </li>
        );
      })}
    </ul>
  );
}

function NewPurchase({ onDone, initial }: { onDone: () => void; initial: { product?: string; shop?: string } }) {
  const { data: products } = useApi<Product[]>("/api/products");
  const { data: shops } = useApi<Shop[]>("/api/shops");
  const [product, setProduct] = useState(initial.product ?? "");
  const [shop, setShop] = useState(initial.shop ?? "");
  const [qty, setQty] = useState("1");
  const [error, setError] = useState<string | null>(null);
  const linked = products?.find((p) => String(p.id) === product)?.watchlists.map((w) => w.shop_id) ?? [];
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      try {
        await api("/api/purchases", { method: "POST", body: JSON.stringify({ product_id: Number(product), shop_id: Number(shop), quantity: Number(qty) }) });
        onDone();
      } catch (err) { setError(err instanceof Error ? err.message : "Could not create"); }
    }}>
      <Select label="Product" value={product} onChange={(e) => setProduct(e.target.value)} required>
        <option value="">Choose a product…</option>
        {products?.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language}){p.is_demo ? " · demo" : ""}</option>)}
      </Select>
      <Select label="Shop" value={shop} onChange={(e) => setShop(e.target.value)} required>
        <option value="">Choose a shop…</option>
        {shops?.map((s) => <option key={s.id} value={s.id}>{s.name}{linked.includes(s.id) ? " · linked" : ""}{s.is_demo ? " · demo" : ""}</option>)}
      </Select>
      <Input label="Quantity" type="number" min={1} max={1000} value={qty} onChange={(e) => setQty(e.target.value)} required />
      <p className="text-xs text-zinc-500">The app checks stock, price, limits, budget, profit and shop rules. It never adds to a cart, orders or pays: you buy on the shop&apos;s own website.</p>
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Prepare purchase</Button></div>
    </form>
  );
}

function ConfirmDialog({ p, onDone }: { p: Purchase; onDone: (msg: string) => void }) {
  const [sure, setSure] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="space-y-3">
      <p className="text-sm">You are about to confirm that you want to buy <strong>{p.quantity}× {p.product}</strong> at <strong>{p.shop}</strong> for about <strong>{formatMoney(p.total_cents)}</strong>.</p>
      <p className="text-xs text-zinc-500">All checks run again right now. Confirming does <strong>not</strong> order or pay anything: afterwards you buy it yourself on the shop&apos;s website and then register the order here.</p>
      <Checkbox label="Yes, I want to buy this and will place the order myself" checked={sure} onChange={(e) => setSure(e.target.checked)} />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end">
        <Button disabled={!sure} onClick={async () => {
          try {
            const r = await api<Purchase>(`/api/purchases/${p.id}/confirm`, { method: "POST", body: JSON.stringify({ i_confirm: true }) });
            onDone(r.confirmed ? "Confirmed. Now buy it on the shop's website, then register the order." : "Not confirmed: a check failed on re-verification. See the checks.");
          } catch (err) { setError(err instanceof Error ? err.message : "Could not confirm"); }
        }}><ShieldCheck size={15} className="mr-1 inline" />Confirm purchase</Button>
      </div>
    </div>
  );
}

function OrderDialog({ p, onDone }: { p: Purchase; onDone: (msg: string) => void }) {
  const [qty, setQty] = useState(String(p.quantity));
  const [price, setPrice] = useState(centsToEuros(p.unit_price_cents));
  const [ship, setShip] = useState(centsToEuros(p.shipping_cents));
  const [ref, setRef] = useState("");
  const [when, setWhen] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      const unit = eurosToCents(price), shipping = eurosToCents(ship) ?? 0;
      if (unit === null || Number.isNaN(unit) || Number.isNaN(shipping)) { setError("Enter prices like 54,99"); return; }
      try {
        await api(`/api/purchases/${p.id}/order`, { method: "POST", body: JSON.stringify({
          quantity: Number(qty), unit_price_cents: unit, shipping_cents: shipping, order_reference: ref || null,
          ordered_at: localInputToIso(when) }) });
        onDone("Order registered. It now counts as spent budget and goes to your purchase history.");
      } catch (err) { setError(err instanceof Error ? err.message : "Could not register"); }
    }}>
      <p className="text-sm text-zinc-500">Enter what you actually paid on the shop&apos;s website. Never enter card details here: they aren&apos;t needed and aren&apos;t stored.</p>
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Quantity" type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} required />
        <Input label="Price per unit (€)" inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} required />
        <Input label="Shipping paid (€)" inputMode="decimal" value={ship} onChange={(e) => setShip(e.target.value)} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Order number (optional)" value={ref} onChange={(e) => setRef(e.target.value)} maxLength={120} />
        <Input label="Ordered at (empty = now)" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
      </div>
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Register order</Button></div>
    </form>
  );
}

function BudgetDialog({ b, onDone }: { b: Budget; onDone: () => void }) {
  const [total, setTotal] = useState(centsToEuros(b.total_cents));
  const [max, setMax] = useState(centsToEuros(b.max_purchase_cents));
  const [error, setError] = useState<string | null>(null);
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      const t = eurosToCents(total), m = eurosToCents(max);
      if (Number.isNaN(t) || Number.isNaN(m)) { setError("Enter amounts like 500 or 499,99"); return; }
      try { await api("/api/budget", { method: "PUT", body: JSON.stringify({ total_budget_cents: t, max_purchase_cents: m }) }); onDone(); }
      catch (err) { setError(err instanceof Error ? err.message : "Could not save"); }
    }}>
      <Input label="Total budget (€, empty = no limit)" inputMode="decimal" value={total} onChange={(e) => setTotal(e.target.value)} />
      <Input label="Maximum per purchase (€, empty = no limit)" inputMode="decimal" value={max} onChange={(e) => setMax(e.target.value)} />
      <p className="text-xs text-zinc-500">Budget per set, product or shop is managed in the Budget Manager.</p>
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Save budget</Button></div>
    </form>
  );
}

function PurchaseCard({ p, act, open }: { p: Purchase; act: (path: string, body?: object, msg?: string) => void; open: (kind: "confirm" | "order", p: Purchase) => void }) {
  const st = STATUS_LABEL[p.status];
  const canRecheck = ["detected", "evaluating", "ready_for_review", "cart_prepared"].includes(p.status);
  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold">{p.quantity}× {p.product} <span className="text-xs font-normal text-zinc-500">({p.language})</span></h2>
            <Badge tone={st.tone}>{st.label}</Badge>
            {p.is_demo && <DemoBadge />}
          </div>
          <p className="mt-0.5 text-sm text-zinc-500">at {p.shop}{p.acquisition_plan_id ? ` · from plan #${p.acquisition_plan_id}` : ""} · checked {timeAgo(p.checked_at)}</p>
        </div>
        <dl className="grid grid-cols-2 gap-x-4 text-right text-sm sm:grid-cols-4">
          <div><dt className="text-xs text-zinc-500">Per unit</dt><dd className="tabular-nums">{formatMoney(p.unit_price_cents)}</dd></div>
          <div><dt className="text-xs text-zinc-500">Shipping</dt><dd className="tabular-nums">{formatMoney(p.shipping_cents)}</dd></div>
          <div><dt className="text-xs text-zinc-500">Total</dt><dd className="font-semibold tabular-nums">{formatMoney(p.total_cents)}</dd></div>
          <div><dt className="text-xs text-zinc-500">Exp. profit</dt><dd className={`tabular-nums ${(p.expected_profit_cents ?? 0) < 0 ? "text-red-700 dark:text-red-400" : ""}`}>{formatMoney(p.expected_profit_cents)}</dd></div>
        </dl>
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-[1fr_auto]">
        <Checks p={p} />
        <div className="flex flex-col gap-2 lg:w-52">
          {p.product_url && (
            <a href={p.product_url} target="_blank" rel="noopener noreferrer"
              className="inline-flex items-center justify-center gap-1 rounded-md border border-zinc-300 px-3 py-2 text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800">
              Open at {p.shop} <ExternalLink size={13} />
            </a>
          )}
          {canRecheck && <Button variant="secondary" onClick={() => act(`/api/purchases/${p.id}/verify`, undefined, "Checks run again.")}><RefreshCw size={14} className="mr-1 inline" />Check again</Button>}
          {p.status === "ready_for_review" && <Button variant="secondary" onClick={() => act(`/api/purchases/${p.id}/status`, { status: "cart_prepared" })}>I put it in my cart</Button>}
          {(p.status === "ready_for_review" || p.status === "cart_prepared") && <Button onClick={() => open("confirm", p)}>Confirm purchase…</Button>}
          {p.status === "user_confirmed" && <Button onClick={() => open("order", p)}>I ordered it: register</Button>}
          {p.status === "user_confirmed" && <Button variant="secondary" onClick={() => act(`/api/purchases/${p.id}/status`, { status: "failed", note: "Could not complete the order" })}>Order didn&apos;t work</Button>}
          <Button variant="danger" onClick={() => act(`/api/purchases/${p.id}/status`, { status: "cancelled" })}>Cancel</Button>
        </div>
      </div>
      {p.status_note && <p className="mt-3 text-xs text-zinc-500">{p.status_note}</p>}
    </Card>
  );
}

function PurchasesInner() {
  const params = useSearchParams();
  const initial = { product: params.get("product") ?? undefined, shop: params.get("shop") ?? undefined };
  const [tab, setTab] = useState<"active" | "closed" | "history">("active");
  const { data, error, reload } = useApi<Purchase[]>(`/api/purchases?state=${tab === "history" ? "closed" : tab}`);
  const { data: history, reload: reloadHistory } = useApi<PurchaseHistoryRow[]>("/api/purchase-history");
  const { data: budget, reload: reloadBudget } = useApi<Budget>("/api/budget");
  const [creating, setCreating] = useState(Boolean(initial.product));
  const [dialog, setDialog] = useState<{ kind: "confirm" | "order"; p: Purchase } | null>(null);
  const [editBudget, setEditBudget] = useState(false);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);

  const refresh = () => { void reload(); void reloadHistory(); void reloadBudget(); };
  const act = async (path: string, body?: object, success?: string) => {
    try {
      await api(path, { method: "POST", body: body ? JSON.stringify(body) : undefined });
      setMsg(success ? { kind: "success", text: success } : null);
      refresh();
    } catch (err) { setMsg({ kind: "error", text: err instanceof Error ? err.message : "Failed" }); }
  };

  return (
    <div className="space-y-5">
      <PageHeader title="Purchase Manager"
        description="Prepare and verify purchases. The app never adds to a cart, orders or pays: it checks everything, links you to the shop, and you buy there yourself."
        actions={<Button onClick={() => setCreating(true)}><Plus size={15} className="mr-1 inline" />Prepare purchase</Button>} />

      {budget && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <StatTile label="Total budget" icon={Wallet} value={budget.total_cents == null ? "No limit" : formatMoney(budget.total_cents)}
            hint={budget.max_purchase_cents == null ? "No per-purchase limit" : `Max ${formatMoney(budget.max_purchase_cents)} per purchase`} />
          <StatTile label="Reserved" icon={Lock} value={formatMoney(budget.reserved_cents)} hint="Purchases under review or confirmed, not yet ordered" />
          <StatTile label="Spent" icon={ShoppingCart} value={formatMoney(budget.spent_cents)} hint="Registered orders" />
          <StatTile label="Remaining" icon={PiggyBank} value={budget.remaining_cents == null ? "—" : formatMoney(budget.remaining_cents)}
            hint={budget.total_cents == null ? "Set a total budget to track this" : "Total − reserved − spent"} />
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-1 rounded-lg border border-zinc-200 p-1 text-sm dark:border-zinc-800" role="tablist">
          {(["active", "closed", "history"] as const).map((t) => (
            <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
              className={`rounded-md px-3 py-1.5 ${tab === t ? "bg-zinc-200 font-medium dark:bg-zinc-800" : "text-zinc-500"}`}>
              {{ active: "Open", closed: "Closed", history: "Order history" }[t]}
            </button>
          ))}
        </div>
        <Button variant="secondary" onClick={() => setEditBudget(true)}>Edit budget</Button>
      </div>
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      {error && <Alert>{error}</Alert>}

      {tab !== "history" && data && data.length === 0 && (
        <EmptyState>{tab === "active" ? "No open purchases. Prepare one here, from the Opportunity Scanner, or with a Multi-Shop plan." : "No closed purchases yet."}</EmptyState>
      )}
      {tab !== "history" && data?.map((p) => <PurchaseCard key={p.id} p={p} act={act} open={(kind, x) => setDialog({ kind, p: x })} />)}

      {tab === "history" && (history && history.length > 0 ? (
        <Table>
          <thead><tr><th>Ordered</th><th>Product</th><th>Shop</th><th className="text-right">Qty</th><th className="text-right">Per unit</th><th className="text-right">Shipping</th><th className="text-right">Total</th><th>Order no.</th></tr></thead>
          <tbody>{history.map((h) => (
            <tr key={h.id}><td>{formatDateTime(h.ordered_at)}</td><td>{h.product} {h.is_demo && <DemoBadge />}</td><td>{h.shop ?? "—"}</td>
              <td className="text-right tabular-nums">{h.quantity}</td><td className="text-right tabular-nums">{formatMoney(h.unit_price_cents)}</td>
              <td className="text-right tabular-nums">{formatMoney(h.shipping_cents)}</td><td className="text-right font-medium tabular-nums">{formatMoney(h.total_cents)}</td>
              <td>{h.order_reference ?? "—"}</td></tr>
          ))}</tbody>
        </Table>
      ) : <EmptyState>No orders registered yet.</EmptyState>)}

      {creating && <Modal title="Prepare a purchase" onClose={() => setCreating(false)}>
        <NewPurchase initial={initial} onDone={() => { setCreating(false); setTab("active"); refresh(); }} /></Modal>}
      {dialog?.kind === "confirm" && <Modal title="Confirm purchase" onClose={() => setDialog(null)}>
        <ConfirmDialog p={dialog.p} onDone={(text) => { setDialog(null); setMsg({ kind: "success", text }); refresh(); }} /></Modal>}
      {dialog?.kind === "order" && <Modal title="Register your order" onClose={() => setDialog(null)}>
        <OrderDialog p={dialog.p} onDone={(text) => { setDialog(null); setMsg({ kind: "success", text }); refresh(); }} /></Modal>}
      {editBudget && budget && <Modal title="Budget" onClose={() => setEditBudget(false)}>
        <BudgetDialog b={budget} onDone={() => { setEditBudget(false); refresh(); }} /></Modal>}
    </div>
  );
}

export default function PurchasesPage() {
  return <Suspense><PurchasesInner /></Suspense>;
}
