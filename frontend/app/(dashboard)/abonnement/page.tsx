"use client";

import { useEffect, useState } from "react";
import { AccountDetails } from "@/components/AccountDetails";
import { AdministrationDownload } from "@/components/AdministrationDownload";
import { useAuth } from "@/components/AuthProvider";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, Card, Input, LoadError, Loading, PageHeader, Table } from "@/components/ui";
import { api, formatMoney, parseTime } from "@/lib/api";
import { useApi } from "@/lib/useApi";

type Billing = {
  billing_enabled: boolean; plan: string; status: string; is_platform: boolean; has_access: boolean;
  trial_ends_at: string | null; paid_until: string | null; has_subscription: boolean;
  prices: Record<Currency, Record<Plan, Record<Interval, { list: number; price: number }>>>;
  currency: Currency; interval: Interval; founder: boolean; discount_pct: number;
  limits: Limits; plan_limits: Record<Plan, Limits>; usage: { logins: number; watches: number };
  next_plan: Plan | null; period_end: string | null;
  upgrade_cents: Record<Plan, number> | null;   // null = switching is not possible now; 0 = not a bigger plan
  ai: { limit: number; used: number; left: number | null };
  support_email: string | null; workspace_name: string; is_owner: boolean;
};
type Plan = "basic" | "pro" | "max";   // "pro" is called Plus on screen
type Currency = "EUR" | "GBP" | "USD";
type Interval = "month" | "year";
type Limits = { logins: number; watches: number | null; release_mode: boolean; connections: boolean };

const CURRENCIES: Currency[] = ["EUR", "GBP", "USD"];

const PLANS: { key: Plan; name: string; blurb: string }[] = [
  { key: "basic", name: "Basis", blurb: "Voor wie alleen verkoopt en zijn winst wil bijhouden." },
  { key: "pro", name: "Plus", blurb: "Voor wie met een team werkt, meer volgt en bij releases snel wil zijn." },
  { key: "max", name: "Max", blurb: "Alles van Plus, en je volgt zoveel winkellinks als je wilt." },
];

/** What each plan includes, side by side. */
const COMPARE: { label: string; value: (l: Limits, plan: Plan) => string }[] = [
  { label: "Voorraad, inkoop, verkopen en winst", value: () => "✓" },
  { label: "Kosten per platform vergelijken", value: () => "✓" },
  { label: "Winkels volgen en Telegram-meldingen", value: () => "✓" },
  { label: "Winkellinks tegelijk volgen (één product bij één winkel)", value: (l) => l.watches === null ? "Onbeperkt" : `${l.watches}` },
  { label: "Logins voor je team", value: (l) => `${l.logins}` },
  { label: "Release-modus (extra snel checken bij nieuwe sets)", value: (l) => l.release_mode ? "✓" : "—" },
  { label: "Whatnot-koppeling (orders automatisch ophalen)", value: (l) => l.connections ? "✓" : "—" },
  { label: "AI-analist (vragen per maand)", value: (_, plan) => plan === "basic" ? "—" : "100" },
];

const PLAN_NAMES: Record<string, string> = { trial: "Proefperiode", basic: "Basis", pro: "Plus", max: "Max", free: "Gratis" };

function date(iso: string | null) {
  return iso ? new Intl.DateTimeFormat("nl-NL", { dateStyle: "long" }).format(parseTime(iso)) : "—";
}

export default function BillingPage() {
  const { refresh } = useAuth();
  const { data, error, reload } = useApi<Billing>("/api/billing");
  const [msg, setMsg] = useState<{ kind: "error" | "success" | "info"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [leaving, setLeaving] = useState<"cancel" | "delete" | null>(null);   // which "are you sure" window is open
  const [switching, setSwitching] = useState<Plan | null>(null);   // the plan in the "are you sure" window
  const [confirmName, setConfirmName] = useState("");
  const [currency, setCurrency] = useState<Currency | null>(null);   // null = what the account uses now
  const [period, setPeriod] = useState<Interval | null>(null);

  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("betaald")) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- message after returning from Mollie
      setMsg({ kind: "info", text: "Bedankt! Zodra Mollie de betaling bevestigt (meestal binnen een minuut) staat je abonnement aan." });
      const t = setTimeout(() => { void reload(); void refresh(); }, 5000);
      return () => clearTimeout(t);
    }
  }, [reload, refresh]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setMsg(null);
    try {
      await action();
    } catch (e) {
      setMsg({ kind: "error", text: e instanceof Error ? e.message : "Er ging iets mis" });
    } finally {
      setBusy(false);
    }
  }

  const checkout = (plan: Plan) => run(async () => {
    const r = await api<{ checkout_url: string }>("/api/billing/checkout", {
      method: "POST", body: JSON.stringify({ plan, currency: currency ?? data?.currency, interval: period ?? data?.interval }),
    });
    window.location.href = r.checkout_url;   // Mollie's own payment page
  });

  const switchPlan = (plan: Plan) => run(async () => {
    setSwitching(null);
    const r = await api<{ checkout_url: string | null }>("/api/billing/switch", { method: "POST", body: JSON.stringify({ plan }) });
    if (r.checkout_url) {
      window.location.href = r.checkout_url;
      return;
    }
    await reload();
    setMsg({ kind: "success", text: "Je overstap is geregeld." });
  });

  const cancel = () => run(async () => {
    setLeaving(null);
    await api("/api/billing/cancel", { method: "POST" });
    await reload();
    setMsg({ kind: "success", text: "Opgezegd. Je houdt toegang tot het einde van de betaalde periode. Je administratie downloaden kan ook daarna nog, onderaan deze pagina." });
  });

  const exportData = () => run(async () => {
    const data = await api<unknown>("/api/account/export");
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "mijn-gegevens.json";
    a.click();
    URL.revokeObjectURL(url);
  });

  const deleteAccount = () => run(async () => {
    setLeaving(null);
    await api("/api/account/delete", { method: "POST", body: JSON.stringify({ confirm_name: confirmName }) });
    await refresh();
  });

  if (error && !data) return <LoadError text={error} retry={reload} />;
  if (!data) return <Loading />;

  // A running subscription keeps its currency and period.
  const cur = data.upgrade_cents ? data.currency : currency ?? data.currency;
  const per = data.upgrade_cents ? data.interval : period ?? data.interval;
  const money = (cents: number) => formatMoney(cents, cur);

  const tooManyLinks = (plan: Plan) => {
    const max = data.plan_limits[plan].watches;
    return max !== null && data.usage.watches > max
      ? `Je volgt nu ${data.usage.watches} winkellinks. Bij ${PLAN_NAMES[plan]} blijven de ${max} oudste aanstaan. De rest gaat uit, maar wordt niet verwijderd.`
      : null;
  };

  function planAction(plan: Plan, name: string) {
    if (!data) return null;
    const off = busy || !data.is_owner;
    if (!data.billing_enabled) return <p className="text-xs text-zinc-500">Kiezen kan zodra betalen aanstaat.</p>;
    if (data.has_subscription && data.plan === plan) {
      return data.next_plan
        ? <Button variant="secondary" disabled={off} onClick={() => void switchPlan(plan)}>Toch {name} houden</Button>
        : <Badge tone="green">Je huidige abonnement</Badge>;
    }
    if (data.has_subscription && data.next_plan === plan) return <Badge tone="amber">Vanaf {date(data.period_end)}</Badge>;
    if (data.upgrade_cents) return <Button disabled={off} onClick={() => setSwitching(plan)}>Overstappen naar {name}</Button>;
    return <Button disabled={off || (data.has_subscription && data.has_access)} onClick={() => void checkout(plan)}>Kies {name}</Button>;
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Abonnement" description={`Account van ${data.workspace_name}.`} />
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      {!data.has_access && <Alert>Je proefperiode of abonnement is afgelopen. Kies hieronder een abonnement om verder te gaan. Je gegevens zijn bewaard.</Alert>}

      <Card title="Huidige situatie">
        <div className="space-y-2 text-sm">
          <p>Abonnement: <Badge tone={data.has_access ? "green" : "red"}>{PLAN_NAMES[data.plan] ?? data.plan}</Badge>
            {data.founder && <> <Badge tone="blue">founder</Badge></>}
            {data.status === "cancelled" && <> <Badge tone="amber">opgezegd</Badge></>}
            {data.status === "past_due" && <> <Badge tone="red">betaling mislukt</Badge></>}
          </p>
          {data.plan === "trial" && <p>Gratis tot en met {date(data.trial_ends_at)}. In je proefperiode kun je alles van Plus gebruiken.</p>}
          {data.next_plan && <p>Vanaf {date(data.period_end)} stap je over naar {PLAN_NAMES[data.next_plan]}.</p>}
          {data.paid_until && <p>Betaald tot {date(data.paid_until)}.</p>}
          {data.discount_pct > 0 && <p>Als founder krijg je {data.discount_pct}% korting op elke betaling, zolang je abonnement loopt.</p>}
          <p>Gebruik: {data.usage.logins} van {data.limits.logins} logins · {data.usage.watches}
            {data.limits.watches === null ? " gevolgde winkellinks (onbeperkt)" : ` van ${data.limits.watches} gevolgde winkellinks`}</p>
          <p>AI-vragen deze maand: {data.ai.limit < 0 ? "onbeperkt" : `${data.ai.used} van ${data.ai.limit}`}</p>
          {!data.billing_enabled && <p className="text-zinc-500">Betalen staat nog niet aan: je kunt de app voorlopig gratis gebruiken.</p>}
          {data.support_email && <p className="text-zinc-500">Vragen? Mail naar {data.support_email}.</p>}
        </div>
      </Card>

      {!data.is_platform && data.plan !== "free" && (
        <>
          {!data.upgrade_cents && <div className="flex flex-wrap items-center gap-4 text-sm">
            <div className="inline-flex overflow-hidden rounded-lg border border-zinc-300 dark:border-zinc-700" role="group" aria-label="Betaalperiode">
              {(["month", "year"] as Interval[]).map((iv) => (
                <button key={iv} type="button" aria-pressed={per === iv} onClick={() => setPeriod(iv)}
                  className={`px-3 py-1.5 ${per === iv ? "bg-blue-600 text-white" : ""}`}>
                  {iv === "month" ? "Per maand" : "Per jaar (2 maanden gratis)"}
                </button>
              ))}
            </div>
            <label className="flex items-center gap-2">Valuta
              <select value={cur} onChange={(e) => setCurrency(e.target.value as Currency)}
                className="rounded-lg border border-zinc-300 bg-white px-2 py-1.5 dark:border-zinc-700 dark:bg-zinc-950">
                {CURRENCIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </label>
            {cur === "USD" && <span className="text-zinc-500">Prijzen in dollar zijn zonder sales tax.</span>}
          </div>}
          <div className="grid gap-4 md:grid-cols-3">
            {PLANS.map((p) => {
              const price = data.prices[cur][p.key][per];
              return (
                <Card key={p.key} title={p.name} subtitle={p.blurb}>
                  <p className="mb-4">
                    <span className="text-2xl font-bold">{money(price.price)}</span>
                    <span className="text-sm text-zinc-500"> per {per === "month" ? "maand" : "jaar"}</span>
                    {price.price < price.list && <span className="ml-2 text-sm text-zinc-500 line-through">{money(price.list)}</span>}
                  </p>
                  {planAction(p.key, p.name)}
                  {!data.has_subscription && data.billing_enabled && tooManyLinks(p.key) &&
                    <p className="mt-3 text-xs text-zinc-500">{tooManyLinks(p.key)}</p>}
                </Card>
              );
            })}
          </div>
          <Card title="Wat zit erin?">
            <Table>
              <thead><tr><th></th>{PLANS.map((p) => <th key={p.key}>{p.name}</th>)}</tr></thead>
              <tbody>{COMPARE.map((row) => (
                <tr key={row.label}><td>{row.label}</td>{PLANS.map((p) => <td key={p.key}>{row.value(data.plan_limits[p.key], p.key)}</td>)}</tr>
              ))}</tbody>
            </Table>
          </Card>
        </>
      )}
      {data.has_subscription && data.is_owner && (
        <Button variant="secondary" disabled={busy} onClick={() => setLeaving("cancel")}>Abonnement opzeggen</Button>
      )}

      {data.is_owner && (
        <Card title="Je gegevens" subtitle="Volgens de privacywet (AVG) kun je je gegevens altijd aanpassen, meenemen of laten wissen.">
          <div className="space-y-4 text-sm">
            <AccountDetails onSaved={reload} />
            <div className="space-y-2 border-t border-zinc-200 pt-4 dark:border-zinc-800">
              <p><b>Je administratie downloaden.</b> Dit kan altijd, ook als je hebt opgezegd.</p>
              <AdministrationDownload />
              <button type="button" disabled={busy} onClick={() => void exportData()} className="text-xs text-zinc-500 hover:underline">
                Technisch bestand (JSON), om over te zetten naar een ander programma
              </button>
            </div>
            {!data.is_platform && (
              <div className="space-y-2 border-t border-zinc-200 pt-4 dark:border-zinc-800">
                <p><b>Account verwijderen.</b> Typ de naam van je bedrijf (<b>{data.workspace_name}</b>) om te bevestigen.</p>
                <Input label="Naam van je bedrijf" value={confirmName} onChange={(e) => setConfirmName(e.target.value)} />
                <Button variant="danger" disabled={busy || confirmName !== data.workspace_name} onClick={() => setLeaving("delete")}>
                  Verwijder mijn account en alle gegevens
                </Button>
              </div>
            )}
          </div>
        </Card>
      )}

      {switching && data.upgrade_cents && (
        <Modal title={`Overstappen naar ${PLAN_NAMES[switching]}`} onClose={() => setSwitching(null)}>
          <div className="space-y-4 text-sm">
            {data.upgrade_cents[switching] > 0
              ? <p>Je betaalt nu eenmalig ongeveer <b>{money(data.upgrade_cents[switching])}</b>. Dat is het prijsverschil tot {date(data.period_end)}. Zodra dat betaald is, heb je {PLAN_NAMES[switching]}.</p>
              : <p>Je houdt {PLAN_NAMES[data.plan]} tot {date(data.period_end)}. Daarna begint {PLAN_NAMES[switching]}.</p>}
            <p>Vanaf {date(data.period_end)} betaal je {money(data.prices[cur][switching][per].price)} per {per === "month" ? "maand" : "jaar"}.</p>
            {tooManyLinks(switching) && <Alert kind="info">{tooManyLinks(switching)}</Alert>}
            <div className="flex flex-wrap justify-end gap-2 border-t border-zinc-200 pt-4 dark:border-zinc-800">
              <Button variant="secondary" onClick={() => setSwitching(null)}>Terug</Button>
              <Button disabled={busy} onClick={() => void switchPlan(switching)}>
                {data.upgrade_cents[switching] > 0 ? "Naar betalen" : "Ja, stap over"}
              </Button>
            </div>
          </div>
        </Modal>
      )}

      {leaving && (
        <Modal title={leaving === "cancel" ? "Abonnement opzeggen" : "Account verwijderen"} onClose={() => setLeaving(null)}>
          <div className="space-y-4 text-sm">
            {leaving === "cancel"
              ? <p>Je kunt de app blijven gebruiken tot het einde van de betaalde periode{data.paid_until && ` (${date(data.paid_until)})`}.</p>
              : <Alert>Al je gegevens worden meteen en voorgoed gewist. Daarna kun je niets meer downloaden.</Alert>}
            <div className="space-y-2">
              <p><b>Download eerst je administratie</b>, dan heb je alles nog.</p>
              <AdministrationDownload />
            </div>
            <div className="flex flex-wrap justify-end gap-2 border-t border-zinc-200 pt-4 dark:border-zinc-800">
              <Button variant="secondary" onClick={() => setLeaving(null)}>Terug</Button>
              <Button variant="danger" disabled={busy} onClick={() => void (leaving === "cancel" ? cancel() : deleteAccount())}>
                {leaving === "cancel" ? "Ja, zeg mijn abonnement op" : "Ja, verwijder alles voorgoed"}
              </Button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
