"use client";

import { TelegramCard } from "@/components/intel/TelegramCard";
import { TwoStepCard } from "@/components/security/TwoStepCard";

import { useEffect, useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Button, Card, Input } from "@/components/ui";
import { setTheme, useTheme } from "@/components/ThemeToggle";
import { api, centsToEuros, eurosToCents } from "@/lib/api";
import type { AppSettings } from "@/lib/types";

type Settings = AppSettings;

export default function SettingsPage() {
  const theme = useTheme();
  const admin = Boolean(useAuth().status?.is_platform_admin);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);
  const [pw, setPw] = useState({ current: "", next: "" });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Settings>("/api/settings").then(setSettings).catch((e) => setMsg({ kind: "error", text: e.message }));
  }, []);

  async function run(action: () => Promise<string>) {
    setBusy(true);
    setMsg(null);
    try {
      setMsg({ kind: "success", text: await action() });
    } catch (e) {
      setMsg({ kind: "error", text: e instanceof Error ? e.message : "Something went wrong" });
    } finally {
      setBusy(false);
    }
  }

  async function changeTheme(next: "dark" | "light") {
    setTheme(next);
    await run(async () => {
      setSettings(await api<Settings>("/api/settings", { method: "PUT", body: JSON.stringify({ theme: next }) }));
      return `Theme set to ${next}.`;
    });
  }

  return (
    <div className="max-w-2xl space-y-6">
      <h1 className="text-xl font-semibold">Settings</h1>
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}

      <Card title="General">
        {settings ? (
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            <dt className="text-zinc-500">Currency</dt><dd>{settings.currency}</dd>
            <dt className="text-zinc-500">Country</dt><dd>{settings.country}</dd>
            <dt className="text-zinc-500">Time zone</dt><dd>{settings.timezone}</dd>
          </dl>
        ) : <p className="text-sm text-zinc-500">Loading…</p>}
        <div className="mt-4 flex gap-2">
          <Button variant={theme === "dark" ? "primary" : "secondary"} onClick={() => void changeTheme("dark")}>Dark theme</Button>
          <Button variant={theme === "light" ? "primary" : "secondary"} onClick={() => void changeTheme("light")}>Light theme</Button>
        </div>
      </Card>

      {settings && <ProfitDefaults settings={settings} onSaved={(s) => { setSettings(s); setMsg({ kind: "success", text: "Profit assumptions saved." }); }}
        onError={(t) => setMsg({ kind: "error", text: t })} />}

      <Card title="Change password" subtitle="You will stay logged in here; other devices are logged out.">
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            void run(async () => {
              await api("/api/auth/change-password", {
                method: "POST",
                body: JSON.stringify({ current_password: pw.current, new_password: pw.next }),
              });
              setPw({ current: "", next: "" });
              return "Password changed.";
            });
          }}
        >
          <Input label="Current password" type="password" autoComplete="current-password" value={pw.current}
            onChange={(e) => setPw({ ...pw, current: e.target.value })} required />
          <Input label="New password (min. 10 characters)" type="password" autoComplete="new-password" minLength={10}
            value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} required />
          <Button type="submit" disabled={busy}>Change password</Button>
        </form>
      </Card>

      <TwoStepCard />

      <TelegramCard />

      {admin && <Card title="Demo data" subtitle="Fictional example data so you can explore the dashboard. Always labelled DEMO; never mixed into real calculations.">
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" disabled={busy}
            onClick={() => void run(async () => { await api("/api/demo/seed", { method: "POST" }); return "Demo data loaded. Open Overview to see it."; })}>
            Load demo data
          </Button>
          <Button variant="danger" disabled={busy}
            onClick={() => void run(async () => {
              const r = await api<{ removed_rows: number }>("/api/demo", { method: "DELETE" });
              return `Removed ${r.removed_rows} demo rows. Your real data was not touched.`;
            })}>
            Remove all demo data
          </Button>
        </div>
      </Card>}
    </div>
  );
}

function ProfitDefaults({ settings, onSaved, onError }: { settings: AppSettings; onSaved: (s: AppSettings) => void; onError: (t: string) => void }) {
  const [f, setF] = useState({
    fee: String(settings.marketplace_fee_pct), payPct: String(settings.payment_fee_pct), payFixed: centsToEuros(settings.payment_fee_fixed_cents),
    ship: centsToEuros(settings.outbound_shipping_cents), pack: centsToEuros(settings.packaging_cents), other: centsToEuros(settings.other_costs_cents),
    tax: String(settings.tax_pct), minProfit: centsToEuros(settings.min_profit_cents), minMargin: String(settings.min_margin_pct), minRoi: String(settings.min_roi_pct),
  });
  const num = (s: string) => Number(s.replace(",", "."));
  const field = (k: keyof typeof f, label: string) => <Input label={label} value={f[k]} inputMode="decimal" onChange={(e) => setF({ ...f, [k]: e.target.value })} />;
  return (
    <Card title="Profit assumptions & opportunity thresholds" subtitle="Used by the Opportunity Scanner and as defaults in the Profit Calculator. These are your assumptions, not facts: check the fees of the platform you sell on.">
      <form className="space-y-3" onSubmit={async (e) => {
        e.preventDefault();
        const cents = [f.payFixed, f.ship, f.pack, f.other, f.minProfit].map((v) => eurosToCents(v) ?? 0);
        const nums = [f.fee, f.payPct, f.tax, f.minMargin, f.minRoi].map(num);
        if (cents.some(Number.isNaN) || nums.some(Number.isNaN)) return onError("Use numbers like 5 or 4,95");
        try {
          onSaved(await api<AppSettings>("/api/settings", { method: "PUT", body: JSON.stringify({
            marketplace_fee_pct: nums[0], payment_fee_pct: nums[1], tax_pct: nums[2], min_margin_pct: nums[3], min_roi_pct: nums[4],
            payment_fee_fixed_cents: cents[0], outbound_shipping_cents: cents[1], packaging_cents: cents[2], other_costs_cents: cents[3], min_profit_cents: cents[4] }) }));
        } catch (err) { onError(err instanceof Error ? err.message : "Could not save"); }
      }}>
        <div className="grid gap-2 sm:grid-cols-3">
          {field("fee", "Marketplace fee %")}{field("payPct", "Payment fee %")}{field("payFixed", "Payment fee € / sale")}
          {field("ship", "Shipping to buyer €")}{field("pack", "Packaging €")}{field("other", "Other costs €")}
          {field("tax", "Tax % of profit (assumption)")}
        </div>
        <div className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Minimum requirements for a good opportunity</div>
        <div className="grid gap-2 sm:grid-cols-3">
          {field("minProfit", "Min. net profit € / unit")}{field("minMargin", "Min. margin %")}{field("minRoi", "Min. ROI %")}
        </div>
        <Button type="submit">Save assumptions</Button>
      </form>
    </Card>
  );
}
