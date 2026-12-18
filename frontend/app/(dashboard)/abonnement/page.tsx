"use client";

import { useEffect, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Badge, Button, Card, Input, PageHeader } from "@/components/ui";
import { api, formatMoney } from "@/lib/api";
import { useApi } from "@/lib/useApi";

type Billing = {
  billing_enabled: boolean; plan: string; status: string; is_platform: boolean; has_access: boolean;
  trial_ends_at: string | null; paid_until: string | null; has_subscription: boolean;
  prices: { basic: number; pro: number }; ai: { limit: number; used: number; left: number | null };
  support_email: string | null; workspace_name: string; is_owner: boolean;
};

const PLAN_NAMES: Record<string, string> = { trial: "Proefperiode", basic: "Basis", pro: "Pro", free: "Gratis" };

function date(iso: string | null) {
  return iso ? new Intl.DateTimeFormat("nl-NL", { dateStyle: "long" }).format(new Date(iso)) : "—";
}

export default function BillingPage() {
  const { refresh } = useAuth();
  const { data, error, reload } = useApi<Billing>("/api/billing");
  const [msg, setMsg] = useState<{ kind: "error" | "success" | "info"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmName, setConfirmName] = useState("");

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

  const checkout = (plan: "basic" | "pro") => run(async () => {
    const r = await api<{ checkout_url: string }>("/api/billing/checkout", { method: "POST", body: JSON.stringify({ plan }) });
    window.location.href = r.checkout_url;   // Mollie's own payment page
  });

  const cancel = () => run(async () => {
    if (!window.confirm("Abonnement opzeggen? Je kunt de app blijven gebruiken tot het einde van de betaalde maand.")) return;
    await api("/api/billing/cancel", { method: "POST" });
    await reload();
    setMsg({ kind: "success", text: "Opgezegd. Je houdt toegang tot het einde van de betaalde periode." });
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
    if (!window.confirm("Weet je het zeker? Al je gegevens worden voorgoed gewist. Dit kun je niet ongedaan maken.")) return;
    await api("/api/account/delete", { method: "POST", body: JSON.stringify({ confirm_name: confirmName }) });
    await refresh();
  });

  if (error) return <Alert>{error}</Alert>;
  if (!data) return <p className="text-sm text-zinc-500">Laden…</p>;

  const plans: { key: "basic" | "pro"; name: string; price: number; features: string[] }[] = [
    { key: "basic", name: "Basis", price: data.prices.basic,
      features: ["Voorraad, inkoop en verkopen", "Kosten per verkoopplatform vergelijken", "Winkels volgen en Telegram-meldingen", "Whatnot koppelen"] },
    { key: "pro", name: "Pro", price: data.prices.pro,
      features: ["Alles uit Basis", "Snelle release-modus", "AI-analist (maandlimiet)", "Meerdere teamleden"] },
  ];

  return (
    <div className="space-y-6">
      <PageHeader title="Abonnement" description={`Account van ${data.workspace_name}.`} />
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      {!data.has_access && <Alert>Je proefperiode of abonnement is afgelopen. Kies hieronder een abonnement om verder te gaan. Je gegevens zijn bewaard.</Alert>}

      <Card title="Huidige situatie">
        <div className="space-y-2 text-sm">
          <p>Abonnement: <Badge tone={data.has_access ? "green" : "red"}>{PLAN_NAMES[data.plan] ?? data.plan}</Badge>
            {data.status === "cancelled" && <> <Badge tone="amber">opgezegd</Badge></>}
            {data.status === "past_due" && <> <Badge tone="red">betaling mislukt</Badge></>}
          </p>
          {data.plan === "trial" && <p>Gratis tot en met {date(data.trial_ends_at)}.</p>}
          {data.paid_until && <p>Betaald tot {date(data.paid_until)}.</p>}
          <p>AI-vragen deze maand: {data.ai.limit < 0 ? "onbeperkt" : `${data.ai.used} van ${data.ai.limit}`}</p>
          {!data.billing_enabled && <p className="text-zinc-500">Betalen staat nog niet aan: je kunt de app voorlopig gratis gebruiken.</p>}
          {data.support_email && <p className="text-zinc-500">Vragen? Mail naar {data.support_email}.</p>}
        </div>
      </Card>

      {data.billing_enabled && !data.is_platform && data.plan !== "free" && (
        <div className="grid gap-4 sm:grid-cols-2">
          {plans.map((p) => (
            <Card key={p.key} title={`${p.name}: ${formatMoney(p.price)} per maand`}>
              <ul className="mb-4 list-disc space-y-1 pl-5 text-sm">{p.features.map((f) => <li key={f}>{f}</li>)}</ul>
              {data.plan === p.key && data.has_subscription
                ? <Badge tone="green">Je huidige abonnement</Badge>
                : <Button disabled={busy || !data.is_owner || data.has_subscription} onClick={() => void checkout(p.key)}>Kies {p.name}</Button>}
            </Card>
          ))}
        </div>
      )}
      {data.has_subscription && data.is_owner && (
        <Button variant="secondary" disabled={busy} onClick={() => void cancel()}>Abonnement opzeggen</Button>
      )}

      {data.is_owner && (
        <Card title="Je gegevens" subtitle="Volgens de privacywet (AVG) kun je je gegevens altijd meenemen of laten wissen.">
          <div className="space-y-4 text-sm">
            <Button variant="secondary" disabled={busy} onClick={() => void exportData()}>Download al mijn gegevens</Button>
            {!data.is_platform && (
              <div className="space-y-2 border-t border-zinc-200 pt-4 dark:border-zinc-800">
                <p><b>Account verwijderen.</b> Typ de naam van je bedrijf (<b>{data.workspace_name}</b>) om te bevestigen.</p>
                <Input label="Naam van je bedrijf" value={confirmName} onChange={(e) => setConfirmName(e.target.value)} />
                <Button variant="danger" disabled={busy || confirmName !== data.workspace_name} onClick={() => void deleteAccount()}>
                  Verwijder mijn account en alle gegevens
                </Button>
              </div>
            )}
          </div>
        </Card>
      )}
    </div>
  );
}
