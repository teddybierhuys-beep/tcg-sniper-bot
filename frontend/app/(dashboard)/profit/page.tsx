"use client";

import { useEffect, useMemo, useState } from "react";
import { Alert, Card, Input, PageHeader, Select } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatMoney } from "@/lib/api";
import type { AppSettings, Opportunity, Product, ProfitResult } from "@/lib/types";
import { useApi } from "@/lib/useApi";

type Form = Record<"purchase" | "inbound" | "conservative" | "normal" | "optimistic" | "fee" | "payPct" | "payFixed" |
  "outShip" | "packaging" | "other" | "tax" | "quantity", string>;

const neg = (v: number) => (v === 0 ? 0 : -v);
const pct = (v: number | null) => (v === null ? "—" : `${v.toFixed(1)}%`);

function fromSettings(s: AppSettings): Partial<Form> {
  return { fee: String(s.marketplace_fee_pct), payPct: String(s.payment_fee_pct), payFixed: centsToEuros(s.payment_fee_fixed_cents),
    outShip: centsToEuros(s.outbound_shipping_cents), packaging: centsToEuros(s.packaging_cents), other: centsToEuros(s.other_costs_cents), tax: String(s.tax_pct) };
}

export default function ProfitPage() {
  const { data: settings } = useApi<AppSettings>("/api/settings");
  const { data: products } = useApi<Product[]>("/api/products");
  const [f, setF] = useState<Form>({ purchase: "", inbound: "0", conservative: "", normal: "", optimistic: "", fee: "5", payPct: "0",
    payFixed: "0", outShip: "5", packaging: "1", other: "0", tax: "0", quantity: "1" });
  const [loaded, setLoaded] = useState(false);
  const [basis, setBasis] = useState<string | null>(null);
  const [result, setResult] = useState<Record<"conservative" | "normal" | "optimistic", ProfitResult> | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (settings && !loaded) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- one-time prefill from saved assumptions
      setF((cur) => ({ ...cur, ...fromSettings(settings) }));
      setLoaded(true);
    }
  }, [settings, loaded]);

  const parsed = useMemo(() => {
    const c = (k: keyof Form) => eurosToCents(f[k]);
    const money = { purchase: c("purchase"), inbound: c("inbound"), con: c("conservative"), nor: c("normal"), opt: c("optimistic"),
      payFixed: c("payFixed"), outShip: c("outShip"), packaging: c("packaging"), other: c("other") };
    const nums = { fee: Number(f.fee.replace(",", ".")), payPct: Number(f.payPct.replace(",", ".")), tax: Number(f.tax.replace(",", ".")), q: Number(f.quantity) };
    if (Object.values(money).some((v) => Number.isNaN(v)) || Object.values(nums).some((v) => Number.isNaN(v))) {
      return { error: "Use numbers like 54,99 for amounts and 5 for percentages", body: null };
    }
    if (money.purchase === null || money.nor === null) return { error: null, body: null };
    const base = { purchase_price_cents: money.purchase, resale_price_cents: money.nor, quantity: Math.max(1, nums.q || 1),
      inbound_shipping_cents: money.inbound ?? 0, marketplace_fee_pct: nums.fee, payment_fee_pct: nums.payPct,
      payment_fee_fixed_cents: money.payFixed ?? 0, outbound_shipping_cents: money.outShip ?? 0, packaging_cents: money.packaging ?? 0,
      other_costs_cents: money.other ?? 0, tax_pct: nums.tax };
    return { error: null, body: JSON.stringify({ base, conservative_resale_cents: money.con ?? money.nor, optimistic_resale_cents: money.opt ?? money.nor }) };
  }, [f]);

  useEffect(() => {
    if (!parsed.body) return;
    const body = parsed.body;
    const t = setTimeout(() => {
      api<Record<"conservative" | "normal" | "optimistic", ProfitResult>>("/api/profit/scenarios", { method: "POST", body })
        .then((r) => { setResult(r); setError(null); }).catch((e) => setError(e.message));
    }, 250);
    return () => clearTimeout(t);
  }, [parsed]);

  async function prefill(productId: string) {
    if (!productId) return;
    const o = await api<Opportunity>(`/api/opportunities/${productId}`);
    setF((cur) => ({ ...cur,
      purchase: o.purchase ? centsToEuros(o.purchase.price_cents) : cur.purchase,
      conservative: o.scenarios ? centsToEuros(o.scenarios.conservative.inputs.resale_price_cents) : cur.conservative,
      normal: o.scenarios ? centsToEuros(o.scenarios.normal.inputs.resale_price_cents) : cur.normal,
      optimistic: o.scenarios ? centsToEuros(o.scenarios.optimistic.inputs.resale_price_cents) : cur.optimistic }));
    setBasis([o.purchase?.basis, o.scenarios?.basis].filter(Boolean).join(" · ") || "No data for this product yet; enter prices yourself.");
  }

  const field = (k: keyof Form, label: string, hint?: string) => (
    <div><Input label={label} value={f[k]} inputMode="decimal" onChange={(e) => setF({ ...f, [k]: e.target.value })} />{hint && <p className="mt-0.5 text-[11px] text-zinc-500">{hint}</p>}</div>
  );
  const rows: [string, (r: ProfitResult) => string, boolean?][] = [
    ["Total purchase cost", (r) => formatMoney(r.total_purchase_cost_cents)],
    ["Gross revenue", (r) => formatMoney(r.gross_revenue_cents)],
    ["Marketplace fees", (r) => formatMoney(neg(r.marketplace_fees_cents))],
    ["Payment fees", (r) => formatMoney(neg(r.payment_fees_cents))],
    ["Shipping to buyer", (r) => formatMoney(neg(r.outbound_shipping_cents))],
    ["Packaging", (r) => formatMoney(neg(r.packaging_cents))],
    ["Other costs", (r) => formatMoney(neg(r.other_costs_cents))],
    ["Total selling costs", (r) => formatMoney(r.total_selling_costs_cents)],
    ["Tax (assumption)", (r) => formatMoney(neg(r.tax_cents))],
    ["Net profit", (r) => formatMoney(r.net_profit_cents), true],
    ["Net profit per unit", (r) => formatMoney(r.net_profit_per_unit_cents)],
    ["Profit margin", (r) => pct(r.margin_pct)],
    ["ROI", (r) => pct(r.roi_pct)],
    ["Break-even resale price", (r) => formatMoney(r.break_even_resale_cents)],
  ];

  return (
    <div className="space-y-5">
      <PageHeader title="Profit Calculator" description="Theoretical net profit for a purchase, in three scenarios. Every assumption is visible and editable here; defaults come from Settings." />
      <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
        <Card title="Inputs">
          <div className="space-y-3">
            <Select label="Fill in from a product (optional)" defaultValue="" onChange={(e) => void prefill(e.target.value)}>
              <option value="">— Enter manually —</option>
              {products?.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language})</option>)}
            </Select>
            {basis && <p className="text-xs text-zinc-500">{basis}</p>}
            <div className="grid grid-cols-2 gap-2">
              {field("purchase", "Purchase price € / unit")}
              {field("quantity", "Quantity")}
              {field("inbound", "Inbound shipping € (total)")}
            </div>
            <div className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Resale price per unit</div>
            <div className="grid grid-cols-3 gap-2">
              {field("conservative", "Conservative €")}
              {field("normal", "Normal €")}
              {field("optimistic", "Optimistic €")}
            </div>
            <div className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Selling costs (assumptions)</div>
            <div className="grid grid-cols-2 gap-2">
              {field("fee", "Marketplace fee %")}
              {field("payPct", "Payment fee %")}
              {field("payFixed", "Payment fee € / sale")}
              {field("outShip", "Shipping € / sale")}
              {field("packaging", "Packaging € / sale")}
              {field("other", "Other costs € (total)")}
              {field("tax", "Tax % of profit")}
            </div>
            <p className="text-[11px] text-zinc-500">Fees differ per platform and seller type; check your own. Tax depends on your actual situation (private seller, business, VAT scheme). The tax field is a simple assumption, not tax advice.</p>
          </div>
        </Card>
        <Card title="Result" subtitle="Theoretical profit: nothing is realised until you actually sell.">
          {(parsed.error || error) && <Alert>{parsed.error || error}</Alert>}
          {!result || !parsed.body ? <p className="text-sm text-zinc-500">Enter at least a purchase price and a normal resale price.</p> : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm [&_td]:px-2 [&_td]:py-1.5 [&_th]:px-2 [&_th]:py-1.5">
                <thead><tr className="border-b border-zinc-200 text-xs uppercase tracking-wide text-zinc-500 dark:border-zinc-800">
                  <th className="text-left"></th><th className="text-right">Conservative</th><th className="text-right">Normal</th><th className="text-right">Optimistic</th></tr></thead>
                <tbody>
                  {rows.map(([label, fn, strong]) => (
                    <tr key={label} className={`border-b border-zinc-100 dark:border-zinc-800/70 ${strong ? "font-semibold" : ""}`}>
                      <td>{label}</td>
                      {(["conservative", "normal", "optimistic"] as const).map((k) => (
                        <td key={k} className={`text-right tabular-nums ${strong ? (result[k].net_profit_cents >= 0 ? "text-green-700 dark:text-green-400" : "text-red-700 dark:text-red-400") : ""}`}>{fn(result[k])}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
