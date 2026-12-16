"use client";

import { useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Badge, Button, Card, Checkbox, Input, PageHeader, Table } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";

type Account = { id: number; username: string; is_owner: boolean; simple_mode: boolean; telegram_chat_id: string | null; is_me: boolean };

function useAction() {
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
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
  return { msg, busy, run };
}

function MyAccount({ me, onDone }: { me: Account; onDone: () => Promise<void> }) {
  const [chat, setChat] = useState(me.telegram_chat_id ?? "");
  const { msg, busy, run } = useAction();
  return (
    <Card title="Mijn account" subtitle={`Ingelogd als ${me.username}`}>
      <div className="space-y-5 text-sm">
        <Checkbox label="Simpele modus" hint="Alleen de startpagina, je voorraad en dit scherm in het menu."
          checked={me.simple_mode} disabled={busy}
          onChange={(e) => void run(async () => {
            await api("/api/me", { method: "PUT", body: JSON.stringify({ simple_mode: e.target.checked }) });
            await onDone();
            return e.target.checked ? "Simpele modus staat aan." : "Je ziet nu alle pagina's.";
          })} />

        <div>
          <h3 className="font-medium">Telegram-meldingen op je telefoon</h3>
          <ol className="mt-2 list-decimal space-y-1 pl-5 text-zinc-600 dark:text-zinc-400">
            <li>Installeer Telegram en open de bot van deze app (de naam staat bij de eigenaar van de app). Druk op <b>Start</b>.</li>
            <li>Zoek in Telegram naar <b>@userinfobot</b>, druk op Start. Die stuurt je <b>Id</b>, een getal.</li>
            <li>Vul dat getal hieronder in en druk op Opslaan en daarna op Test.</li>
          </ol>
          <div className="mt-3 flex flex-wrap items-end gap-2">
            <div className="w-56"><Input label="Telegram chat-id" inputMode="numeric" value={chat} onChange={(e) => setChat(e.target.value)} placeholder="123456789" /></div>
            <Button disabled={busy || !chat} onClick={() => void run(async () => {
              await api("/api/me", { method: "PUT", body: JSON.stringify({ telegram_chat_id: chat.trim() }) });
              await onDone();
              return "Opgeslagen. Druk op Test om te kijken of het werkt.";
            })}>Opslaan</Button>
            <Button variant="secondary" disabled={busy || !me.telegram_chat_id} onClick={() => void run(async () => {
              await api("/api/me/telegram/test", { method: "POST" });
              return "Testbericht verstuurd. Kijk in Telegram.";
            })}>Test</Button>
            {me.telegram_chat_id && <Button variant="danger" disabled={busy} onClick={() => void run(async () => {
              await api("/api/me", { method: "PUT", body: JSON.stringify({ clear_telegram: true }) });
              setChat("");
              await onDone();
              return "Telegram ontkoppeld.";
            })}>Ontkoppelen</Button>}
          </div>
        </div>
        {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      </div>
    </Card>
  );
}

function AddAccount({ onDone }: { onDone: () => Promise<void> }) {
  const [f, setF] = useState({ username: "", password: "", simple: true });
  const { msg, busy, run } = useAction();
  return (
    <Card title="Login toevoegen" subtitle="Bijvoorbeeld voor je broer. Jullie zien dezelfde producten, voorraad en meldingen.">
      <form className="space-y-3" onSubmit={(e) => {
        e.preventDefault();
        void run(async () => {
          await api("/api/team/users", { method: "POST", body: JSON.stringify({ username: f.username.trim(), password: f.password, simple_mode: f.simple }) });
          const name = f.username;
          setF({ username: "", password: "", simple: true });
          await onDone();
          return `Login "${name}" is gemaakt. Geef de gebruikersnaam en het wachtwoord door; het adres is hetzelfde als dat van jou.`;
        });
      }}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Input label="Gebruikersnaam (letters, cijfers, - _ .)" value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} required minLength={3} />
          <Input label="Wachtwoord (minstens 10 tekens)" type="password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} required minLength={10} autoComplete="new-password" />
        </div>
        <Checkbox label="Start in simpele modus" checked={f.simple} onChange={(e) => setF({ ...f, simple: e.target.checked })} />
        <Button disabled={busy}>Login maken</Button>
        {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      </form>
    </Card>
  );
}

function AccountRow({ a, owner, onDone }: { a: Account; owner: boolean; onDone: () => Promise<void> }) {
  const [pw, setPw] = useState("");
  const { msg, busy, run } = useAction();
  return (
    <tr>
      <td>{a.username} {a.is_me && <Badge tone="blue">jij</Badge>} {a.is_owner && <Badge>eigenaar</Badge>}</td>
      <td>{a.simple_mode ? "Simpel" : "Alles"}</td>
      <td>{a.telegram_chat_id ? <Badge tone="green">gekoppeld</Badge> : <Badge>nee</Badge>}</td>
      <td>
        {owner && !a.is_me && (
          <div className="flex flex-wrap items-center gap-2">
            <input aria-label={`Nieuw wachtwoord voor ${a.username}`} type="password" placeholder="Nieuw wachtwoord" value={pw}
              onChange={(e) => setPw(e.target.value)} autoComplete="new-password"
              className="w-40 rounded-md border border-zinc-300 bg-white px-2 py-1.5 text-sm dark:border-zinc-700 dark:bg-zinc-950" />
            <Button variant="secondary" disabled={busy || pw.length < 10} onClick={() => void run(async () => {
              await api(`/api/team/users/${a.id}/password`, { method: "PUT", body: JSON.stringify({ new_password: pw }) });
              setPw("");
              return "Wachtwoord gewijzigd.";
            })}>Wijzig</Button>
            <Button variant="danger" disabled={busy} onClick={() => void run(async () => {
              await api(`/api/team/users/${a.id}`, { method: "DELETE" });
              await onDone();
              return "Verwijderd.";
            })}>Verwijder</Button>
          </div>
        )}
        {msg && <div className="mt-1"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      </td>
    </tr>
  );
}

export default function TeamPage() {
  const { status, refresh } = useAuth();
  const { data, error, reload } = useApi<Account[]>("/api/team/users");
  const me = data?.find((a) => a.is_me);
  const owner = Boolean(status?.is_owner);
  async function done() {
    await reload();
    await refresh();
  }
  return (
    <div className="max-w-3xl space-y-6">
      <PageHeader title="Team & logins" description="Iedereen met een login ziet dezelfde gegevens. Ieder kiest zelf simpele modus en een eigen Telegram-chat voor meldingen." />
      {error && <Alert>{error}</Alert>}
      {me && <MyAccount key={`${me.id}-${me.telegram_chat_id}-${me.simple_mode}`} me={me} onDone={done} />}
      {owner && <AddAccount onDone={done} />}
      {data && (
        <Table>
          <thead><tr><th>Login</th><th>Menu</th><th>Telegram</th><th /></tr></thead>
          <tbody>{data.map((a) => <AccountRow key={a.id} a={a} owner={owner} onDone={done} />)}</tbody>
        </Table>
      )}
    </div>
  );
}
