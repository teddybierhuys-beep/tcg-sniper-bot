"use client";

import { Fragment, useMemo, useState } from "react";
import Link from "next/link";
import { ChevronDown, ChevronRight } from "lucide-react";
import { Alert, Badge, Button, Checkbox, DemoBadge, EmptyState, LoadError, Loading, PageHeader, Select, Table } from "@/components/ui";
import { api, formatMoney, formatPct, timeAgo } from "@/lib/api";
import type { Opportunity } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const STATUS_TONE: Record<Opportunity["status"], "green" | "blue" | "gray" | "amber" | "red"> = {
  excellent: "green", interesting: "blue", neutral: "gray", risky: "amber", not_profitable: "red", insufficient_data: "gray",
};

function DecisionButtons({ productId }: { productId: number }) {
  const [saved, setSaved] = useState<string | null>(null);
  const record = async (decision: "skipped" | "watching") => {
    try {
      await api("/api/deals", { method: "POST", body: JSON.stringify({ product_id: productId, decision }) });
      setSaved(decision === "skipped" ? "Opgeslagen als overgeslagen." : "Opgeslagen als in de gaten houden.");
    } catch (e) { setSaved(e instanceof Error ? e.message : "Dat is niet gelukt"); }
  };
  if (saved) return <span className="text-xs text-zinc-500">{saved} <Link className="underline" href="/deals">Bekijk beslissingen</Link></span>;
  return (
    <>
      <Button variant="secondary" onClick={() => void record("skipped")}>Overslaan</Button>
      <Button variant="secondary" onClick={() => void record("watching")}>In de gaten houden</Button>
    </>
  );
}

function Breakdown({ o }: { o: Opportunity }) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <div>
        <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-zinc-500">Zo komt de score tot stand</div>
        <ul className="space-y-2">
          {o.components.map((c) => (
            <li key={c.key}>
              <div className="flex justify-between text-sm"><span>{c.label}</span><span className="tabular-nums">{c.score} / {c.max}</span></div>
              <div className="mt-0.5 h-1.5 rounded-full bg-zinc-200 dark:bg-zinc-800" role="meter" aria-valuemin={0} aria-valuemax={c.max} aria-valuenow={c.score} aria-label={c.label}>
                <div className="h-1.5 rounded-full bg-blue-600 dark:bg-blue-400" style={{ width: `${(c.score / c.max) * 100}%` }} />
              </div>
              <div className="text-[11px] text-zinc-500">{c.has_data ? "" : "Geen gegevens · "}{c.reason}</div>
            </li>
          ))}
        </ul>
      </div>
      <div className="space-y-3">
        {o.purchase && <p className="text-sm"><strong>Inkoopprijs:</strong> {formatMoney(o.purchase.price_cents)} · {o.purchase.basis}{o.purchase.observed_at ? ` (${timeAgo(o.purchase.observed_at)})` : ""}</p>}
        {o.scenarios && (
          <>
            <p className="text-xs text-zinc-500">Verkoopprijs gebaseerd op: {o.scenarios.basis}</p>
            <table className="w-full text-sm [&_td]:py-1 [&_th]:py-1">
              <thead><tr className="text-xs text-zinc-500"><th className="text-left">Als de prijs</th><th className="text-right">Verkoop</th><th className="text-right">Nettowinst</th><th className="text-right">Marge</th><th className="text-right">Rendement</th></tr></thead>
              <tbody>{(["conservative", "normal", "optimistic"] as const).map((k) => {
                const r = o.scenarios![k];
                return <tr key={k} className="border-t border-zinc-100 dark:border-zinc-800"><td>{{ conservative: "laag is", normal: "normaal is", optimistic: "hoog is" }[k]}</td>
                  <td className="text-right tabular-nums">{formatMoney(r.inputs.resale_price_cents)}</td>
                  <td className={`text-right tabular-nums ${r.net_profit_cents >= 0 ? "text-green-700 dark:text-green-400" : "text-red-700 dark:text-red-400"}`}>{formatMoney(r.net_profit_cents)}</td>
                  <td className="text-right tabular-nums">{formatPct(r.margin_pct)}</td><td className="text-right tabular-nums">{formatPct(r.roi_pct)}</td></tr>;
              })}</tbody>
            </table>
          </>
        )}
        {o.notes.map((n) => <Alert key={n} kind="info">{n}</Alert>)}
        <div className="flex flex-wrap items-center gap-2">
          {o.purchase?.actual && o.purchase.shop_id && (
            <Link href={`/purchases?product=${o.product_id}&shop=${o.purchase.shop_id}`}
              className="inline-block rounded-md bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-500">
              Aankoop klaarzetten bij {o.purchase.shop}
            </Link>
          )}
          <DecisionButtons productId={o.product_id} />
        </div>
        <p className="text-[11px] text-zinc-500">Gebaseerd op {o.market.completed_sales ? `${o.market.completed_sales.count} verkopen` : "geen verkopen"}, laatst bijgewerkt {timeAgo(o.market.last_observation_at)}. Kosten en minimale winst stel je in bij <Link className="underline" href="/settings">Instellingen</Link>.</p>
      </div>
    </div>
  );
}

export default function OpportunitiesPage() {
  const [monitoredOnly, setMonitoredOnly] = useState(false);
  const { data, error, reload } = useApi<Opportunity[]>(`/api/opportunities?monitored_only=${monitoredOnly}`);
  const [status, setStatus] = useState("");
  const [open, setOpen] = useState<number | null>(null);
  const rows = useMemo(() => (data ?? []).filter((o) => !status || o.status === status), [data, status]);
  return (
    <div className="space-y-5">
      <PageHeader title="Kansenscanner"
        description="Elk product krijgt een score van 0 tot 100. Klik op een product om te zien waarom. Zonder bekende verkopen wordt een product nooit beter dan neutraal." />
      <div className="flex flex-wrap items-center gap-4">
        <div className="w-52"><Select aria-label="Filter op beoordeling" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Alle beoordelingen</option><option value="excellent">Uitstekende kans</option><option value="interesting">Interessant</option>
          <option value="neutral">Neutraal</option><option value="risky">Riskant</option><option value="not_profitable">Geen winst</option><option value="insufficient_data">Te weinig gegevens</option>
        </Select></div>
        <Checkbox label="Alleen gevolgde producten" checked={monitoredOnly} onChange={(e) => setMonitoredOnly(e.target.checked)} />
      </div>
      {error && <LoadError text={error} retry={reload} />}
      {!data && !error && <Loading />}
      {data && rows.length === 0 && <EmptyState>Geen producten gevonden.</EmptyState>}
      {rows.length > 0 && (
        <Table>
          <thead><tr><th></th><th>Product</th><th>Score</th><th>Beoordeling</th><th className="text-right">Inkoop</th><th className="text-right">Verkocht voor</th><th className="text-right">Nettowinst</th><th className="text-right">Rendement</th></tr></thead>
          <tbody>
            {rows.map((o) => (
              <Fragment key={o.product_id}>
                <tr tabIndex={0} aria-expanded={open === o.product_id} onKeyDown={(e) => { if (e.key === "Enter") setOpen(open === o.product_id ? null : o.product_id); }} className="cursor-pointer hover:bg-zinc-50 dark:hover:bg-zinc-800/40" onClick={() => setOpen(open === o.product_id ? null : o.product_id)}>
                  <td className="w-8 text-zinc-500">{open === o.product_id ? <ChevronDown size={16} /> : <ChevronRight size={16} />}</td>
                  <td><div className="flex items-center gap-1.5 font-medium">{o.is_demo && <DemoBadge />}{o.product}</div><div className="text-xs text-zinc-500">{o.language}</div></td>
                  <td><div className="flex items-center gap-2"><span className="w-8 text-right font-semibold tabular-nums">{o.score}</span>
                    <div className="h-1.5 w-20 rounded-full bg-zinc-200 dark:bg-zinc-800"><div className="h-1.5 rounded-full bg-blue-600 dark:bg-blue-400" style={{ width: `${o.score}%` }} /></div></div></td>
                  <td><Badge tone={STATUS_TONE[o.status]}>{o.status_label}</Badge></td>
                  <td className="text-right tabular-nums">{o.purchase ? formatMoney(o.purchase.price_cents) : "—"}{o.purchase && !o.purchase.actual && <div className="text-[11px] text-zinc-500">doelprijs, niet op voorraad</div>}</td>
                  <td className="text-right tabular-nums">{formatMoney(o.market.completed_sales?.median_cents)}</td>
                  <td className="text-right tabular-nums">{o.scenarios ? formatMoney(o.scenarios.normal.net_profit_cents) : "—"}</td>
                  <td className="text-right tabular-nums">{o.scenarios?.normal.roi_pct != null ? formatPct(Math.round(o.scenarios.normal.roi_pct)) : "—"}</td>
                </tr>
                {open === o.product_id && <tr><td></td><td colSpan={7} className="bg-zinc-50/60 py-4 dark:bg-zinc-950/40">
                  {o.status === "insufficient_data" ? <p className="text-sm text-zinc-500">{o.notes.join(" ")}</p> : <Breakdown o={o} />}
                </td></tr>}
              </Fragment>
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}
