"use client";

import { useState } from "react";
import { Lock, PiggyBank, ShoppingCart, Trash2, Wallet } from "lucide-react";
import { MonthlyChart, type MonthRow } from "@/components/charts";
import { Alert, Button, Card, EmptyState, Input, LoadError, Loading, PageHeader, Select, StatTile, Table, Amount } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatMoney, formatMonth, formatPct } from "@/lib/api";
import type { Budget, PokemonSet, Product, Shop } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { confirmAction } from "@/lib/feedback";
import { ExportButton } from "@/components/List";
import { inEuros } from "@/lib/list";

function Meter({ used, limit }: { used: number; limit: number }) {
  const pct = limit ? Math.min(100, (used / limit) * 100) : 100;
  const over = used > limit;
  return (
    <div className="h-1.5 w-full rounded-full bg-zinc-200 dark:bg-zinc-800" role="meter" aria-valuemin={0} aria-valuemax={limit} aria-valuenow={used} aria-label="Budget gebruikt">
      <div className={`h-1.5 rounded-full ${over ? "bg-red-600 dark:bg-red-400" : pct >= 80 ? "bg-amber-500" : "bg-blue-600 dark:bg-blue-400"}`} style={{ width: `${pct}%` }} />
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
  const [changing, setChanging] = useState<number | null>(null);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  const options = { set: sets ?? [], product: products ?? [], shop: shops ?? [] }[scope] as { id: number; name: string }[];

  const tight = b ? [
    ...(b.total_cents && b.remaining_cents !== null && b.remaining_cents < b.total_cents * 0.2 ? [b.remaining_cents < 0 ? `je totaalbudget is met ${formatMoney(-b.remaining_cents)} overschreden` : `van je totaalbudget is nog ${formatMoney(b.remaining_cents)} over`] : []),
    ...b.allocations.filter((a) => a.used_cents >= a.limit_cents * 0.8).map((a) => (a.remaining_cents < 0 ? `${a.name ?? "een budget"} is met ${formatMoney(-a.remaining_cents)} overschreden` : `${a.name ?? "een budget"} heeft nog ${formatMoney(a.remaining_cents)}`)),
  ] : [];
  const sums = (months ?? []).reduce((t, m) => ({ spent: t.spent + m.spent_cents, revenue: t.revenue + m.revenue_cents, profit: t.profit + m.realized_profit_cents }), { spent: 0, revenue: 0, profit: 0 });

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); setMsg({ kind: "success", text: ok }); void reload(); }
    catch (err) { setMsg({ kind: "error", text: err instanceof Error ? err.message : "Dat is niet gelukt" }); }
  };

  return (
    <div className="space-y-5">
      <PageHeader title="Budget" description="Gereserveerd is wat klaarstaat bij Aankopen maar nog niet besteld is. Uitgegeven is alles wat je hebt gekocht. De app houdt aankopen tegen die boven je budget komen." />
      {error && <LoadError text={error} retry={reload} />}
      {!b && !error && <Loading />}
      {b && (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatTile label="Totaalbudget" icon={Wallet} value={b.total_cents == null ? "Geen limiet" : formatMoney(b.total_cents)} hint={b.max_purchase_cents == null ? "Geen maximum per aankoop" : `Max ${formatMoney(b.max_purchase_cents)} per aankoop`} />
          <StatTile label="Gereserveerd" icon={Lock} value={formatMoney(b.reserved_cents)} hint="Open aankopen" />
          <StatTile label="Uitgegeven" icon={ShoppingCart} value={formatMoney(b.spent_cents)} hint="Alles wat je hebt gekocht" />
          <StatTile label="Over" icon={PiggyBank} value={b.remaining_cents == null ? "—" : formatMoney(b.remaining_cents)} hint={b.total_cents == null ? "Stel hieronder een totaalbudget in" : "Totaal min gereserveerd en uitgegeven"} />
        </div>
      )}
      {tight.length > 0 && <Alert kind="info">Let op: {tight.join("; ")}.</Alert>}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      <div className="grid gap-4 lg:grid-cols-2">
        {b && (
          <Card title="Limieten" subtitle="Laat een veld leeg als je geen limiet wilt.">
            <form className="space-y-3" onSubmit={(e) => {
              e.preventDefault();
              const t = eurosToCents(total ?? centsToEuros(b.total_cents)), m = eurosToCents(max ?? centsToEuros(b.max_purchase_cents));
              if (Number.isNaN(t) || Number.isNaN(m)) { setMsg({ kind: "error", text: "Vul bedragen in zoals 500 of 499,99" }); return; }
              void run(() => api("/api/budget", { method: "PUT", body: JSON.stringify({ total_budget_cents: t, max_purchase_cents: m }) }), "Budget opgeslagen.");
            }}>
              <Input label="Totaalbudget (€)" inputMode="decimal" value={total ?? centsToEuros(b.total_cents)} onChange={(e) => setTotal(e.target.value)} />
              <Input label="Maximum per aankoop (€)" inputMode="decimal" value={max ?? centsToEuros(b.max_purchase_cents)} onChange={(e) => setMax(e.target.value)} />
              {b.total_cents ? <div className="space-y-1"><Meter used={b.spent_cents + b.reserved_cents} limit={b.total_cents} />
                <p className="text-xs text-zinc-500">{formatPct((b.spent_cents + b.reserved_cents) / b.total_cents * 100)} van je totaalbudget is gebruikt.</p></div> : null}
              <div className="flex justify-end"><Button type="submit">Limieten opslaan</Button></div>
            </form>
          </Card>
        )}
        <Card id="apart-budget" title="Budget per set, product of winkel" subtitle="Gereserveerd en uitgegeven geld tellen allebei mee.">
          <form className="grid items-end gap-2 sm:grid-cols-[1fr_2fr_1fr_auto]" onSubmit={(e) => {
            e.preventDefault();
            const c = eurosToCents(limit);
            if (c === null || Number.isNaN(c)) { setMsg({ kind: "error", text: "Vul een bedrag in zoals 250" }); return; }
            void run(() => api(changing ? `/api/budget/allocations/${changing}` : "/api/budget/allocations", { method: changing ? "PUT" : "POST", body: JSON.stringify({ scope, scope_id: Number(item), limit_cents: c }) })
              .then(() => { setItem(""); setLimit(""); setChanging(null); }), changing ? "Budget aangepast." : "Budget toegevoegd.");
          }}>
            <Select label="Soort" value={scope} onChange={(e) => { setScope(e.target.value as typeof scope); setItem(""); }}>
              <option value="set">Set</option><option value="product">Product</option><option value="shop">Winkel</option>
            </Select>
            <Select label="Welke" value={item} onChange={(e) => setItem(e.target.value)} required>
              <option value="">Kies…</option>
              {options.map((o) => <option key={o.id} value={o.id}>{o.name}{"language" in o ? ` (${o.language})` : ""}</option>)}
            </Select>
            <Input label="Limiet (€)" inputMode="decimal" value={limit} onChange={(e) => setLimit(e.target.value)} required />
            <Button type="submit">{changing ? "Opslaan" : "Toevoegen"}</Button>
          </form>
          <div className="mt-4 space-y-3">
            {b?.allocations.length === 0 && <p className="text-sm text-zinc-500">Nog geen aparte budgetten.</p>}
            {b?.allocations.map((a) => (
              <div key={a.id}>
                <div className="flex flex-wrap items-center justify-between gap-x-3 text-sm">
                  <span><span className="text-xs uppercase text-zinc-500">{{ set: "Set", product: "Product", shop: "Winkel" }[a.scope]}</span> {a.name ?? "(verwijderd)"}</span>
                  <span className="flex items-center gap-2 tabular-nums">{formatMoney(a.used_cents)} van {formatMoney(a.limit_cents)}
                    <button aria-label={`Limiet voor ${a.name} aanpassen`} className="text-xs text-blue-600 hover:underline dark:text-blue-400"
                      onClick={() => { setScope(a.scope); setItem(String(a.scope_id)); setLimit(centsToEuros(a.limit_cents)); setChanging(a.id); document.getElementById("apart-budget")?.scrollIntoView(); }}>aanpassen</button>
                    <button aria-label={`Budget voor ${a.name} verwijderen`} className="text-zinc-400 hover:text-red-600"
                      onClick={async () => { if (await confirmAction(`Budget voor ${a.name ?? "dit onderdeel"} verwijderen?`)) void run(() => api(`/api/budget/allocations/${a.id}`, { method: "DELETE" }), "Budget verwijderd."); }}><Trash2 size={13} /></button></span>
                </div>
                <Meter used={a.used_cents} limit={a.limit_cents} />
                <div className="text-[11px] text-zinc-500">{a.remaining_cents >= 0 ? `${formatMoney(a.remaining_cents)} over` : `${formatMoney(-a.remaining_cents)} te veel`}</div>
              </div>
            ))}
          </div>
        </Card>
      </div>
      <Card title="Per maand" subtitle="Wat je uitgaf aan inkoop en wat je verkocht"
        action={months && months.length > 0 && <ExportButton name="per-maand" rows={months} columns={[["Maand", (m) => formatMonth(m.month)], ["Ingekocht", (m) => inEuros(m.spent_cents)], ["Omzet", (m) => inEuros(m.revenue_cents)], ["Winst", (m) => inEuros(m.realized_profit_cents)]]} />}>
        {months && months.length > 0 ? (
          <div className="space-y-4">
            <MonthlyChart data={months} />
            <Table>
              <thead><tr><th>Maand</th><th className="text-right">Ingekocht</th><th className="text-right">Omzet</th><th className="text-right">Winst</th></tr></thead>
              <tbody>{[...months].reverse().map((m) => (
                <tr key={m.month}><td>{formatMonth(m.month)}</td><td className="text-right tabular-nums">{formatMoney(m.spent_cents)}</td>
                  <td className="text-right tabular-nums">{formatMoney(m.revenue_cents)}</td><td className="text-right tabular-nums"><Amount cents={m.realized_profit_cents} /></td></tr>
              ))}
                {months.length > 1 && <tr className="font-semibold"><td>Samen</td><td className="text-right tabular-nums">{formatMoney(sums.spent)}</td><td className="text-right tabular-nums">{formatMoney(sums.revenue)}</td><td className="text-right tabular-nums"><Amount cents={sums.profit} /></td></tr>}
              </tbody>
            </Table>
          </div>
        ) : <EmptyState>Nog geen inkopen of verkopen vastgelegd.</EmptyState>}
      </Card>
    </div>
  );
}
