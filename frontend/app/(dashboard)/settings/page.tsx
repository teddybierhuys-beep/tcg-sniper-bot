"use client";

import { TelegramCard } from "@/components/intel/TelegramCard";
import { TwoStepCard } from "@/components/security/TwoStepCard";

import { useEffect, useState, useCallback } from "react";
import { useAuth } from "@/components/AuthProvider";
import { Button, Card, Input, Loading, PageHeader, LoadError } from "@/components/ui";
import { savedTheme, setTheme, type ThemeChoice } from "@/components/ThemeToggle";
import { api, centsToEuros, eurosToCents, parsePct, pctToInput } from "@/lib/api";
import type { AppSettings } from "@/lib/types";
import { confirmAction, toast } from "@/lib/feedback";
import { SectionLinks } from "@/components/List";

type Settings = AppSettings;

export default function SettingsPage() {
  const admin = Boolean(useAuth().status?.is_platform_admin);
  const [settings, setSettings] = useState<Settings | null>(null);
  // The page is long, so results show at the bottom of the screen instead of at the top of the page.
  const setMsg = (m: { kind: "error" | "success"; text: string } | null) => { if (m) toast(m.text, m.kind); };
  const [error, setError] = useState<string | null>(null);
  const [pw, setPw] = useState({ current: "", next: "", again: "" });
  const [choice, setChoice] = useState<ThemeChoice>("dark");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => api<Settings>("/api/settings").then((v) => { setSettings(v); setError(null); }).catch((e) => setError(e.message)), []);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reads browser storage once
    setChoice(savedTheme());
    void load();
  }, [load]);

  async function run(action: () => Promise<string>) {
    setBusy(true);
    setMsg(null);
    try {
      setMsg({ kind: "success", text: await action() });
    } catch (e) {
      setMsg({ kind: "error", text: e instanceof Error ? e.message : "Er ging iets mis" });
    } finally {
      setBusy(false);
    }
  }

  function changeTheme(next: ThemeChoice) {
    setTheme(next);
    setChoice(next);
  }

  return (
    <div className="max-w-2xl space-y-6">
      <PageHeader title="Instellingen" description="Uiterlijk, kosten, wachtwoord en meldingen." />
      <SectionLinks items={[["algemeen", "Uiterlijk"], ["kosten", "Kosten"], ["wachtwoord", "Wachtwoord"], ["tweestap", "Extra beveiliging"], ["telegram", "Telegram"], ...(admin ? [["voorbeeld", "Voorbeeldgegevens"] as [string, string]] : [])]} />

      <Card id="algemeen" title="Algemeen">
        {settings ? (
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            <dt className="text-zinc-500">Valuta</dt><dd>{settings.currency === "EUR" ? "Euro (€)" : settings.currency}</dd>
            <dt className="text-zinc-500">Land</dt><dd>{settings.country === "NL" ? "Nederland" : settings.country}</dd>
            <dt className="text-zinc-500">Tijdzone</dt><dd>{settings.timezone}</dd>
          </dl>
        ) : error ? <LoadError text={error} retry={load} /> : <Loading rows={1} />}
        <div className="mt-4 flex flex-wrap gap-2">
          {([["dark", "Donker"], ["light", "Licht"], ["system", "Zoals mijn apparaat"]] as const).map(([k, label]) => (
            <Button key={k} variant={choice === k ? "primary" : "secondary"} aria-pressed={choice === k} onClick={() => changeTheme(k)}>{label}</Button>
          ))}
        </div>
      </Card>

      {settings && <ProfitDefaults settings={settings} onSaved={(s) => { setSettings(s); setMsg({ kind: "success", text: "Kosten en winsteisen opgeslagen." }); }}
        onError={(t) => setMsg({ kind: "error", text: t })} />}

      <Card id="wachtwoord" title="Wachtwoord wijzigen" subtitle="Je blijft hier ingelogd. Op andere apparaten moet je opnieuw inloggen.">
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (pw.next !== pw.again) { setMsg({ kind: "error", text: "De twee nieuwe wachtwoorden zijn niet hetzelfde." }); return; }
            void run(async () => {
              await api("/api/auth/change-password", {
                method: "POST",
                body: JSON.stringify({ current_password: pw.current, new_password: pw.next }),
              });
              setPw({ current: "", next: "", again: "" });
              return "Wachtwoord gewijzigd.";
            });
          }}
        >
          <Input label="Huidig wachtwoord" type="password" autoComplete="current-password" value={pw.current}
            onChange={(e) => setPw({ ...pw, current: e.target.value })} required />
          <Input label="Nieuw wachtwoord (minstens 10 tekens)" type="password" autoComplete="new-password" minLength={10}
            value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} required />
          <Input label="Nieuw wachtwoord nog een keer" type="password" autoComplete="new-password"
            value={pw.again} onChange={(e) => setPw({ ...pw, again: e.target.value })} required />
          <Button type="submit" disabled={busy}>Wachtwoord wijzigen</Button>
        </form>
      </Card>

      <div id="tweestap" className="scroll-mt-20"><TwoStepCard /></div>

      <div id="telegram" className="scroll-mt-20"><TelegramCard /></div>

      {admin && <Card id="voorbeeld" title="Voorbeeldgegevens" subtitle="Verzonnen gegevens om de app te leren kennen. Er staat altijd “voorbeeld” bij en ze tellen niet mee in je echte cijfers.">
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" disabled={busy}
            onClick={() => void run(async () => { await api("/api/demo/seed", { method: "POST" }); return "Voorbeeldgegevens geladen. Kijk bij Overzicht."; })}>
            Voorbeeldgegevens laden
          </Button>
          <Button variant="danger" disabled={busy}
            onClick={() => void run(async () => {
              if (!(await confirmAction("Alle voorbeeldgegevens verwijderen? Je echte gegevens blijven staan."))) return "Niets veranderd.";
              const r = await api<{ removed_rows: number }>("/api/demo", { method: "DELETE" });
              return `${r.removed_rows} voorbeeldregels verwijderd. Je echte gegevens zijn niet veranderd.`;
            })}>
            Voorbeeldgegevens verwijderen
          </Button>
        </div>
      </Card>}
    </div>
  );
}

function ProfitDefaults({ settings, onSaved, onError }: { settings: AppSettings; onSaved: (s: AppSettings) => void; onError: (t: string) => void }) {
  const [f, setF] = useState({
    fee: pctToInput(settings.marketplace_fee_pct), payPct: pctToInput(settings.payment_fee_pct), payFixed: centsToEuros(settings.payment_fee_fixed_cents),
    ship: centsToEuros(settings.outbound_shipping_cents), pack: centsToEuros(settings.packaging_cents), other: centsToEuros(settings.other_costs_cents),
    tax: pctToInput(settings.tax_pct), minProfit: centsToEuros(settings.min_profit_cents), minMargin: pctToInput(settings.min_margin_pct), minRoi: pctToInput(settings.min_roi_pct),
  });
  const [saved, setSaved] = useState(f);
  const changed = JSON.stringify(saved) !== JSON.stringify(f);
  const field = (k: keyof typeof f, label: string) => <Input label={label} value={f[k]} inputMode="decimal" onChange={(e) => setF({ ...f, [k]: e.target.value })} />;
  return (
    <Card id="kosten" title="Kosten en winsteisen" subtitle="De Kansenscanner en de Winstrekenaar rekenen hiermee. Controleer de kosten van het platform waarop je verkoopt.">
      <form className="space-y-3" onSubmit={async (e) => {
        e.preventDefault();
        const cents = [f.payFixed, f.ship, f.pack, f.other, f.minProfit].map((v) => eurosToCents(v) ?? 0);
        const nums = [f.fee, f.payPct, f.tax, f.minMargin, f.minRoi].map(parsePct);
        if (cents.some(Number.isNaN) || nums.some(Number.isNaN)) return onError("Vul getallen in zoals 5 of 4,95");
        try {
          onSaved(await api<AppSettings>("/api/settings", { method: "PUT", body: JSON.stringify({
            marketplace_fee_pct: nums[0], payment_fee_pct: nums[1], tax_pct: nums[2], min_margin_pct: nums[3], min_roi_pct: nums[4],
            payment_fee_fixed_cents: cents[0], outbound_shipping_cents: cents[1], packaging_cents: cents[2], other_costs_cents: cents[3], min_profit_cents: cents[4] }) }));
          setSaved(f);
        } catch (err) { onError(err instanceof Error ? err.message : "Opslaan is niet gelukt"); }
      }}>
        <div className="grid grid-cols-2 items-end gap-2 sm:grid-cols-3">
          {field("fee", "Commissie %")}{field("payPct", "Betaalkosten %")}{field("payFixed", "Betaalkosten per verkoop €")}
          {field("ship", "Verzending naar koper €")}{field("pack", "Verpakking €")}{field("other", "Overige kosten €")}
          {field("tax", "Belasting % van winst (schatting)")}
        </div>
        <div className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Wanneer is iets een goede kans?</div>
        <div className="grid grid-cols-2 items-end gap-2 sm:grid-cols-3">
          {field("minProfit", "Min. winst per stuk €")}{field("minMargin", "Min. marge %")}{field("minRoi", "Min. rendement %")}
        </div>
        <Button type="submit" disabled={!changed}>{changed ? "Opslaan" : "Opgeslagen"}</Button>
      </form>
    </Card>
  );
}
