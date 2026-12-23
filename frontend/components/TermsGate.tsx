"use client";

import Link from "next/link";
import { useState } from "react";
import { FileText } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Button, Checkbox } from "@/components/ui";
import { api } from "@/lib/api";

const LINK = "text-blue-600 hover:underline dark:text-blue-400";

/** Links to the three legal texts, opened in a new tab so nothing typed gets lost. */
export function LegalLinks() {
  return (
    <>
      <Link href="/voorwaarden" target="_blank" className={LINK}>Gebruiksvoorwaarden</Link> ·{" "}
      <Link href="/privacy" target="_blank" className={LINK}>Privacyverklaring</Link> ·{" "}
      <Link href="/verwerkersovereenkomst" target="_blank" className={LINK}>Verwerkersovereenkomst</Link>
    </>
  );
}

/** Shown instead of the app until this person agrees to the current terms: a new team member after
 *  the first login, and everyone again when the terms change. The server refuses everything else. */
export function TermsGate() {
  const { status, refresh, logout } = useAuth();
  const [agreed, setAgreed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api("/api/auth/accept-terms", {
        method: "POST", body: JSON.stringify({ version: status?.terms_version, accept: agreed }),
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
      <form onSubmit={submit} className="w-full max-w-md space-y-4 rounded-xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="flex items-center gap-2">
          <FileText className="text-blue-600 dark:text-blue-400" aria-hidden />
          <h1 className="text-lg font-bold">Gebruiksvoorwaarden</h1>
        </div>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          Lees de voorwaarden en ga akkoord om LootTracker te gebruiken. Dit vragen we één keer, en opnieuw als er een nieuwe versie is.
        </p>
        <div className="rounded-md bg-zinc-50 p-3 text-sm dark:bg-zinc-950">
          <p className="font-medium">Het belangrijkste</p>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-zinc-600 dark:text-zinc-400">
            <li>De app geeft informatie, geen advies. Prijzen, voorraad en winst kunnen afwijken.</li>
            <li>Je gebruikt de app op eigen verantwoordelijkheid. Jij beslist wat je koopt en verkoopt, en draagt daarvan het risico.</li>
            <li>Onze aansprakelijkheid is beperkt. Lees artikel 7.</li>
          </ul>
        </div>
        <p className="text-sm"><LegalLinks /></p>
        <Checkbox checked={agreed} onChange={(e) => setAgreed(e.target.checked)}
          label={status?.is_owner
            ? `Ik ga namens ${status.workspace_name ?? "mijn bedrijf"} akkoord met de gebruiksvoorwaarden en de verwerkersovereenkomst, en heb de privacyverklaring gelezen.`
            : "Ik ga akkoord met de gebruiksvoorwaarden en heb de privacyverklaring gelezen."} />
        {error && <Alert>{error}</Alert>}
        <Button type="submit" disabled={busy || !agreed} className="w-full">{busy ? "Even wachten…" : "Akkoord en verder"}</Button>
        <p className="flex justify-between text-xs text-zinc-500">
          <button type="button" className="hover:underline" onClick={() => void logout()}>Uitloggen</button>
          {status?.is_owner && <Link href="/abonnement" className="hover:underline">Niet akkoord? Opzeggen of gegevens downloaden</Link>}
        </p>
      </form>
    </div>
  );
}
