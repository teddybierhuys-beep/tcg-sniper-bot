"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Crosshair } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Button, Checkbox, Input } from "@/components/ui";
import { LegalLinks } from "@/components/TermsGate";
import { api } from "@/lib/api";

/** A new business creates its own account and starts a free trial. */
export default function SignupPage() {
  const { status, refresh } = useAuth();
  const router = useRouter();
  const [business, setBusiness] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [terms, setTerms] = useState(false);
  const [entrepreneur, setEntrepreneur] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [offer, setOffer] = useState<{ trial_days: number; offer_places_left: number } | null>(null);

  useEffect(() => {
    if (status?.authenticated) router.replace("/simple");
  }, [status, router]);

  useEffect(() => {
    document.title = "Gratis proberen · LootTracker";
    api<{ trial_days: number; offer_places_left: number }>("/api/auth/offer").then(setOffer).catch(() => undefined);
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (password !== confirm) {
      setError("De twee wachtwoorden zijn niet hetzelfde.");
      return;
    }
    setBusy(true);
    try {
      await api("/api/auth/signup", {
        method: "POST",
        body: JSON.stringify({ business_name: business, email, password, accept_terms: terms, business_use: entrepreneur }),
      });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Er ging iets mis");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="flex items-center gap-2">
          <Crosshair className="text-blue-600 dark:text-blue-400" aria-hidden />
          <h1 className="text-lg font-bold">Account maken</h1>
        </div>
        {status && !status.signup_enabled ? (
          <Alert kind="info">Aanmelden is op dit moment niet mogelijk. <Link href="/login" className="underline">Terug naar inloggen</Link></Alert>
        ) : (
          <>
            {offer && offer.offer_places_left > 0 ? (
              <Alert kind="success">
                Lanceringsactie: de eerste klanten gebruiken de app <b>{Math.round(offer.trial_days / 30)} maanden gratis</b>.
                Nog {offer.offer_places_left} {offer.offer_places_left === 1 ? "plek" : "plekken"} vrij. Je hoeft nu niets te betalen.
              </Alert>
            ) : (
              <p className="text-sm text-zinc-500">Probeer de app {offer?.trial_days ?? 14} dagen gratis. Je hoeft nu niets te betalen.</p>
            )}
            <Input label="Naam van je bedrijf" value={business} onChange={(e) => setBusiness(e.target.value)} required minLength={2} maxLength={120} />
            <Input label="E-mailadres" type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" required />
            <Input label="Wachtwoord (minstens 10 tekens)" type="password" value={password} onChange={(e) => setPassword(e.target.value)}
              autoComplete="new-password" minLength={10} required />
            <Input label="Herhaal wachtwoord" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" required />
            <Checkbox checked={entrepreneur} onChange={(e) => setEntrepreneur(e.target.checked)}
              label="Ik ben ondernemer en gebruik LootTracker voor mijn bedrijf." />
            <Checkbox checked={terms} onChange={(e) => setTerms(e.target.checked)}
              label="Ik ga akkoord met de gebruiksvoorwaarden en de verwerkersovereenkomst, en heb de privacyverklaring gelezen."
              hint="Je gebruikt de app op eigen verantwoordelijkheid. Onze aansprakelijkheid is beperkt (artikel 7)." />
            <p className="-mt-2 pl-6 text-xs"><LegalLinks /></p>
            {error && <Alert>{error}</Alert>}
            <Button type="submit" disabled={busy || !terms || !entrepreneur} className="w-full">{busy ? "Even wachten…" : "Start gratis"}</Button>
            <p className="text-center text-sm">Al een account? <Link href="/login" className="text-blue-600 hover:underline dark:text-blue-400">Inloggen</Link></p>
          </>
        )}
      </form>
    </div>
  );
}
