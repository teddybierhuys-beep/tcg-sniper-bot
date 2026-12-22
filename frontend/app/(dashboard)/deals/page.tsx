"use client";

import { useState } from "react";
import { CheckCircle2, Eye, Plus, ScrollText, TrendingUp, XCircle } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, DemoBadge, EmptyState, LoadError, Loading, PageHeader, Select, StatTile, Table, Textarea } from "@/components/ui";
import { api, formatDateTime, formatMoney, formatPct } from "@/lib/api";
import type { Deal, DealsData, Product } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { confirmAction, toast } from "@/lib/feedback";

const DECISION: Record<Deal["decision"], { label: string; tone: "green" | "gray" | "blue" }> = {
  bought: { label: "Gekocht", tone: "green" }, skipped: { label: "Overgeslagen", tone: "gray" }, watching: { label: "In de gaten houden", tone: "blue" },
};

function Signed({ cents }: { cents: number | null | undefined }) {
  if (cents === null || cents === undefined) return <span className="text-zinc-500">—</span>;
  return <span className={cents >= 0 ? "text-green-700 dark:text-green-400" : "text-red-700 dark:text-red-400"}>{cents > 0 ? "+" : ""}{formatMoney(cents)}</span>;
}

function Hindsight({ d }: { d: Deal }) {
  const r = d.retro;
  if (d.decision === "bought") {
    if (!r.units_sold) return <span className="text-xs text-zinc-500">{r.units_bought ?? 0} gekocht, nog niets verkocht</span>;
    return <span className="text-xs">{r.units_sold}/{r.units_bought} verkocht · verdiend <Signed cents={r.realized_profit_cents} />
      {r.vs_expected_per_unit_cents !== undefined && <> · <Signed cents={r.vs_expected_per_unit_cents} /> per stuk vergeleken met verwacht</>}</span>;
  }
  if (r.hypothetical_profit_per_unit_cents !== undefined)
    return <span className="text-xs">Zou nu <Signed cents={r.hypothetical_profit_per_unit_cents} /> per stuk opleveren</span>;
  return <span className="text-xs text-zinc-500">Geen verkopen bekend om mee te vergelijken</span>;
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
      } catch (err) { setError(err instanceof Error ? err.message : "Opslaan is niet gelukt"); }
    }}>
      {!deal && <>
        <Select label="Product" value={product} onChange={(e) => setProduct(e.target.value)} required>
          <option value="">Kies…</option>
          {products?.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language})</option>)}
        </Select>
        <p className="text-xs text-zinc-500">De score en prijzen van dit moment worden erbij bewaard.</p>
      </>}
      {deal?.decision !== "bought" && (
        <Select label="Beslissing" value={decision} onChange={(e) => setDecision(e.target.value as Deal["decision"])}>
          <option value="skipped">Overgeslagen</option><option value="watching">In de gaten houden</option>
        </Select>
      )}
      <Textarea label="Waarom?" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Bijv. te duur, maximaal 1 per klant, wacht op nieuwe voorraad" />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Opslaan</Button></div>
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
      <PageHeader title="Beslissingen"
        description="Kijk terug of je goed koos. Aankopen komen hier vanzelf in, met de cijfers van dat moment. Wat je overslaat, leg je zelf vast."
        actions={<Button onClick={() => setEditing("new")}><Plus size={15} className="mr-1 inline" />Beslissing vastleggen</Button>} />
      {s && (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatTile label="Beslissingen" icon={ScrollText} value={s.total} hint={`${s.bought} gekocht · ${s.skipped} overgeslagen · ${s.watching} in de gaten`} />
          <StatTile label="Gekocht en verkocht" icon={CheckCircle2} value={s.deals_with_results} hint="Aankopen waarvan je minstens één stuk verkocht" />
          <StatTile label="Verdiend" icon={TrendingUp} value={<Signed cents={s.realized_profit_cents} />} hint="Uit deze aankopen" />
          <StatTile label="Vergeleken met verwacht" icon={Eye} value={<Signed cents={s.avg_vs_expected_per_unit_cents} />} hint="Gemiddeld verschil per stuk" />
        </div>
      )}
      <div className="w-48"><Select aria-label="Filter op beslissing" value={filter} onChange={(e) => setFilter(e.target.value)}>
        <option value="">Alle beslissingen</option><option value="bought">Gekocht</option><option value="skipped">Overgeslagen</option><option value="watching">In de gaten houden</option>
      </Select></div>
      {error && <LoadError text={error} retry={reload} />}
      {!data && !error && <Loading />}
      {data && data.deals.length === 0 && <EmptyState>Nog geen beslissingen. Leg een bestelling vast bij Aankopen of sla iets over bij de Kansenscanner.</EmptyState>}
      {data && data.deals.length > 0 && (
        <Table>
          <thead><tr><th>Wanneer</th><th>Product</th><th>Beslissing</th><th className="text-right">Score toen</th><th className="text-right">Inkoop</th><th className="text-right">Verw. winst p.st.</th><th className="text-right">Marktprijs toen en nu</th><th>Achteraf</th><th></th></tr></thead>
          <tbody>{data.deals.map((d) => (
            <tr key={d.id}>
              <td className="whitespace-nowrap text-xs">{formatDateTime(d.decided_at)}</td>
              <td><span className="font-medium">{d.product}</span> <span className="text-xs text-zinc-500">({d.language})</span> {d.is_demo && <DemoBadge />}
                <div className="text-xs text-zinc-500">{d.shop ?? ""}{d.reason ? `${d.shop ? " · " : ""}${d.reason}` : ""}</div></td>
              <td><Badge tone={DECISION[d.decision].tone}>{DECISION[d.decision].label}</Badge></td>
              <td className="text-right tabular-nums">{d.score ?? "—"}</td>
              <td className="text-right tabular-nums">{formatMoney(d.buy_price_cents)}</td>
              <td className="text-right tabular-nums">{formatMoney(d.expected_profit_cents)}{d.expected_profit_cents !== null && !d.resale_from_market && <div className="text-[11px] text-zinc-500">jouw schatting</div>}</td>
              <td className="whitespace-nowrap text-right tabular-nums">{d.market_median_cents === null && d.retro.market_median_now_cents === null ? "—" : <>{formatMoney(d.market_median_cents)} → {formatMoney(d.retro.market_median_now_cents)}</>}
                {d.retro.median_change_pct !== null && <div className="text-[11px] text-zinc-500">{d.retro.median_change_pct > 0 ? "+" : ""}{formatPct(d.retro.median_change_pct)}</div>}</td>
              <td><Hindsight d={d} /></td>
              <td className="whitespace-nowrap text-right">
                <button className="text-xs text-blue-600 hover:underline dark:text-blue-400" onClick={() => setEditing(d)}>aanpassen</button>{" "}
                <button className="text-xs text-red-600 hover:underline" aria-label={`Beslissing over ${d.product} verwijderen`}
                  onClick={async () => { if (!(await confirmAction("Deze beslissing verwijderen?"))) return; await api(`/api/deals/${d.id}`, { method: "DELETE" }); toast("Beslissing verwijderd."); void reload(); }}><XCircle size={13} className="inline" /></button>
              </td>
            </tr>
          ))}</tbody>
        </Table>
      )}
      {editing && <Modal title={editing === "new" ? "Beslissing vastleggen" : `Beslissing aanpassen: ${editing.product}`} onClose={() => setEditing(null)}>
        <DecisionForm deal={editing === "new" ? undefined : editing} onDone={() => { setEditing(null); toast("Beslissing opgeslagen."); void reload(); }} /></Modal>}
    </div>
  );
}
