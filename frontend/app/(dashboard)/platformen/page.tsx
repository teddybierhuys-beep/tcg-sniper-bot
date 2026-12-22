"use client";

import { useState } from "react";
import { Alert, Badge, Button, Card, Input, LoadError, Loading, PageHeader, Table } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatMoney } from "@/lib/api";
import { useApi } from "@/lib/useApi";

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
  const [calc, setCalc] = useState({ price: "50", cost: "", shipCharged: "", shipCost: "", packaging: "" });
  const [results, setResults] = useState<Result[] | null>(null);

  async function compare(e?: React.FormEvent) {
    e?.preventDefault();
    setMsg(null);
    const price = eurosToCents(calc.price);
    if (price === null || Number.isNaN(price)) {
      setMsg({ kind: "error", text: "Vul een geldige verkoopprijs in." });
      return;
    }
    const num = (v: string) => { const c = eurosToCents(v); return c === null || Number.isNaN(c) ? 0 : c; };
    try {
      const r = await api<{ results: Result[] }>("/api/platforms/compare", {
        method: "POST",
        body: JSON.stringify({
          price_cents: price, cost_cents: calc.cost.trim() ? num(calc.cost) : null,
          shipping_charged_cents: num(calc.shipCharged), shipping_cost_cents: num(calc.shipCost), packaging_cents: num(calc.packaging),
        }),
      });
      setResults(r.results);
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof Error ? err.message : "Er ging iets mis" });
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Verkoopplatformen"
        description="Wat houd je over op Whatnot, Cardmarket, eBay, Vinted of je eigen webshop? Platformen veranderen hun kosten soms: controleer de percentages met je eigen uitbetalingsoverzicht en pas ze hieronder aan." />
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}

      <Card title="Vergelijk een verkoop">
        <form onSubmit={(e) => void compare(e)} className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <Input label="Verkoopprijs (€)" inputMode="decimal" value={calc.price} onChange={(e) => setCalc({ ...calc, price: e.target.value })} />
          <Input label="Inkoopprijs (€)" inputMode="decimal" value={calc.cost} onChange={(e) => setCalc({ ...calc, cost: e.target.value })} />
          <Input label="Verzending betaald door koper (€)" inputMode="decimal" value={calc.shipCharged} onChange={(e) => setCalc({ ...calc, shipCharged: e.target.value })} />
          <Input label="Jouw verzendkosten (€)" inputMode="decimal" value={calc.shipCost} onChange={(e) => setCalc({ ...calc, shipCost: e.target.value })} />
          <Input label="Verpakking (€)" inputMode="decimal" value={calc.packaging} onChange={(e) => setCalc({ ...calc, packaging: e.target.value })} />
          <div className="flex items-end"><Button type="submit" className="w-full">Vergelijk</Button></div>
        </form>
        {results && (
          <div className="mt-4">
            <Table>
              <thead><tr><th>Platform</th><th>Kosten</th><th>Je houdt over</th><th>Winst</th></tr></thead>
              <tbody>{results.map((r, i) => (
                <tr key={r.key}>
                  <td>{r.name} {i === 0 && <Badge tone="green">beste</Badge>}</td>
                  <td>{formatMoney(r.fees_cents)} <span className="text-xs text-zinc-500">({r.fee_pct_of_price}%)</span></td>
                  <td className="font-medium">{formatMoney(r.net_cents)}</td>
                  <td className={r.profit_cents !== null && r.profit_cents < 0 ? "text-red-600" : ""}>{formatMoney(r.profit_cents)}</td>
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
    commission: String(p.commission_pct).replace(".", ","), payment: String(p.payment_pct).replace(".", ","),
    fixed: centsToEuros(p.fixed_fee_cents), enabled: p.enabled,
  });
  const [busy, setBusy] = useState(false);
  const pct = (v: string) => Number(v.replace(",", "."));

  async function save() {
    const fixed = eurosToCents(form.fixed);
    if ([pct(form.commission), pct(form.payment)].some((n) => Number.isNaN(n) || n < 0 || n > 100) || fixed === null || Number.isNaN(fixed)) {
      onError(`Controleer de getallen bij ${p.name}.`);
      return;
    }
    setBusy(true);
    try {
      await api(`/api/platforms/${p.id}`, {
        method: "PUT",
        body: JSON.stringify({ name: p.name, commission_pct: pct(form.commission), payment_pct: pct(form.payment), fixed_fee_cents: fixed,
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
      <div className="grid items-end gap-3 sm:grid-cols-[1fr_repeat(3,8rem)_auto_auto]">
        <div>
          <div className="font-medium">{p.name}</div>
          {p.notes && <div className="text-xs text-zinc-500">{p.notes}</div>}
        </div>
        <Input label="Commissie %" inputMode="decimal" value={form.commission} onChange={(e) => setForm({ ...form, commission: e.target.value })} />
        <Input label="Betaalkosten %" inputMode="decimal" value={form.payment} onChange={(e) => setForm({ ...form, payment: e.target.value })} />
        <Input label="Vast per bestelling (€)" inputMode="decimal" value={form.fixed} onChange={(e) => setForm({ ...form, fixed: e.target.value })} />
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input type="checkbox" className="h-4 w-4 accent-blue-600" checked={form.enabled} onChange={(e) => setForm({ ...form, enabled: e.target.checked })} />
          Gebruik ik
        </label>
        <Button variant="secondary" disabled={busy} onClick={() => void save()}>Opslaan</Button>
      </div>
    </div>
  );
}
