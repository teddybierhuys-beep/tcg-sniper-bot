"use client";

import { useState } from "react";
import Link from "next/link";
import { Alert, Badge, Button, Card, DemoBadge, EmptyState, Input, PageHeader, Select, StatTile, Table } from "@/components/ui";
import { api, formatDateTime, formatMoney, formatPct } from "@/lib/api";
import type { PlanLine, PlanPreview, PlanSummary, Product, SavedPlan, SourceComparison } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { Coins, PackageCheck, Store, TrendingUp } from "lucide-react";
import { confirmAction } from "@/lib/feedback";

const STRATEGY = { cheapest: "Laagste totaalprijs", fewest_shops: "Zo min mogelijk winkels" } as const;

function Lines({ lines }: { lines: PlanLine[] }) {
  return (
    <Table>
      <thead><tr><th>Winkel</th><th className="text-right">Aantal</th><th className="text-right">Per stuk</th><th className="text-right">Verzending</th><th className="text-right">Totaal</th><th>Limiet</th><th>Let op</th></tr></thead>
      <tbody>{lines.map((l) => (
        <tr key={l.shop_id}>
          <td className="font-medium">{l.shop} {l.is_demo && <DemoBadge />}</td>
          <td className="text-right tabular-nums">{l.quantity}</td>
          <td className="text-right tabular-nums">{formatMoney(l.unit_price_cents)}</td>
          <td className="text-right tabular-nums">{formatMoney(l.shipping_cents)}</td>
          <td className="text-right font-medium tabular-nums">{formatMoney(l.line_total_cents)}</td>
          <td className="text-xs text-zinc-500">{l.limit_reason ?? "onbekend"}</td>
          <td className="text-xs text-zinc-500">{l.notes?.join(" · ")}</td>
        </tr>
      ))}</tbody>
    </Table>
  );
}

function Summary({ s }: { s: PlanSummary }) {
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label="Gepland" icon={PackageCheck} value={`${s.planned_units} / ${s.requested}`} hint={s.shortfall ? `${s.shortfall} te weinig` : "Alles is te krijgen"} />
        <StatTile label="Winkels" icon={Store} value={s.shops_used} hint={`${s.excluded.length} niet gebruikt`} />
        <StatTile label="Totale kosten" icon={Coins} value={formatMoney(s.total_cents)} hint={`Gemiddeld ${formatMoney(s.avg_unit_cost_cents)} per stuk, met ${formatMoney(s.shipping_cents)} verzending`} />
        <StatTile label="Verwachte winst" icon={TrendingUp} value={formatMoney(s.expected_profit_cents)} hint={s.expected_roi_pct != null ? `${formatPct(s.expected_roi_pct)} rendement · ${s.profit_basis}` : s.profit_basis} />
      </div>
      {s.includes_demo && <Alert kind="info">Dit plan gebruikt voorbeeldgegevens en is alleen om rond te kijken.</Alert>}
      {s.warnings.map((w) => <Alert key={w} kind="info">{w}</Alert>)}
      {s.excluded.length > 0 && (
        <div className="text-sm"><span className="font-medium">Niet gebruikt: </span>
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
    <Card title="Verdeel een aankoop" subtitle="Verdeelt het aantal over winkels met voorraad, binnen hun limieten, jouw maximum en je budget. Winkels waar doorverkopen niet mag, doen niet mee.">
      <form className="grid items-end gap-3 sm:grid-cols-[2fr_1fr_1fr_auto]" onSubmit={async (e) => {
        e.preventDefault();
        try { setPreview(await api<PlanPreview>("/api/acquisition/preview", { method: "POST", body: body() })); setError(null); }
        catch (err) { setError(err instanceof Error ? err.message : "Dat is niet gelukt"); }
      }}>
        <Select label="Product" value={product} onChange={(e) => setProduct(e.target.value)} required>
          <option value="">Kies…</option>
          {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language}){p.is_demo ? " · voorbeeld" : ""}</option>)}
        </Select>
        <Input label="Aantal" type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} required />
        <Select label="Voorkeur" value={strategy} onChange={(e) => setStrategy(e.target.value as keyof typeof STRATEGY)}>
          {Object.entries(STRATEGY).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
        <Button type="submit">Bereken</Button>
      </form>
      {error && <div className="mt-3"><Alert>{error}</Alert></div>}
      {preview && (
        <div className="mt-5 space-y-4">
          <Summary s={preview.summary} />
          {preview.lines.length > 0 ? <Lines lines={preview.lines} /> : <EmptyState>Geen enkele winkel kan dit nu leveren.</EmptyState>}
          {preview.lines.length > 0 && (
            <div className="flex justify-end">
              <Button onClick={async () => {
                try { await api("/api/acquisition/plans", { method: "POST", body: body() }); setPreview(null); onSaved(); }
                catch (err) { setError(err instanceof Error ? err.message : "Dat is niet gelukt"); }
              }}>Plan bewaren</Button>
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
    <Card title="Winkel of groothandel?" subtitle="Vergelijkt een grotere aankoop bij winkels met de offertes die je bij Groothandels hebt bewaard.">
      <form className="grid items-end gap-3 sm:grid-cols-[2fr_1fr_auto]" onSubmit={async (e) => {
        e.preventDefault();
        try { setData(await api<SourceComparison>(`/api/acquisition/compare?product_id=${product}&quantity=${qty}`)); setError(null); }
        catch (err) { setError(err instanceof Error ? err.message : "Dat is niet gelukt"); }
      }}>
        <Select label="Product" value={product} onChange={(e) => setProduct(e.target.value)} required>
          <option value="">Kies…</option>
          {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language}){p.is_demo ? " · voorbeeld" : ""}</option>)}
        </Select>
        <Input label="Aantal" type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} required />
        <Button type="submit">Vergelijk</Button>
      </form>
      {error && <div className="mt-3"><Alert>{error}</Alert></div>}
      {data && (
        <div className="mt-5 space-y-3">
          {data.cheapest ? <Alert kind="success">Goedkoopst: {data.cheapest.text}</Alert> : <Alert kind="info">Niemand kan dit aantal nu leveren.</Alert>}
          <Table>
            <thead><tr><th>Waar</th><th className="text-right">Aantal</th><th className="text-right">Totaal</th><th className="text-right">Per stuk</th><th className="text-right">Verw. winst</th><th>Let op</th></tr></thead>
            <tbody>
              <tr><td className="font-medium">Winkels ({data.retail.summary.shops_used})</td>
                <td className="text-right tabular-nums">{data.retail.summary.planned_units}</td>
                <td className="text-right tabular-nums">{formatMoney(data.retail.summary.total_cents)}</td>
                <td className="text-right tabular-nums">{formatMoney(data.retail.summary.avg_unit_cost_cents)}</td>
                <td className="text-right tabular-nums">{formatMoney(data.retail.summary.expected_profit_cents)}</td>
                <td className="text-xs text-zinc-500">{data.retail.summary.warnings.join(" ")}</td></tr>
              {data.quotes.map((q) => (
                <tr key={q.quote_id} className={q.usable ? "" : "opacity-60"}>
                  <td className="font-medium">{q.supplier} <span className="text-xs font-normal text-zinc-500">{q.description}</span> {q.verified ? <Badge tone="green">nagekeken</Badge> : <Badge tone="amber">niet nagekeken</Badge>}</td>
                  <td className="text-right tabular-nums">{q.units}</td>
                  <td className="text-right tabular-nums">{formatMoney(q.total_cents)}</td>
                  <td className="text-right tabular-nums">{formatMoney(q.avg_unit_cost_cents)}</td>
                  <td className="text-right tabular-nums">{formatMoney(q.expected_profit_cents)}</td>
                  <td className="text-xs text-zinc-500">{q.problems.join(" · ") || "—"}</td>
                </tr>
              ))}
            </tbody>
          </Table>
          {data.quotes.length === 0 && <p className="text-xs text-zinc-500">Nog geen offertes voor dit product. Voeg ze toe bij <Link className="underline" href="/wholesale">Groothandels</Link>.</p>}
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
  const act = async (path: string, method: string, success: string, question?: string) => {
    if (question && !(await confirmAction(question, { yes: method === "DELETE" ? "Verwijderen" : "Ja, annuleren" }))) return;
    try { await api(path, { method }); setMsg({ kind: "success", text: success }); void reload(); }
    catch (err) { setMsg({ kind: "error", text: err instanceof Error ? err.message : "Dat is niet gelukt" }); }
  };
  return (
    <div className="space-y-5">
      <PageHeader title="Inkoopplanner"
        description="Meer kopen dan één winkel toelaat? Verdeel het over winkels zonder limieten te overschrijden. Bevestig je een plan, dan staan de aankopen klaar bij Aankopen." />
      <div className="flex w-fit gap-1 rounded-lg border border-zinc-200 p-1 text-sm dark:border-zinc-800" role="tablist">
        {(["plan", "bulk"] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={`rounded-md px-3 py-1.5 ${tab === t ? "bg-zinc-200 font-medium dark:bg-zinc-800" : "text-zinc-500"}`}>
            {t === "plan" ? "Verdelen over winkels" : "Winkel of groothandel"}
          </button>
        ))}
      </div>
      {products && (tab === "plan" ? <Planner products={products} onSaved={() => { setMsg({ kind: "success", text: "Plan bewaard." }); void reload(); }} /> : <Bulk products={products} />)}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}

      <Card title="Bewaarde plannen" subtitle="Een plan bevestigen zet per winkel een aankoop klaar bij Aankopen.">
        {plans && plans.length === 0 && <EmptyState>Nog geen plannen bewaard.</EmptyState>}
        <div className="space-y-5">
          {plans?.map((p) => (
            <div key={p.id} className="space-y-3 border-b border-zinc-100 pb-5 last:border-0 last:pb-0 dark:border-zinc-800">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="font-semibold">{p.desired_quantity}× {p.product}</span>
                  <span className="ml-2 text-xs text-zinc-500">{STRATEGY[p.strategy as keyof typeof STRATEGY] ?? p.strategy} · {formatDateTime(p.created_at)}</span>
                  <Badge tone={p.status === "confirmed" ? "green" : p.status === "draft" ? "blue" : "gray"}>{{ draft: "concept", confirmed: "bevestigd", cancelled: "geannuleerd" }[p.status]}</Badge>
                  {p.summary.includes_demo && <DemoBadge />}
                </div>
                <div className="flex gap-2">
                  {p.status === "draft" && <Button onClick={() => void act(`/api/acquisition/plans/${p.id}/confirm`, "POST", "Plan bevestigd. De aankopen staan klaar bij Aankopen.")}>Plan bevestigen</Button>}
                  {p.status === "draft" && <Button variant="secondary" onClick={() => void act(`/api/acquisition/plans/${p.id}/cancel`, "POST", "Plan geannuleerd.", "Dit plan annuleren?")}>Annuleren</Button>}
                  {p.status === "confirmed" && <Link href="/purchases" className="rounded-md border border-zinc-300 px-3 py-2 text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800">Naar aankopen</Link>}
                  <Button variant="danger" onClick={() => void act(`/api/acquisition/plans/${p.id}`, "DELETE", "Plan verwijderd.", `Plan voor ${p.desired_quantity}× ${p.product} verwijderen?`)}>Verwijderen</Button>
                </div>
              </div>
              <p className="text-sm text-zinc-500">{p.summary.planned_units} stuks bij {p.summary.shops_used} {p.summary.shops_used === 1 ? "winkel" : "winkels"} · {formatMoney(p.summary.total_cents)} totaal · verwachte winst {formatMoney(p.summary.expected_profit_cents)}. Prijzen van het moment waarop het plan is gemaakt.</p>
              <Lines lines={p.lines} />
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
