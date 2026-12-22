"use client";

import { Suspense, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { CheckCircle2, CircleAlert, ExternalLink, Info, Lock, PiggyBank, Plus, RefreshCw, ShieldCheck, ShoppingCart, TriangleAlert, Wallet } from "lucide-react";
import { CopyButton, ExportButton, SearchBox, SortSelect, SortTh } from "@/components/List";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, Card, Checkbox, DemoBadge, EmptyState, Input, LoadError, Loading, PageHeader, Select, StatTile, Table } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatDateTime, formatMoney, localInputToIso, parseTime, timeAgo } from "@/lib/api";
import type { Budget, Product, Purchase, PurchaseHistoryRow, PurchaseStatus, Shop } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { confirmAction } from "@/lib/feedback";
import { excelDate, inEuros, matches, useSort } from "@/lib/list";

const STATUS_LABEL: Record<PurchaseStatus, { label: string; tone: "gray" | "blue" | "green" | "amber" | "red" }> = {
  detected: { label: "Gezien", tone: "gray" },
  evaluating: { label: "Let op", tone: "amber" },
  ready_for_review: { label: "Klaar om te bekijken", tone: "blue" },
  cart_prepared: { label: "In je winkelwagen", tone: "blue" },
  user_confirmed: { label: "Door jou bevestigd", tone: "green" },
  ordered: { label: "Besteld", tone: "green" },
  failed: { label: "Mislukt", tone: "red" },
  cancelled: { label: "Geannuleerd", tone: "gray" },
};

function Checks({ p }: { p: Purchase }) {
  // All fine: one line is enough. Anything to look at stays open.
  const attention = p.checks.filter((c) => c.blocking || !c.ok);
  const [all, setAll] = useState(false);
  if (!p.checks.length) return <p className="text-sm text-zinc-500">Nog niet gecontroleerd.</p>;
  return (
    <div className="space-y-2">
      <CheckList checks={all ? p.checks : attention} />
      <button type="button" className="text-xs font-medium text-blue-600 hover:underline dark:text-blue-400" onClick={() => setAll(!all)}>
        {all ? "Alleen aandachtspunten tonen" : `${p.checks.length - attention.length} van ${p.checks.length} controles in orde. Alles tonen`}
      </button>
    </div>
  );
}

function CheckList({ checks }: { checks: Purchase["checks"] }) {
  return (
    <ul className="space-y-1">
      {checks.map((c) => {
        const Icon = c.blocking ? CircleAlert : c.ok ? CheckCircle2 : c.key === "thresholds" || c.key === "business_only" ? TriangleAlert : Info;
        const color = c.blocking ? "text-red-600 dark:text-red-400" : c.ok ? "text-green-600 dark:text-green-400" : "text-amber-600 dark:text-amber-400";
        return (
          <li key={c.key} className="flex gap-2 text-sm">
            <Icon size={15} className={`mt-0.5 shrink-0 ${color}`} aria-hidden />
            <span><span className="font-medium">{c.label}{c.blocking ? ": kan zo niet" : ""}</span>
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
  const chosen = products?.find((p) => String(p.id) === product);
  const links = chosen?.watchlists ?? [];
  const linked = links.map((w) => w.shop_id);
  const link = links.find((w) => String(w.shop_id) === shop);
  const price = link?.last_check?.price_cents ?? null;
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      try {
        await api("/api/purchases", { method: "POST", body: JSON.stringify({ product_id: Number(product), shop_id: Number(shop), quantity: Number(qty) }) });
        onDone();
      } catch (err) { setError(err instanceof Error ? err.message : "Klaarzetten is niet gelukt"); }
    }}>
      <Select label="Product" value={product} onChange={(e) => {
        setProduct(e.target.value);
        // Only one shop linked? Then that is the one.
        const shopsOf = products?.find((p) => String(p.id) === e.target.value)?.watchlists ?? [];
        if (shopsOf.length === 1) setShop(String(shopsOf[0].shop_id));
      }} required>
        <option value="">Kies een product…</option>
        {products?.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language}){p.is_demo ? " · voorbeeld" : ""}</option>)}
      </Select>
      <Select label="Winkel" value={shop} onChange={(e) => setShop(e.target.value)} required>
        <option value="">Kies een winkel…</option>
        {[...(shops ?? [])].sort((a, b) => Number(linked.includes(b.id)) - Number(linked.includes(a.id))).map((s) => <option key={s.id} value={s.id}>{s.name}{linked.includes(s.id) ? " · gekoppeld" : ""}{s.is_demo ? " · voorbeeld" : ""}</option>)}
      </Select>
      <Input label="Aantal" type="number" min={1} max={1000} value={qty} onChange={(e) => setQty(e.target.value)} required
        hint={link?.max_per_order ? `Deze winkel verkoopt er hoogstens ${link.max_per_order} per bestelling.` : chosen?.max_quantity ? `Je wilt er zelf hoogstens ${chosen.max_quantity}.` : undefined} />
      {price !== null && Number(qty) > 0 && <p className="text-sm" role="status">Ongeveer <strong>{formatMoney(price * Number(qty))}</strong> <span className="text-zinc-500">({formatMoney(price)} per stuk, gezien {timeAgo(link!.last_check!.observed_at)})</span></p>}
      <p className="text-xs text-zinc-500">De app controleert voorraad, prijs, limieten, budget, winst en winkelregels. Kopen en betalen doe je altijd zelf op de website van de winkel.</p>
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Aankoop klaarzetten</Button></div>
    </form>
  );
}

function ConfirmDialog({ p, onDone }: { p: Purchase; onDone: (msg: string) => void }) {
  const [sure, setSure] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="space-y-3">
      <p className="text-sm">Je wilt <strong>{p.quantity}× {p.product}</strong> kopen bij <strong>{p.shop}</strong> voor ongeveer <strong>{formatMoney(p.total_cents)}</strong>.</p>
      <p className="text-xs text-zinc-500">Alles wordt nu nog een keer gecontroleerd. Bevestigen bestelt of betaalt <strong>niets</strong>: daarna koop je zelf op de website van de winkel en leg je de bestelling hier vast.</p>
      <Checkbox label="Ja, ik wil dit kopen en bestel het zelf" checked={sure} onChange={(e) => setSure(e.target.checked)} />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end">
        <Button disabled={!sure} onClick={async () => {
          try {
            const r = await api<Purchase>(`/api/purchases/${p.id}/confirm`, { method: "POST", body: JSON.stringify({ i_confirm: true }) });
            onDone(r.confirmed ? "Bevestigd. Koop het nu op de website van de winkel en leg daarna de bestelling vast." : "Niet bevestigd: bij de laatste controle klopte iets niet. Kijk hieronder wat er is.");
          } catch (err) { setError(err instanceof Error ? err.message : "Bevestigen is niet gelukt"); }
        }}><ShieldCheck size={15} className="mr-1 inline" />Aankoop bevestigen</Button>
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
      if (unit === null || Number.isNaN(unit) || Number.isNaN(shipping)) { setError("Vul prijzen in zoals 54,99"); return; }
      try {
        await api(`/api/purchases/${p.id}/order`, { method: "POST", body: JSON.stringify({
          quantity: Number(qty), unit_price_cents: unit, shipping_cents: shipping, order_reference: ref || null,
          ordered_at: localInputToIso(when) }) });
        onDone("Bestelling vastgelegd. Hij staat nu in je voorraad en telt mee in je budget.");
      } catch (err) { setError(err instanceof Error ? err.message : "Vastleggen is niet gelukt"); }
    }}>
      <p className="text-sm text-zinc-500">Vul in wat je echt hebt betaald. Vul hier nooit kaart- of bankgegevens in.</p>
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Aantal" type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} required />
        <Input label="Prijs per stuk (€)" inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} required />
        <Input label="Verzendkosten (€)" inputMode="decimal" value={ship} onChange={(e) => setShip(e.target.value)} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Bestelnummer (mag leeg)" value={ref} onChange={(e) => setRef(e.target.value)} maxLength={120} />
        <Input label="Besteld op (leeg = nu)" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} />
      </div>
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Bestelling vastleggen</Button></div>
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
      if (Number.isNaN(t) || Number.isNaN(m)) { setError("Vul bedragen in zoals 500 of 499,99"); return; }
      try { await api("/api/budget", { method: "PUT", body: JSON.stringify({ total_budget_cents: t, max_purchase_cents: m }) }); onDone(); }
      catch (err) { setError(err instanceof Error ? err.message : "Opslaan is niet gelukt"); }
    }}>
      <Input label="Totaalbudget (€, leeg = geen limiet)" inputMode="decimal" value={total} onChange={(e) => setTotal(e.target.value)} />
      <Input label="Maximum per aankoop (€, leeg = geen limiet)" inputMode="decimal" value={max} onChange={(e) => setMax(e.target.value)} />
      <p className="text-xs text-zinc-500">Een budget per set, product of winkel stel je in bij Budget.</p>
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Budget opslaan</Button></div>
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
          <p className="mt-0.5 text-sm text-zinc-500">bij {p.shop}{p.acquisition_plan_id ? ` · uit plan ${p.acquisition_plan_id}` : ""} · gecontroleerd {timeAgo(p.checked_at)}</p>
        </div>
        <dl className="grid w-full grid-cols-2 gap-x-4 gap-y-2 text-sm sm:w-auto sm:grid-cols-4 sm:text-right">
          <div><dt className="text-xs text-zinc-500">Per stuk</dt><dd className="tabular-nums">{formatMoney(p.unit_price_cents)}</dd></div>
          <div><dt className="text-xs text-zinc-500">Verzending</dt><dd className="tabular-nums">{formatMoney(p.shipping_cents)}</dd></div>
          <div><dt className="text-xs text-zinc-500">Totaal</dt><dd className="font-semibold tabular-nums">{formatMoney(p.total_cents)}</dd></div>
          <div><dt className="text-xs text-zinc-500">Verw. winst</dt><dd className={`tabular-nums ${(p.expected_profit_cents ?? 0) < 0 ? "text-red-700 dark:text-red-400" : ""}`}>{formatMoney(p.expected_profit_cents)}</dd></div>
        </dl>
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-[1fr_auto]">
        <Checks p={p} />
        <div className="flex flex-col gap-2 lg:w-52">
          {p.product_url && (
            <a href={p.product_url} target="_blank" rel="noopener noreferrer"
              className="inline-flex items-center justify-center gap-1 rounded-md border border-zinc-300 px-3 py-2 text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800">
              Open bij {p.shop} <ExternalLink size={13} />
            </a>
          )}
          {canRecheck && <Button variant="secondary" onClick={() => act(`/api/purchases/${p.id}/verify`, undefined, "Opnieuw gecontroleerd.")}><RefreshCw size={14} className="mr-1 inline" />Opnieuw controleren</Button>}
          {p.status === "ready_for_review" && <Button variant="secondary" onClick={() => act(`/api/purchases/${p.id}/status`, { status: "cart_prepared" }, "Genoteerd: het product zit in je winkelwagen.")}>Zit in mijn winkelwagen</Button>}
          {(p.status === "ready_for_review" || p.status === "cart_prepared") && <Button onClick={() => open("confirm", p)}>Aankoop bevestigen…</Button>}
          {p.status === "user_confirmed" && <Button onClick={() => open("order", p)}>Ik heb besteld</Button>}
          {p.status === "user_confirmed" && <Button variant="secondary" onClick={() => act(`/api/purchases/${p.id}/status`, { status: "failed", note: "Bestellen lukte niet" })}>Bestellen lukte niet</Button>}
          <Button variant="danger" onClick={async () => { if (await confirmAction(`Aankoop van ${p.quantity}× ${p.product} annuleren?`, { yes: "Ja, annuleren" })) act(`/api/purchases/${p.id}/status`, { status: "cancelled" }, "Aankoop geannuleerd."); }}>Annuleren</Button>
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
  const [creating, setCreating] = useState(Boolean(initial.product) || params.has("nieuw"));
  const [query, setQuery] = useState("");
  const orders = useMemo(() => (history ?? []).filter((h) => matches(query, h.product, h.shop, h.order_reference)), [history, query]);
  const [rows, sort] = useSort("bestellingen", orders, {
    when: (h) => parseTime(h.ordered_at).getTime(), product: (h) => h.product, shop: (h) => h.shop, quantity: (h) => h.quantity, unit: (h) => h.unit_price_cents, total: (h) => h.total_cents,
  });
  const [dialog, setDialog] = useState<{ kind: "confirm" | "order"; p: Purchase } | null>(null);
  const [editBudget, setEditBudget] = useState(false);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);

  const refresh = () => { void reload(); void reloadHistory(); void reloadBudget(); };
  const act = async (path: string, body?: object, success?: string) => {
    try {
      await api(path, { method: "POST", body: body ? JSON.stringify(body) : undefined });
      setMsg(success ? { kind: "success", text: success } : null);
      refresh();
    } catch (err) { setMsg({ kind: "error", text: err instanceof Error ? err.message : "Dat is niet gelukt" }); }
  };

  return (
    <div className="space-y-5">
      <PageHeader title="Aankopen"
        description="Zet aankopen klaar en laat de app alles nakijken. Kopen en betalen doe je zelf bij de winkel."
        actions={<Button onClick={() => setCreating(true)}><Plus size={15} className="mr-1 inline" />Aankoop klaarzetten</Button>} />

      {budget && (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatTile label="Totaalbudget" icon={Wallet} value={budget.total_cents == null ? "Geen limiet" : formatMoney(budget.total_cents)}
            hint={budget.max_purchase_cents == null ? "Geen maximum per aankoop" : `Max ${formatMoney(budget.max_purchase_cents)} per aankoop`} />
          <StatTile label="Gereserveerd" icon={Lock} value={formatMoney(budget.reserved_cents)} hint="Open aankopen die nog niet besteld zijn" />
          <StatTile label="Uitgegeven" icon={ShoppingCart} value={formatMoney(budget.spent_cents)} hint="Vastgelegde bestellingen" />
          <StatTile label="Over" icon={PiggyBank} value={budget.remaining_cents == null ? "—" : formatMoney(budget.remaining_cents)}
            hint={budget.total_cents == null ? "Stel eerst een totaalbudget in" : "Totaal min gereserveerd en uitgegeven"} />
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-1 rounded-lg border border-zinc-200 p-1 text-sm dark:border-zinc-800" role="tablist">
          {(["active", "closed", "history"] as const).map((t) => (
            <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
              className={`min-h-9 rounded-md px-3 py-1.5 ${tab === t ? "bg-zinc-200 font-medium dark:bg-zinc-800" : "text-zinc-500"}`}>
              {{ active: "Open", closed: "Afgerond", history: "Bestellingen" }[t]}{t === "history" && history?.length ? ` (${history.length})` : ""}
            </button>
          ))}
        </div>
        <Button variant="secondary" onClick={() => setEditBudget(true)}>Budget aanpassen</Button>
      </div>
      {tab === "history" && history && history.length > 0 && <div className="flex flex-wrap items-center gap-2">
        <SearchBox value={query} onChange={setQuery} placeholder="Product, winkel of bestelnummer…" className="w-full sm:w-72" />
        <SortSelect sort={sort} options={[["when", false, "Oudste eerst"], ["total", true, "Hoogste bedrag"], ["product", false, "Naam A-Z"]]} />
        <div className="hidden flex-1 sm:block" />
        <ExportButton name="bestellingen" rows={rows} columns={[
          ["Besteld", (h) => excelDate(h.ordered_at)], ["Product", (h) => h.product], ["Winkel", (h) => h.shop], ["Aantal", (h) => h.quantity], ["Per stuk", (h) => inEuros(h.unit_price_cents)],
          ["Verzending", (h) => inEuros(h.shipping_cents)], ["Totaal", (h) => inEuros(h.total_cents)], ["Bestelnummer", (h) => h.order_reference]]} />
      </div>}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      {error && <LoadError text={error} retry={reload} />}
      {!data && !error && <Loading />}

      {tab !== "history" && data && data.length === 0 && (
        <EmptyState action={tab === "active" && <Button onClick={() => setCreating(true)}>Aankoop klaarzetten</Button>}>{tab === "active" ? "Geen open aankopen. Zet er hier een klaar, of begin bij de Kansenscanner." : "Nog geen afgeronde aankopen."}</EmptyState>
      )}
      {tab !== "history" && data?.map((p) => <PurchaseCard key={p.id} p={p} act={act} open={(kind, x) => setDialog({ kind, p: x })} />)}

      {tab === "history" && (history && history.length > 0 ? (
        <Table>
          <thead><tr><SortTh by="product" sort={sort}>Product</SortTh><SortTh by="when" sort={sort}>Besteld</SortTh><SortTh by="shop" sort={sort}>Winkel</SortTh><SortTh by="quantity" sort={sort} right>Aantal</SortTh><SortTh by="unit" sort={sort} right>Per stuk</SortTh><th className="text-right">Verzending</th><SortTh by="total" sort={sort} right>Totaal</SortTh><th>Bestelnr.</th></tr></thead>
          <tbody>{rows.map((h) => (
            <tr key={h.id}><td className="font-medium">{h.product} {h.is_demo && <DemoBadge />}</td><td>{formatDateTime(h.ordered_at)}</td><td>{h.shop ?? "—"}</td>
              <td className="text-right tabular-nums">{h.quantity}</td><td className="text-right tabular-nums">{formatMoney(h.unit_price_cents)}</td>
              <td className="text-right tabular-nums">{formatMoney(h.shipping_cents)}</td><td className="text-right font-medium tabular-nums">{formatMoney(h.total_cents)}</td>
              <td>{h.order_reference ? <>{h.order_reference}<CopyButton text={h.order_reference} what="Bestelnummer" /></> : "—"}</td></tr>
          ))}</tbody>
        </Table>
      ) : <EmptyState>Nog geen bestellingen vastgelegd.</EmptyState>)}

      {creating && <Modal title="Aankoop klaarzetten" onClose={() => setCreating(false)}>
        <NewPurchase initial={initial} onDone={() => { setCreating(false); setTab("active"); refresh(); }} /></Modal>}
      {dialog?.kind === "confirm" && <Modal title="Aankoop bevestigen" onClose={() => setDialog(null)}>
        <ConfirmDialog p={dialog.p} onDone={(text) => { setDialog(null); setMsg({ kind: "success", text }); refresh(); }} /></Modal>}
      {dialog?.kind === "order" && <Modal title="Bestelling vastleggen" onClose={() => setDialog(null)}>
        <OrderDialog p={dialog.p} onDone={(text) => { setDialog(null); setMsg({ kind: "success", text }); refresh(); }} /></Modal>}
      {editBudget && budget && <Modal title="Budget" onClose={() => setEditBudget(false)}>
        <BudgetDialog b={budget} onDone={() => { setEditBudget(false); refresh(); }} /></Modal>}
    </div>
  );
}

function FromLink() {
  return <PurchasesInner key={useSearchParams().toString()} />;
}

export default function PurchasesPage() {
  return <Suspense fallback={<Loading />}><FromLink /></Suspense>;
}
