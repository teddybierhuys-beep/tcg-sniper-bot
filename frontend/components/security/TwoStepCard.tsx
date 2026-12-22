"use client";

import QRCode from "qrcode";
import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Button, Card, Input } from "@/components/ui";
import { api } from "@/lib/api";

type Status = { enabled: boolean; recovery_codes_left: number };
type Step = "idle" | "password" | "scan" | "codes" | "disable" | "renew";

/** Settings card: switch two-step verification (authenticator app) on or off. */
export function TwoStepCard() {
  const { refresh } = useAuth();
  const [st, setSt] = useState<Status | null>(null);
  const [step, setStep] = useState<Step>("idle");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [setup, setSetup] = useState<{ secret: string; uri: string; qr: string } | null>(null);
  const [codes, setCodes] = useState<string[]>([]);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { api<Status>("/api/auth/two-step").then(setSt).catch(() => setSt(null)); }, []);

  function reset(next: Step = "idle") {
    setStep(next); setPassword(""); setCode(""); setError(null);
  }

  async function run(fn: () => Promise<void>) {
    setBusy(true); setError(null);
    try { await fn(); } catch (e) { setError(e instanceof Error ? e.message : "Er ging iets mis"); } finally { setBusy(false); }
  }

  const begin = () => run(async () => {
    const r = await api<{ secret: string; uri: string }>("/api/auth/two-step/setup", { method: "POST", body: JSON.stringify({ password }) });
    setSetup({ ...r, qr: await QRCode.toDataURL(r.uri, { margin: 1, width: 200 }) });
    reset("scan");
  });

  const confirm = () => run(async () => {
    const r = await api<{ recovery_codes: string[] }>("/api/auth/two-step/enable", { method: "POST", body: JSON.stringify({ code }) });
    setCodes(r.recovery_codes); setSaved(false); setSetup(null);
    setSt({ enabled: true, recovery_codes_left: r.recovery_codes.length });
    reset("codes");
    await refresh();
  });

  const disable = () => run(async () => {
    await api("/api/auth/two-step/disable", { method: "POST", body: JSON.stringify({ password, code }) });
    setSt({ enabled: false, recovery_codes_left: 0 });
    reset();
    await refresh();
  });

  const renew = () => run(async () => {
    const r = await api<{ recovery_codes: string[] }>("/api/auth/two-step/recovery-codes", { method: "POST", body: JSON.stringify({ password, code }) });
    setCodes(r.recovery_codes); setSaved(false);
    setSt({ enabled: true, recovery_codes_left: r.recovery_codes.length });
    reset("codes");
  });

  function download() {
    const text = `LootTracker herstelcodes (elke code werkt één keer)\n\n${codes.join("\n")}\n`;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    a.download = "loottracker-herstelcodes.txt";
    a.click();
    URL.revokeObjectURL(a.href);
    setSaved(true);
  }

  const pwField = <Input label="Je wachtwoord" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />;
  const codeField = <Input label="Code uit de app (of een herstelcode)" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="one-time-code" />;

  return (
    <Card title="Tweestapsverificatie"
      subtitle="Na je wachtwoord vraagt LootTracker ook een code uit een app op je telefoon. Iemand die je wachtwoord weet, komt er dan nog steeds niet in.">
      <div className="space-y-3 text-sm">
        {st === null && <p className="text-zinc-500">Laden…</p>}

        {st && step === "idle" && (
          st.enabled ? (
            <>
              <p className="flex items-center gap-2 font-medium text-green-700 dark:text-green-400"><ShieldCheck size={16} aria-hidden /> Staat aan</p>
              <p className="text-zinc-500">Nog {st.recovery_codes_left} ongebruikte herstelcodes.</p>
              <div className="flex flex-wrap gap-2">
                <Button variant="secondary" onClick={() => reset("renew")}>Nieuwe herstelcodes</Button>
                <Button variant="danger" onClick={() => reset("disable")}>Uitzetten</Button>
              </div>
            </>
          ) : (
            <>
              <p className="text-zinc-600 dark:text-zinc-400">Staat uit. Je hebt een gratis app nodig, zoals Google Authenticator, Microsoft Authenticator of 1Password.</p>
              <Button onClick={() => reset("password")}>Tweestapsverificatie aanzetten</Button>
            </>
          )
        )}

        {step === "password" && (
          <>
            <p>Vul eerst je wachtwoord in.</p>
            {pwField}
            <div className="flex gap-2"><Button disabled={busy || !password} onClick={() => void begin()}>Verder</Button><Button variant="secondary" onClick={() => reset()}>Annuleren</Button></div>
          </>
        )}

        {step === "scan" && setup && (
          <>
            <p><b>1.</b> Open je authenticator-app, kies <b>Code toevoegen</b> en scan deze QR-code.</p>
            {/* eslint-disable-next-line @next/next/no-img-element -- generated data URL */}
            <img src={setup.qr} alt="QR-code voor je authenticator-app" width={200} height={200} className="rounded bg-white p-2" />
            <p className="text-zinc-500">
              Op je telefoon? <a href={setup.uri} className="text-blue-600 hover:underline dark:text-blue-400">Tik hier</a> om de app te openen, of typ deze sleutel over:{" "}
              <code className="break-all">{setup.secret.replace(/(.{4})/g, "$1 ").trim()}</code>
            </p>
            <p><b>2.</b> Vul de code van 6 cijfers in die de app nu laat zien.</p>
            <Input label="Code" value={code} onChange={(e) => setCode(e.target.value)} inputMode="numeric" autoComplete="one-time-code" />
            <div className="flex gap-2"><Button disabled={busy || code.trim().length < 6} onClick={() => void confirm()}>Aanzetten</Button><Button variant="secondary" onClick={() => reset()}>Annuleren</Button></div>
          </>
        )}

        {step === "codes" && (
          <>
            <Alert kind="info">
              Bewaar deze herstelcodes op een veilige plek, bijvoorbeeld uitgeprint of in je wachtwoordmanager. Ben je je telefoon
              kwijt, dan log je met één van deze codes in. Elke code werkt één keer. Je ziet ze maar één keer.
            </Alert>
            <ul className="grid grid-cols-2 gap-1 font-mono">{codes.map((c) => <li key={c}>{c}</li>)}</ul>
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" onClick={download}>Download als bestand</Button>
              <Button variant="secondary" onClick={() => void navigator.clipboard.writeText(codes.join("\n")).then(() => setSaved(true), () => setError("Kopiëren lukt niet in deze browser. Gebruik Download."))}>Kopieer</Button>
              <Button disabled={!saved} onClick={() => { setCodes([]); reset(); }}>Ik heb ze bewaard</Button>
            </div>
          </>
        )}

        {(step === "disable" || step === "renew") && (
          <>
            <p>{step === "disable" ? "Weet je het zeker? Vul je wachtwoord en een code in om tweestapsverificatie uit te zetten." : "Je oude herstelcodes werken daarna niet meer."}</p>
            {pwField}
            {codeField}
            <div className="flex gap-2">
              <Button variant={step === "disable" ? "danger" : "primary"} disabled={busy || !password || code.trim().length < 6}
                onClick={() => void (step === "disable" ? disable() : renew())}>
                {step === "disable" ? "Uitzetten" : "Maak nieuwe codes"}
              </Button>
              <Button variant="secondary" onClick={() => reset()}>Annuleren</Button>
            </div>
          </>
        )}

        {error && <Alert>{error}</Alert>}
      </div>
    </Card>
  );
}
