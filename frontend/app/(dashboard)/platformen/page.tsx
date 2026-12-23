"use client";

import { useEffect, useState } from "react";
import { Alert, Amount, Badge, Button, Card, Input, LoadError, Loading, PageHeader, Table } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatMoney, formatPct, parsePct, pctToInput } from "@/lib/api";
import { useSaved } from "@/lib/list";
import { useApi, useSettled } from "@/lib/useApi";

type Platform = {
  id: number; key: string; name: string; commission_pct: number; payment_pct: number; fixed_fee_cents: number;
  commission_cap_cents: number | null; enabled: boolean; notes: string | null; builtin: boolean;
};
type Result = {
  key: string; name: string; price_cents: number; fees_cents: number; net_cents: number; profit_cents: number | null;
  fee_pct_of_price: number;
};

/** Where do I keep the most? Fees per platform (editable) and a side-by-side comparison. */
export default function PlatformsPage() {
  const { data, error, reload } = useApi<Platform[]>("/api/platforms");
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);
  const [calc, setCalc] = useSaved("platformen", { price: "50", cost: "", shipCharged: "", shipCost: "", packaging: "" });
  const [results, setResults] = useState<Result[] | null>(null);

  const [problem, setProblem] = useState<string | null>(null);
  const [onlyMine, setOnlyMine] = useSaved("platformen-alleen", false);
  const settled = useSettled(JSON.stringify(calc));

  // Calculates by itself while you type; also again after changing the fees below.
  useEffect(() => {
    const c = JSON.parse(settled) as typeof calc;
    const [price, cost, shipCharged, shipCost, packaging] = [c.price, c.cost, c.shipCharged, c.shipCost, c.packaging].map(eurosToCents);
    const wrong = price === null || [price, cost, shipCharged, shipCost, packaging].some(Number.isNaN);
    let old = false;
    const work = wrong ? Promise.reject(new Error("Vul een verkoopprijs in, zoals 49,95.")) : api<{ results: Result[] }>("/api/platforms/compare", {
      method: "POST",
      body: JSON.stringify({ price_cents: price, cost_cents: cost, shipping_charged_cents: shipCharged ?? 0, shipping_cost_cents: shipCost ?? 0, packaging_cents: packaging ?? 0 }),
    });
    work.then((r) => { if (!old) { setResults(r.results); setProblem(null); } })
      .catch((err) => { if (!old) setProblem(err instanceof Error ? err.message : "Er ging iets mis"); });
    return () => { old = true; };
  }, [settled, data]);

  const mine = new Set(data?.filter((p) => p.enabled).map((p) => p.key));
  const shown = results?.filter((r) => !onlyMine || mine.has(r.key)) ?? null;

  return (
    <div className="space-y-6">
      <PageHeader title="Verkoopplatformen"
        description="Wat houd je over op Whatnot, Cardmarket, eBay, Vinted of je eigen webshop? Platformen veranderen hun kosten soms: controleer de percentages met je eigen uitbetalingsoverzicht en pas ze hieronder aan." />
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}

      <Card title="Vergelijk een verkoop">
        <div className="grid grid-cols-2 items-end gap-3 sm:grid-cols-3 lg:grid-cols-5">
          <Input label="Verkoopprijs (€)" inputMode="decimal" value={calc.price} onChange={(e) => setCalc({ ...calc, price: e.target.value })} />
          <Input label="Inkoopprijs (€)" inputMode="decimal" value={calc.cost} onChange={(e) => setCalc({ ...calc, cost: e.target.value })} />
          <Input label="Verzending van koper (€)" inputMode="decimal" value={calc.shipCharged} onChange={(e) => setCalc({ ...calc, shipCharged: e.target.value })} />
          <Input label="Jouw verzendkosten (€)" inputMode="decimal" value={calc.shipCost} onChange={(e) => setCalc({ ...calc, shipCost: e.target.value })} />
          <Input label="Verpakking (€)" inputMode="decimal" value={calc.packaging} onChange={(e) => setCalc({ ...calc, packaging: e.target.value })} />
        </div>
        {problem && <div className="mt-3"><Alert>{problem}</Alert></div>}
        {data && data.some((p) => !p.enabled) && <label className="mt-3 flex items-center gap-2 text-sm">
          <input type="checkbox" className="h-4 w-4 accent-blue-600" checked={onlyMine} onChange={(e) => setOnlyMine(e.target.checked)} /> Alleen platformen die ik gebruik</label>}
        {shown && !problem && (
          <div className="mt-4">
            <Table>
              <thead><tr><th>Platform</th><th>Kosten</th><th>Je houdt over</th><th>{shown[0]?.profit_cents === null ? "Verschil met beste" : "Winst"}</th></tr></thead>
              <tbody>{shown.map((r) => (
                <tr key={r.key}>
                  <td>{r.name} {r.net_cents === shown[0].net_cents && <Badge tone="green">beste</Badge>}</td>
                  <td>{formatMoney(r.fees_cents)} <span className="text-xs text-zinc-500">({formatPct(r.fee_pct_of_price)})</span></td>
                  <td className="font-medium">{formatMoney(r.net_cents)}</td>
                  <td>{r.profit_cents === null ? (r.net_cents === shown[0].net_cents ? "—" : formatMoney(r.net_cents - shown[0].net_cents)) : <Amount cents={r.profit_cents} />}</td>
                </tr>))}
              </tbody>
            </Table>
          </div>
        )}
      </Card>

      <Card title="Kosten per platform" subtitle="Commissie gaat over de prijs van het product; betaalkosten over wat de koper betaalt (product + verzending), plus een vast bedrag per bestelling.">
        {error && <LoadError text={error} retry={reload} />}
        {!data && !error && <Loading />}
        <div className="space-y-3">
          {data?.map((p) => <PlatformRow key={p.id} p={p} onSaved={async (text) => { await reload(); setMsg({ kind: "success", text }); }}
            onError={(text) => setMsg({ kind: "error", text })} />)}
        </div>
      </Card>
    </div>
  );
}

function PlatformRow({ p, onSaved, onError }: { p: Platform; onSaved: (t: string) => Promise<void>; onError: (t: string) => void }) {
  const [form, setForm] = useState({
    commission: pctToInput(p.commission_pct), payment: pctToInput(p.payment_pct),
    fixed: centsToEuros(p.fixed_fee_cents), enabled: p.enabled,
  });
  const [busy, setBusy] = useState(false);
  const changed = form.enabled !== p.enabled || parsePct(form.commission) !== p.commission_pct || parsePct(form.payment) !== p.payment_pct
    || eurosToCents(form.fixed) !== p.fixed_fee_cents;

  async function save() {
    const fixed = eurosToCents(form.fixed);
    if ([parsePct(form.commission), parsePct(form.payment)].some((n) => Number.isNaN(n) || n < 0 || n > 100) || fixed === null || Number.isNaN(fixed)) {
      onError(`Controleer de getallen bij ${p.name}.`);
      return;
    }
    setBusy(true);
    try {
      await api(`/api/platforms/${p.id}`, {
        method: "PUT",
        body: JSON.stringify({ name: p.name, commission_pct: parsePct(form.commission), payment_pct: parsePct(form.payment), fixed_fee_cents: fixed,
          commission_cap_cents: p.commission_cap_cents, enabled: form.enabled, notes: p.notes }),
      });
      await onSaved(`${p.name} opgeslagen.`);
    } catch (e) {
      onError(e instanceof Error ? e.message : "Er ging iets mis");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
      <div className="grid grid-cols-3 items-end gap-3 lg:grid-cols-[1fr_repeat(3,7.5rem)_auto_auto]">
        <div className="col-span-3 self-center lg:col-span-1">
          <div className="font-medium">{p.name}</div>
          {p.notes && <div className="text-xs text-zinc-500">{p.notes}</div>}
        </div>
        <Input label="Commissie %" inputMode="decimal" value={form.commission} onChange={(e) => setForm({ ...form, commission: e.target.value })} />
        <Input label="Betaalkosten %" inputMode="decimal" value={form.payment} onChange={(e) => setForm({ ...form, payment: e.target.value })} />
        <Input label="Vast (€)" inputMode="decimal" value={form.fixed} onChange={(e) => setForm({ ...form, fixed: e.target.value })} />
        <label className="col-span-2 flex items-center gap-2 pb-2 text-sm lg:col-span-1">
          <input type="checkbox" className="h-4 w-4 accent-blue-600" checked={form.enabled} onChange={(e) => setForm({ ...form, enabled: e.target.checked })} />
          Gebruik ik
        </label>
        <Button variant={changed ? "primary" : "secondary"} disabled={busy || !changed} onClick={() => void save()}>Opslaan</Button>
      </div>
    </div>
  );
}
