"use client";

import { useState } from "react";
import { Alert, Button, Input } from "@/components/ui";
import { api } from "@/lib/api";

/** Second step of logging in: the 6-digit code from the authenticator app, or a recovery code. */
export function TwoStepCodeForm({ ticket, onDone, onCancel }: { ticket: string; onDone: () => Promise<void> | void; onCancel: () => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [recovery, setRecovery] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const r = await api<{ recovery_codes_left: number }>("/api/auth/login/two-step", {
        method: "POST", body: JSON.stringify({ ticket, code }),
      });
      if (recovery && r.recovery_codes_left <= 3) {
        alertLater(`Je hebt nog ${r.recovery_codes_left} herstelcodes. Maak nieuwe aan bij Instellingen.`);
      }
      await onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Er ging iets mis");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <p className="text-sm text-zinc-500">
        {recovery
          ? "Vul een van je herstelcodes in (bijvoorbeeld K7QF-9XWM-2PTA). Elke code werkt maar één keer."
          : "Open je authenticator-app en vul de code van 6 cijfers in die bij LootTracker staat."}
      </p>
      <Input label={recovery ? "Herstelcode" : "Code"} value={code} onChange={(e) => setCode(e.target.value)}
        autoComplete="one-time-code" inputMode={recovery ? "text" : "numeric"} autoFocus required />
      {error && <Alert>{error}</Alert>}
      <Button type="submit" disabled={busy || code.trim().length < 6} className="w-full">{busy ? "Even wachten…" : "Inloggen"}</Button>
      <div className="flex justify-between text-sm">
        <button type="button" onClick={() => { setRecovery(!recovery); setCode(""); setError(null); }} className="text-blue-600 hover:underline dark:text-blue-400">
          {recovery ? "Toch een code uit de app gebruiken" : "Telefoon kwijt? Gebruik een herstelcode"}
        </button>
        <button type="button" onClick={onCancel} className="text-zinc-500 hover:underline">Terug</button>
      </div>
    </form>
  );
}

// Shown on the next page (the login form unmounts right after a successful login).
function alertLater(text: string) {
  try { sessionStorage.setItem("lt-security-note", text); } catch { /* private mode */ }
}
