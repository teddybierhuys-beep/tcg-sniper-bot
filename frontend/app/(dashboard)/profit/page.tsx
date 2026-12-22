"use client";

import { useEffect, useMemo, useState } from "react";
import { Alert, Button, Card, Input, PageHeader, Select } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatMoney, formatPct, parsePct, pctToInput } from "@/lib/api";
import type { AppSettings, Opportunity, Product, ProfitResult } from "@/lib/types";
import { useSaved } from "@/lib/list";
import { useApi } from "@/lib/useApi";

type Form = Record<"purchase" | "inbound" | "conservative" | "normal" | "optimistic" | "fee" | "payPct" | "payFixed" |
  "outShip" | "packaging" | "other" | "tax" | "quantity", string>;

const neg = (v: number) => (v === 0 ? 0 : -v);
const pct = (v: number | null) => (v === null ? "—" : formatPct(v));

function fromSettings(s: AppSettings): Partial<Form> {
  return { fee: pctToInput(s.marketplace_fee_pct), payPct: pctToInput(s.payment_fee_pct), payFixed: centsToEuros(s.payment_fee_fixed_cents),
    outShip: centsToEuros(s.outbound_shipping_cents), packaging: centsToEuros(s.packaging_cents), other: centsToEuros(s.other_costs_cents), tax: pctToInput(s.tax_pct) };
}

export default function ProfitPage() {
  const { data: settings } = useApi<AppSettings>("/api/settings");
  const { data: products } = useApi<Product[]>("/api/products");
  // What you filled in is still there when you come back from another page.
  const [kept, keep] = useSaved<Form | null>("winstrekenaar", null);
  const [f, setF] = useState<Form>(kept ?? { purchase: "", inbound: "0", conservative: "", normal: "", optimistic: "", fee: "5", payPct: "0",
    payFixed: "0", outShip: "5", packaging: "1", other: "0", tax: "0", quantity: "1" });
  const [loaded, setLoaded] = useState(kept !== null);
  const [pick, setPick] = useState("");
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
  useEffect(() => { if (loaded) keep(f); }, [f, loaded, keep]);

  const parsed = useMemo(() => {
    const c = (k: keyof Form) => eurosToCents(f[k]);
    const money = { purchase: c("purchase"), inbound: c("inbound"), con: c("conservative"), nor: c("normal"), opt: c("optimistic"),
      payFixed: c("payFixed"), outShip: c("outShip"), packaging: c("packaging"), other: c("other") };
    const nums = { fee: parsePct(f.fee), payPct: parsePct(f.payPct), tax: parsePct(f.tax), q: Number(f.quantity) };
    if (Object.values(money).some((v) => Number.isNaN(v)) || Object.values(nums).some((v) => Number.isNaN(v))) {
      return { error: "Vul bedragen in zoals 54,99 en percentages zoals 5", body: null };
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
    setPick(productId);
    if (!productId) return;
    const o = await api<Opportunity>(`/api/opportunities/${productId}`);
    setF((cur) => ({ ...cur,
      purchase: o.purchase ? centsToEuros(o.purchase.price_cents) : cur.purchase,
      conservative: o.scenarios ? centsToEuros(o.scenarios.conservative.inputs.resale_price_cents) : cur.conservative,
      normal: o.scenarios ? centsToEuros(o.scenarios.normal.inputs.resale_price_cents) : cur.normal,
      optimistic: o.scenarios ? centsToEuros(o.scenarios.optimistic.inputs.resale_price_cents) : cur.optimistic }));
    setBasis([o.purchase?.basis, o.scenarios?.basis].filter(Boolean).join(" · ") || "Van dit product is nog niets bekend. Vul de prijzen zelf in.");
  }

  const field = (k: keyof Form, label: string, hint?: string) => (
    <div><Input label={label} value={f[k]} inputMode="decimal" onChange={(e) => setF({ ...f, [k]: e.target.value })} />{hint && <p className="mt-0.5 text-[11px] text-zinc-500">{hint}</p>}</div>
  );
  const rows: [string, (r: ProfitResult) => string, boolean?][] = [
    ["Totale inkoop", (r) => formatMoney(r.total_purchase_cost_cents)],
    ["Omzet", (r) => formatMoney(r.gross_revenue_cents)],
    ["Commissie platform", (r) => formatMoney(neg(r.marketplace_fees_cents))],
    ["Betaalkosten", (r) => formatMoney(neg(r.payment_fees_cents))],
    ["Verzending naar koper", (r) => formatMoney(neg(r.outbound_shipping_cents))],
    ["Verpakking", (r) => formatMoney(neg(r.packaging_cents))],
    ["Overige kosten", (r) => formatMoney(neg(r.other_costs_cents))],
    ["Totale verkoopkosten", (r) => formatMoney(r.total_selling_costs_cents)],
    ["Belasting (schatting)", (r) => formatMoney(neg(r.tax_cents))],
    ["Nettowinst", (r) => formatMoney(r.net_profit_cents), true],
    ["Nettowinst per stuk", (r) => formatMoney(r.net_profit_per_unit_cents)],
    ["Winstmarge", (r) => pct(r.margin_pct)],
    ["Rendement op inkoop", (r) => pct(r.roi_pct)],
    ["Laagste prijs zonder verlies", (r) => formatMoney(r.break_even_resale_cents)],
  ];
  // Lines that are zero everywhere only make the list longer.
  const always = new Set(["Totale inkoop", "Omzet", "Nettowinst"]);
  const useful = result ? rows.filter(([label, fn]) => always.has(label) || !(["conservative", "normal", "optimistic"] as const).every((k) => fn(result[k]) === formatMoney(0))) : [];
  const single = Number(f.quantity) <= 1;
  const clear = () => {
    setPick(""); setBasis(null); setResult(null);
    setF({ ...f, purchase: "", inbound: "0", conservative: "", normal: "", optimistic: "", quantity: "1", ...(settings ? fromSettings(settings) : {}) });
  };

  return (
    <div className="space-y-5">
      <PageHeader title="Winstrekenaar" description="Wat houd je over? Reken een aankoop door met een lage, normale en hoge verkoopprijs. De kosten komen uit je Instellingen en kun je hier aanpassen." />
      <div className="grid gap-4 lg:grid-cols-[22rem_1fr]">
        <Card title="Invullen" action={<Button type="button" variant="secondary" className="px-2! py-1! text-xs" onClick={clear}>Leegmaken</Button>}>
          <div className="space-y-3">
            <Select label="Overnemen van een product (hoeft niet)" value={pick} onChange={(e) => void prefill(e.target.value)}>
              <option value="">Zelf invullen</option>
              {products?.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language})</option>)}
            </Select>
            {basis && <p className="text-xs text-zinc-500">{basis}</p>}
            <div className="grid grid-cols-3 items-end gap-2">
              {field("purchase", "Inkoop (€)")}
              {field("quantity", "Aantal")}
              {field("inbound", "Verzending (€)")}
            </div>
            <div className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Verkoopprijs per stuk</div>
            <div className="grid grid-cols-3 gap-2">
              {field("conservative", "Laag (€)")}
              {field("normal", "Normaal (€)")}
              {field("optimistic", "Hoog (€)")}
            </div>
            <div className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Verkoopkosten</div>
            <div className="grid grid-cols-2 gap-2">
              {field("fee", "Commissie (%)")}
              {field("payPct", "Betaalkosten (%)")}
              {field("payFixed", "Betaalkosten (€)")}
              {field("outShip", "Verzending (€)")}
              {field("packaging", "Verpakking (€)")}
              {field("other", "Overig totaal (€)")}
              {field("tax", "Belasting (%)")}
            </div>
            <p className="text-[11px] text-zinc-500">Bedragen gelden per verkoop, tenzij er totaal staat. Kosten verschillen per platform. Belasting hangt af van jouw situatie; dit veld is een schatting, geen belastingadvies.</p>
          </div>
        </Card>
        <Card title="Resultaat" className="self-start lg:sticky lg:top-20" subtitle="Een berekening vooraf: winst heb je pas als je echt verkoopt.">
          {(parsed.error || error) && <Alert>{parsed.error || error}</Alert>}
          {!result || !parsed.body ? <p className="text-sm text-zinc-500">Vul minstens de inkoopprijs en de normale verkoopprijs in.</p> : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm [&_td]:px-2 [&_td]:py-1.5 [&_th]:px-2 [&_th]:py-1.5">
                <thead><tr className="border-b border-zinc-200 text-xs uppercase tracking-wide text-zinc-500 dark:border-zinc-800">
                  <th className="text-left"></th><th className="text-right">Laag</th><th className="text-right">Normaal</th><th className="text-right">Hoog</th></tr></thead>
                <tbody>
                  {useful.filter(([label]) => !(single && label === "Nettowinst per stuk")).map(([label, fn, strong]) => (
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
