"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Crosshair } from "lucide-react";
import { EXPIRED_KEY, useAuth } from "@/components/AuthProvider";
import { Alert, Button, Input } from "@/components/ui";
import { api } from "@/lib/api";
import { TwoStepCodeForm } from "@/components/security/TwoStepCodeForm";

export default function LoginPage() {
  const { status, error: backendError, refresh } = useAuth();
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [ticket, setTicket] = useState<string | null>(null);   // password OK, waiting for the 2-step code
  const setup = status?.setup_required ?? false;

  const [ended, setEnded] = useState(false);

  useEffect(() => {
    if (!status?.authenticated) return;
    try { sessionStorage.removeItem(EXPIRED_KEY); } catch { /* private mode */ }
    // Only a page of this app ("/stock"), never another website ("//evil.example").
    const next = new URLSearchParams(window.location.search).get("next") ?? "";
    router.replace(/^\/[a-z]/i.test(next) ? next : "/");
  }, [status, router]);

  useEffect(() => {
    document.title = "Inloggen · LootTracker";
    try {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- reads browser storage once
      setEnded(sessionStorage.getItem(EXPIRED_KEY) === "1");
    } catch { /* private mode */ }
  }, []);

  useEffect(() => {   // the server may still be waking up: keep trying
    if (!backendError) return;
    const t = setInterval(() => void refresh(), 8000);
    return () => clearInterval(t);
  }, [backendError, refresh]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (setup && password !== confirm) {
      setError("De twee wachtwoorden zijn niet hetzelfde.");
      return;
    }
    setBusy(true);
    try {
      const r = await api<{ two_step_required?: boolean; ticket?: string }>(setup ? "/api/auth/setup" : "/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      if (r.two_step_required && r.ticket) {
        setTicket(r.ticket);
        setPassword("");
        return;
      }
      setPassword("");
      setConfirm("");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Er ging iets mis");
    } finally {
      setBusy(false);
    }
  }

  if (ticket) {
    return (
      <div className="flex min-h-screen items-center justify-center p-4">
        <div className="w-full max-w-sm space-y-4 rounded-xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
          <div className="flex items-center gap-2">
            <Crosshair className="text-blue-600 dark:text-blue-400" aria-hidden />
            <h1 className="text-lg font-bold">LootTracker</h1>
          </div>
          <TwoStepCodeForm ticket={ticket} onDone={async () => { await refresh(); setTicket(null); }} onCancel={() => setTicket(null)} />
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="flex items-center gap-2">
          <Crosshair className="text-blue-600 dark:text-blue-400" aria-hidden />
          <h1 className="text-lg font-bold">LootTracker</h1>
        </div>
        {status === null && !backendError && <p className="text-sm text-zinc-500">Verbinden…</p>}
        {backendError && <Alert kind="info">De app start op. Dat duurt hooguit een minuut; we proberen het vanzelf opnieuw. ({backendError})</Alert>}
        {status && (
          <>
            {ended && !setup && <Alert kind="info">Je was een tijd niet actief en bent uitgelogd. Log opnieuw in om verder te gaan waar je was.</Alert>}
            <p className="text-sm text-zinc-500">
              {setup ? "Welkom! Maak je account. Dit doe je maar één keer." : "Log in om verder te gaan."}
            </p>
            <Input label={setup ? "Gebruikersnaam" : "Gebruikersnaam of e-mailadres"} value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" autoCapitalize="none" spellCheck={false} autoFocus required />
            <Input label="Wachtwoord" type="password" value={password} onChange={(e) => setPassword(e.target.value)}
              autoComplete={setup ? "new-password" : "current-password"} minLength={setup ? 10 : undefined} required />
            {setup && (
              <>
                <Input label="Herhaal wachtwoord" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" required />
                <p className="text-xs text-zinc-500">Minstens 10 tekens. Gebruikersnaam: letters, cijfers, punt, streepje en liggend streepje.</p>
              </>
            )}
            {error && <Alert>{error}</Alert>}
            <Button type="submit" disabled={busy} className="w-full">
              {busy ? "Even wachten…" : setup ? "Account maken" : "Inloggen"}
            </Button>
            {!setup && <ForgotPassword />}
            {!setup && status.signup_enabled && (
              <p className="border-t border-zinc-200 pt-4 text-center text-sm dark:border-zinc-800">
                Nog geen account? <Link href="/aanmelden" className="text-blue-600 hover:underline dark:text-blue-400">Probeer het gratis</Link>
              </p>
            )}
          </>
        )}
        <p className="text-center text-xs text-zinc-500">
          <Link href="/help" className="hover:underline">Hoe werkt het?</Link>
          {" · "}<Link href="/help/en" className="hover:underline">How it works</Link>
          {" · "}<Link href="/help/de" className="hover:underline">So funktioniert&apos;s</Link>
        </p>
      </form>
    </div>
  );
}

/** Forgotten password. Accounts with an e-mail address get a link by e-mail; others ask their
 *  owner for a new link; the app owner can also use a recovery code set in the hosting dashboard
 *  (OWNER_RESET_CODE). */
function ForgotPassword() {
  const { refresh } = useAuth();
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [mailInfo, setMailInfo] = useState<string | null>(null);
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [code, setCode] = useState("");
  const [pw, setPw] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function show() {
    setOpen(true);
    try {
      setEnabled((await api<{ enabled: boolean }>("/api/auth/owner-reset")).enabled);
    } catch {
      setEnabled(false);
    }
  }

  async function sendMail() {
    setError(null);
    setBusy(true);
    try {
      const r = await api<{ email_enabled: boolean }>("/api/auth/forgot", { method: "POST", body: JSON.stringify({ email }) });
      setMailInfo(r.email_enabled
        ? "Als er een account bij dit e-mailadres hoort, staat er binnen een paar minuten een link in je mailbox. Kijk ook bij spam."
        : "E-mail versturen staat nog niet aan. Vraag de eigenaar van je account om een nieuwe inloglink.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Er ging iets mis");
    } finally {
      setBusy(false);
    }
  }

  async function reset() {
    setError(null);
    setBusy(true);
    try {
      await api("/api/auth/owner-reset", { method: "POST", body: JSON.stringify({ code, new_password: pw }) });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Er ging iets mis");
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return <button type="button" onClick={() => void show()} className="w-full text-center text-sm text-blue-600 hover:underline dark:text-blue-400">Wachtwoord vergeten?</button>;
  }
  return (
    <div className="space-y-3 border-t border-zinc-200 pt-4 text-sm dark:border-zinc-800">
      <p className="text-zinc-600 dark:text-zinc-400"><b>Account met e-mailadres?</b> Vul het in, dan sturen we een link om een nieuw wachtwoord te kiezen.</p>
      <Input label="E-mailadres" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" />
      <Button type="button" variant="secondary" disabled={busy || !email.includes("@")} onClick={() => void sendMail()} className="w-full">Stuur link</Button>
      {mailInfo && <Alert kind="success">{mailInfo}</Alert>}
      <p className="text-zinc-600 dark:text-zinc-400">
        <b>Geen eigenaar?</b> Vraag de eigenaar om een nieuwe inloglink (Team &amp; logins). Daarmee kies je zelf een nieuw wachtwoord.
      </p>
      {enabled === false && (
        <p className="text-zinc-600 dark:text-zinc-400">
          <b>Eigenaar?</b> Ga in Render naar deze app, kies <b>Environment</b> en voeg <code>OWNER_RESET_CODE</code> toe met een
          zelfbedachte code van minstens 16 tekens. Sla op, wacht tot de app opnieuw gestart is en kom hier terug.
        </p>
      )}
      {enabled && (
        <>
          <p className="text-zinc-600 dark:text-zinc-400"><b>Eigenaar:</b> vul de herstelcode in die je in Render hebt gezet, en kies een nieuw wachtwoord.</p>
          <Input label="Herstelcode" type="password" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" />
          <Input label="Nieuw wachtwoord (minstens 10 tekens)" type="password" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="new-password" minLength={10} />
          <Button type="button" disabled={busy || !code || pw.length < 10} onClick={() => void reset()} className="w-full">Wachtwoord opslaan</Button>
          <p className="text-xs text-zinc-500">Haal daarna <code>OWNER_RESET_CODE</code> weer weg in Render.</p>
          {error && <Alert>{error}</Alert>}
        </>
      )}
    </div>
  );
}
