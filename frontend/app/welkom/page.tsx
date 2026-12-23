"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Crosshair } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Button, Input } from "@/components/ui";
import { api } from "@/lib/api";
import { TwoStepCodeForm } from "@/components/security/TwoStepCodeForm";

/** One-time link page: the person chooses their own password. The code sits after the # in the
 *  link, so it never ends up in server logs. */
export default function WelcomePage() {
  const { refresh } = useAuth();
  const router = useRouter();
  const [code, setCode] = useState<string | null>(null);
  const [info, setInfo] = useState<{ username: string; new_account: boolean } | null>(null);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [ticket, setTicket] = useState<string | null>(null);   // new password saved; 2-step code still needed

  useEffect(() => {
    document.title = "Welkom bij LootTracker";
    const c = window.location.hash.replace(/^#/, "");
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read the code from the link once
    setCode(c);
    if (!c) {
      setError("Deze link is niet compleet. Vraag de eigenaar om een nieuwe link.");
      return;
    }
    api<{ username: string; new_account: boolean }>(`/api/auth/link/${encodeURIComponent(c)}`)
      .then(setInfo)
      .catch((e) => setError(e instanceof Error ? e.message : "Deze link werkt niet."));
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
      const r = await api<{ two_step_required?: boolean; ticket?: string }>("/api/auth/link",
        { method: "POST", body: JSON.stringify({ token: code, new_password: password }) });
      history.replaceState(null, "", "/welkom");  // the code is used up; drop it from the address bar
      if (r.two_step_required && r.ticket) {   // two-step verification is on: the code is still needed
        setTicket(r.ticket);
        return;
      }
      await refresh();
      router.replace("/");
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
          <h1 className="text-lg font-bold">Wachtwoord opgeslagen</h1>
          <TwoStepCodeForm ticket={ticket} onDone={async () => { await refresh(); router.replace("/"); }}
            onCancel={() => router.replace("/login")} />
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="flex items-center gap-2">
          <Crosshair className="text-blue-600 dark:text-blue-400" aria-hidden />
          <h1 className="text-lg font-bold">{info?.new_account === false ? "Nieuw wachtwoord" : "Welkom"}</h1>
        </div>
        {!info && !error && <p className="text-sm text-zinc-500">Even laden…</p>}
        {info && (
          <>
            <p className="text-sm text-zinc-600 dark:text-zinc-400">
              Hoi <b>{info.username}</b>! Kies hieronder je eigen wachtwoord. Alleen jij kent het.
              Daarna log je voortaan in met de naam <b>{info.username}</b> en dit wachtwoord.
            </p>
            <input type="text" name="username" autoComplete="username" value={info.username} readOnly hidden />
            <Input label="Wachtwoord (minstens 10 tekens)" type="password" value={password} onChange={(e) => setPassword(e.target.value)}
              autoComplete="new-password" minLength={10} required />
            <Input label="Herhaal wachtwoord" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)}
              autoComplete="new-password" minLength={10} required />
            <Button type="submit" disabled={busy} className="w-full">{busy ? "Even wachten…" : "Opslaan en inloggen"}</Button>
          </>
        )}
        {error && <Alert>{error}</Alert>}
      </form>
    </div>
  );
}
