"use client";

import { useEffect, useState } from "react";
import { Alert, Button, Card, Input } from "@/components/ui";
import { setTheme, useTheme } from "@/components/ThemeToggle";
import { api } from "@/lib/api";

type Settings = { currency: string; country: string; timezone: string; theme: "dark" | "light" };

export default function SettingsPage() {
  const theme = useTheme();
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

      <Card title="Demo data" subtitle="Fictional example data so you can explore the dashboard. Always labelled DEMO; never mixed into real calculations.">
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
      </Card>
    </div>
  );
}
