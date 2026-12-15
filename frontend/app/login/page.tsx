"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Crosshair } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Button, Input } from "@/components/ui";
import { api } from "@/lib/api";

export default function LoginPage() {
  const { status, error: backendError, refresh } = useAuth();
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const setup = status?.setup_required ?? false;

  useEffect(() => {
    if (status?.authenticated) router.replace("/");
  }, [status, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (setup && password !== confirm) {
      setError("The two passwords are not the same.");
      return;
    }
    setBusy(true);
    try {
      await api(setup ? "/api/auth/setup" : "/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <form onSubmit={submit} className="w-full max-w-sm space-y-4 rounded-xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="flex items-center gap-2">
          <Crosshair className="text-blue-600 dark:text-blue-400" aria-hidden />
          <h1 className="text-lg font-bold">Pokémon Sniper</h1>
        </div>
        {status === null && !backendError && <p className="text-sm text-zinc-500">Connecting…</p>}
        {backendError && <Alert>Cannot reach the backend. Is it running? ({backendError})</Alert>}
        {status && (
          <>
            <p className="text-sm text-zinc-500">
              {setup ? "Welcome! Create your account. This is a one-time step." : "Log in to continue."}
            </p>
            <Input label="Username" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required />
            <Input label="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)}
              autoComplete={setup ? "new-password" : "current-password"} minLength={setup ? 10 : undefined} required />
            {setup && (
              <>
                <Input label="Repeat password" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" required />
                <p className="text-xs text-zinc-500">At least 10 characters. Letters, numbers, dot, dash and underscore for the username.</p>
              </>
            )}
            {error && <Alert>{error}</Alert>}
            <Button type="submit" disabled={busy} className="w-full">
              {busy ? "Please wait…" : setup ? "Create account" : "Log in"}
            </Button>
          </>
        )}
      </form>
    </div>
  );
}
