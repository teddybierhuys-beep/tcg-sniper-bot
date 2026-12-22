"use client";

import { useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Button, Input } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";

type Account = { business_name: string; email: string | null; username: string };

/** Correct the business name and e-mail address (the owner only). */
export function AccountDetails({ onSaved }: { onSaved: () => Promise<void> }) {
  const { data, error } = useApi<Account>("/api/account");
  if (error) return <Alert>{error}</Alert>;
  if (!data) return <p className="text-sm text-zinc-500">Laden…</p>;
  return <Form account={data} onSaved={onSaved} />;
}

function Form({ account, onSaved }: { account: Account; onSaved: () => Promise<void> }) {
  const { refresh } = useAuth();
  const [saved, setSaved] = useState(account);
  const [name, setName] = useState(account.business_name);
  const [email, setEmail] = useState(account.email ?? "");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);
  const changed = name.trim() !== saved.business_name || email.trim().toLowerCase() !== (saved.email ?? "");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const r = await api<Account>("/api/account", {
        method: "PUT", body: JSON.stringify({ business_name: name, email: email.trim() || null, password }),
      });
      setSaved(r);
      setName(r.business_name);
      setEmail(r.email ?? "");
      setPassword("");
      setMsg({ kind: "success", text: r.email ? `Opgeslagen. Je kunt inloggen met ${r.email}.` : "Opgeslagen." });
      await Promise.all([refresh(), onSaved()]);
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof Error ? err.message : "Er ging iets mis" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <p><b>Je gegevens aanpassen.</b></p>
      <Input label="Bedrijfsnaam" value={name} onChange={(e) => setName(e.target.value)} required minLength={2} maxLength={120} autoComplete="organization" />
      <Input label="E-mailadres" type="email" value={email} onChange={(e) => setEmail(e.target.value)} required={Boolean(saved.email)}
        maxLength={254} autoComplete="email" />
      {changed && <Input label="Je wachtwoord, om te bevestigen" type="password" value={password} onChange={(e) => setPassword(e.target.value)}
        required autoComplete="current-password" />}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      <Button type="submit" disabled={busy || !changed || !password}>{busy ? "Opslaan…" : "Opslaan"}</Button>
    </form>
  );
}
