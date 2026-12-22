"use client";

import { useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Badge, Button, Card, Checkbox, Input, LoadError, Loading, PageHeader, Table } from "@/components/ui";
import { api, parseTime } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { TwoStepCard } from "@/components/security/TwoStepCard";
import { confirmAction } from "@/lib/feedback";

type Account = {
  id: number; username: string; is_owner: boolean; simple_mode: boolean; telegram_chat_id: string | null; is_me: boolean;
  password_set: boolean; two_step_enabled: boolean;
};
type WithLink = Account & { link_code: string; link_expires_at: string };

function linkFor(code: string) {
  return `${window.location.origin}/welkom#${code}`;
}

/** Shows a one-time link with buttons to copy it or share it (WhatsApp etc. on a phone). */
function LinkBox({ name, link, expires }: { name: string; link: string; expires: string }) {
  const [copied, setCopied] = useState(false);
  const until = new Intl.DateTimeFormat("nl-NL", { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" })
    .format(parseTime(expires));
  const canShare = typeof navigator !== "undefined" && "share" in navigator;
  return (
    <div className="space-y-2 rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm dark:border-blue-900 dark:bg-blue-950">
      <p>Stuur deze link naar <b>{name}</b>. Met de link kiest {name} zelf een wachtwoord. Niemand anders krijgt dat wachtwoord te zien, jij ook niet.</p>
      <input readOnly value={link} onFocus={(e) => e.target.select()} aria-label="Inloglink"
        className="w-full rounded-md border border-zinc-300 bg-white px-2 py-1.5 font-mono text-xs dark:border-zinc-700 dark:bg-zinc-950" />
      <div className="flex flex-wrap gap-2">
        <Button type="button" onClick={() => void navigator.clipboard.writeText(link).then(() => setCopied(true))}>
          {copied ? "Gekopieerd" : "Kopieer link"}
        </Button>
        {canShare && <Button type="button" variant="secondary"
          onClick={() => void navigator.share({ text: `Je login voor LootTracker: ${link}` }).catch(() => undefined)}>Deel link</Button>}
      </div>
      <p className="text-xs text-zinc-600 dark:text-zinc-400">De link werkt één keer en verloopt op {until}. Werkt hij niet meer? Maak hieronder een nieuwe.</p>
    </div>
  );
}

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
              if (!(await confirmAction("Telegram ontkoppelen? Je krijgt dan geen meldingen meer op je telefoon.", { yes: "Ontkoppelen" }))) return "Niets veranderd.";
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
  const [f, setF] = useState({ username: "", simple: true });
  const [made, setMade] = useState<WithLink | null>(null);
  const { msg, busy, run } = useAction();
  return (
    <Card title="Login toevoegen" subtitle="Bijvoorbeeld voor een collega. Jullie zien dezelfde producten, voorraad en meldingen.">
      <form className="space-y-3" onSubmit={(e) => {
        e.preventDefault();
        void run(async () => {
          const res = await api<WithLink>("/api/team/users", { method: "POST", body: JSON.stringify({ username: f.username.trim(), simple_mode: f.simple }) });
          setMade(res);
          setF({ username: "", simple: true });
          await onDone();
          return `Login "${res.username}" is gemaakt.`;
        });
      }}>
        <div className="max-w-xs">
          <Input label="Gebruikersnaam (letters, cijfers, - _ .)" value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} required minLength={3} />
        </div>
        <Checkbox label="Start in simpele modus" checked={f.simple} onChange={(e) => setF({ ...f, simple: e.target.checked })} />
        <p className="text-xs text-zinc-500">Je hoeft geen wachtwoord te verzinnen. Je krijgt een link die je doorstuurt; daarmee kiest de ander zelf een wachtwoord.</p>
        <Button disabled={busy}>Login maken</Button>
        {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
        {made && <LinkBox name={made.username} link={linkFor(made.link_code)} expires={made.link_expires_at} />}
      </form>
    </Card>
  );
}

function AccountRow({ a, owner, onDone }: { a: Account; owner: boolean; onDone: () => Promise<void> }) {
  const [link, setLink] = useState<WithLink | null>(null);
  const { msg, busy, run } = useAction();
  return (
    <tr>
      <td>
        {a.username} {a.is_me && <Badge tone="blue">jij</Badge>} {a.is_owner && <Badge>eigenaar</Badge>}
        {!a.password_set && <Badge tone="amber" title="Heeft de link nog niet gebruikt">wacht op wachtwoord</Badge>}
        {a.two_step_enabled && <Badge tone="green" title="Logt in met wachtwoord en een code uit een app">tweestap aan</Badge>}
      </td>
      <td>{a.simple_mode ? "Simpel" : "Alles"}</td>
      <td>{a.telegram_chat_id ? <Badge tone="green">gekoppeld</Badge> : <Badge>nee</Badge>}</td>
      <td>
        {owner && !a.is_me && (
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="secondary" disabled={busy} title="Bijvoorbeeld als het wachtwoord vergeten is" onClick={() => void run(async () => {
              setLink(await api<WithLink>(`/api/team/users/${a.id}/link`, { method: "POST" }));
              return "Nieuwe link gemaakt. Oude links werken niet meer.";
            })}>Nieuwe inloglink</Button>
            {a.two_step_enabled && <Button variant="secondary" disabled={busy} title="Als de telefoon en de herstelcodes kwijt zijn" onClick={() => void run(async () => {
              if (!(await confirmAction(`Tweestapsverificatie van ${a.username} uitzetten? Doe dit alleen als je zeker weet dat ${a.username} het zelf vraagt.`, { yes: "Uitzetten" }))) return "Niets veranderd.";
              await api(`/api/team/users/${a.id}/two-step`, { method: "DELETE" });
              await onDone();
              return `Tweestapsverificatie van ${a.username} staat uit. ${a.username} kan hem zelf weer aanzetten.`;
            })}>Tweestap uitzetten</Button>}
            <Button variant="danger" disabled={busy} onClick={() => void run(async () => {
              if (!(await confirmAction(`Login van ${a.username} verwijderen? ${a.username} kan er dan niet meer in.`))) return "Niet verwijderd.";
              await api(`/api/team/users/${a.id}`, { method: "DELETE" });
              await onDone();
              return "Verwijderd.";
            })}>Verwijder</Button>
          </div>
        )}
        {msg && <div className="mt-1"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
        {link && <div className="mt-2"><LinkBox name={link.username} link={linkFor(link.link_code)} expires={link.link_expires_at} /></div>}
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
      {error && <LoadError text={error} retry={reload} />}
      {!data && !error && <Loading />}
      {me && <MyAccount key={`${me.id}-${me.telegram_chat_id}-${me.simple_mode}`} me={me} onDone={done} />}
      {me && <TwoStepCard />}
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
