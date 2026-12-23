"use client";

import { useEffect, useState } from "react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, Card, Input, LoadError, Loading, PageHeader, Select, Table, Textarea } from "@/components/ui";
import { api, parseTime } from "@/lib/api";
import { useApi } from "@/lib/useApi";

type Customer = {
  id: number; name: string; owner: string | null; is_platform: boolean; plan: string; status: string; has_access: boolean;
  created_at: string; trial_ends_at: string | null; paid_until: string | null; users: number; purchases: number; sales: number;
  whatnot_connected: boolean; last_login_at: string | null; ai: { limit: number; used: number };
  terms_version: string | null; terms_accepted_at: string | null; delete_after: string | null;
};

function d(iso: string | null) {
  return iso ? new Intl.DateTimeFormat("nl-NL", { dateStyle: "medium" }).format(parseTime(iso)) : "—";
}

/** The app owner's overview of all businesses that use the app. Shows counts only, never their data. */
const PLAN_NAMES: Record<string, string> = { trial: "proef", basic: "basis", pro: "plus", free: "gratis" };

export default function AdminPage() {
  const { data, error, reload } = useApi<{ billing_enabled: boolean; legal_missing: string[]; terms_version: string; workspaces: Customer[] }>("/api/admin/workspaces");
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);

  const [removing, setRemoving] = useState<Customer | null>(null);
  const now = useNow();
  const overdue = data?.workspaces.filter((w) => w.delete_after && now && parseTime(w.delete_after).getTime() <= now) ?? [];

  async function remove(w: Customer) {
    await api(`/api/admin/workspaces/${w.id}/delete`, { method: "POST", body: JSON.stringify({ confirm_name: w.name }) });
    setRemoving(null);
    await reload();
    setMsg({ kind: "success", text: `${w.name} en alle gegevens zijn gewist.` });
  }

  async function update(id: number, body: object, text: string) {
    setMsg(null);
    try {
      await api(`/api/admin/workspaces/${id}`, { method: "PUT", body: JSON.stringify(body) });
      await reload();
      setMsg({ kind: "success", text });
    } catch (e) {
      setMsg({ kind: "error", text: e instanceof Error ? e.message : "Er ging iets mis" });
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Klanten" description="Alle bedrijven die de app gebruiken. Je ziet alleen aantallen, niet hun gegevens." />
      {error && <Alert>{error}</Alert>}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      {data && !data.billing_enabled && <Alert kind="info">Betalen staat nog uit (geen MOLLIE_API_KEY): iedereen kan alles gebruiken.</Alert>}
      {data && data.legal_missing.length > 0 && (
        <Alert kind="info">Je gebruiksvoorwaarden zijn nog niet compleet. Vul nog in: {data.legal_missing.join(", ")}. Doe dit voordat je klanten toelaat.</Alert>)}
      {overdue.length > 0 && (
        <Alert>Meer dan 12 maanden geleden gestopt, dus wissen volgens je privacyverklaring: {overdue.map((w) => w.name).join(", ")}.
          Stuur ze eerst een e-mail, zodat ze hun administratie nog kunnen downloaden.</Alert>)}
      {data && (
        <Table>
          <thead><tr><th>Bedrijf</th><th>Abonnement</th><th>Sinds</th><th>Laatst ingelogd</th><th>Voorwaarden</th><th>Gebruik</th><th>Acties</th></tr></thead>
          <tbody>{data.workspaces.map((w) => (
            <tr key={w.id}>
              <td><div className="font-medium">{w.name} {w.is_platform && <Badge tone="blue">jij</Badge>}</div>
                <div className="text-xs text-zinc-500">{w.owner}</div></td>
              <td><Badge tone={w.has_access ? "green" : "red"}>{PLAN_NAMES[w.plan] ?? w.plan}</Badge>{w.status !== "active" && <> <Badge tone="amber">{w.status}</Badge></>}
                <div className="text-xs text-zinc-500">
                  {w.plan === "trial" && `proef tot ${d(w.trial_ends_at)}`}{w.paid_until && `betaald tot ${d(w.paid_until)}`}
                  {w.delete_after && <div>wissen vanaf {d(w.delete_after)}</div>}
                </div></td>
              <td>{d(w.created_at)}</td>
              <td>{d(w.last_login_at)}</td>
              <td className="text-xs">{w.is_platform ? "—" : w.terms_accepted_at
                ? <>Akkoord op {d(w.terms_accepted_at)}<div className="text-zinc-500">versie {w.terms_version}{w.terms_version !== data.terms_version && " (oud)"}</div></>
                : <Badge tone="amber">nog niet akkoord</Badge>}</td>
              <td className="text-xs">{w.users} login(s) · {w.purchases} inkopen · {w.sales} verkopen{w.whatnot_connected && " · Whatnot"}
                <div>AI: {w.ai.limit < 0 ? `${w.ai.used} (onbeperkt)` : `${w.ai.used}/${w.ai.limit}`}</div></td>
              <td>{!w.is_platform && (
                <div className="flex flex-wrap items-center gap-2">
                  <Select aria-label="Abonnement" value={w.plan} onChange={(e) => void update(w.id, { plan: e.target.value }, `${w.name}: abonnement aangepast.`)}>
                    <option value="trial">proef</option><option value="basic">basis</option><option value="pro">plus</option><option value="max">max</option><option value="free">gratis</option>
                  </Select>
                  <Button variant="secondary" onClick={() => void update(w.id, { extend_trial_days: 14 }, `${w.name}: 14 dagen extra proef.`)}>+14 dagen</Button>
                  <Button variant="danger" onClick={() => setRemoving(w)}>Wissen</Button>
                </div>)}</td>
            </tr>))}
          </tbody>
        </Table>
      )}
      <WaitlistOverview />
      <FeedbackInbox />
      {removing && <RemoveCustomer customer={removing} onClose={() => setRemoving(null)} onRemove={remove} />}
    </div>
  );
}

/** The time this page was opened (not read while rendering). */
function useNow() {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read the clock once
    setNow(Date.now());
  }, []);
  return now;
}

function RemoveCustomer({ customer, onClose, onRemove }: {
  customer: Customer; onClose: () => void; onRemove: (w: Customer) => Promise<void>;
}) {
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await onRemove(customer);
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : "Er ging iets mis");
      setBusy(false);
    }
  }

  return (
    <Modal title={`${customer.name} wissen`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4 text-sm">
        <Alert>Het account, alle logins en de hele administratie van deze klant worden meteen en voorgoed gewist. Een lopend abonnement stopt.</Alert>
        <Input label={`Typ "${customer.name}" om te bevestigen`} value={name} onChange={(e) => setName(e.target.value)} />
        {err && <Alert>{err}</Alert>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="secondary" onClick={onClose}>Terug</Button>
          <Button type="submit" variant="danger" disabled={busy || name !== customer.name}>Wis deze klant voorgoed</Button>
        </div>
      </form>
    </Modal>
  );
}

type Waitlist = {
  total: number; last_7_days: number; via_referral: number; converted: number; confirmed: number; founder_places_left: number;
  by_country: Record<string, number>; by_platform: Record<string, number>; by_sales: Record<string, number>;
  entries: { id: number; email: string; created_at: string; language: string; country: string | null; platforms: string[];
    monthly_sales: string | null; referrals: number; position: number; converted: boolean; confirmed: boolean }[];
};

const top = (counts: Record<string, number>) =>
  Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k} ${n}`).join(" · ") || "—";

/** Who is waiting for the launch: totals, where they come from, and the latest sign-ups. */
function WaitlistOverview() {
  const { data, error, reload } = useApi<Waitlist>("/api/waitlist/admin");
  const [err, setErr] = useState<string | null>(null);

  async function remove(id: number, email: string) {
    setErr(null);
    try {
      await api(`/api/waitlist/admin/${id}`, { method: "DELETE" });
      setAsking(null);
      await reload();
    } catch (e) {
      setErr(e instanceof Error ? e.message : `${email} kon niet gewist worden`);
    }
  }
  const [asking, setAsking] = useState<number | null>(null);   // which entry shows "are you sure"

  return (
    <Card title={`Wachtlijst${data ? ` (${data.total})` : ""}`}
      subtitle="Publieke pagina's: /wachtlijst (NL), /waitlist (EN) en /warteliste (DE).">
      {error && <Alert>{error}</Alert>}
      {err && <Alert>{err}</Alert>}
      {data && (
        <div className="space-y-3 text-sm">
          <p>{data.confirmed} bevestigd. Stuur e-mails over de lancering alleen naar bevestigde adressen.</p>
          <p>{data.last_7_days} nieuw deze week · {data.via_referral} via een doorverwijzing · {data.converted} al klant ·
            nog {data.founder_places_left} founder-plekken</p>
          <p><b>Landen:</b> {top(data.by_country)}</p>
          <p><b>Platforms:</b> {top(data.by_platform)}</p>
          <p><b>Verkoop per maand:</b> {top(data.by_sales)}</p>
          {data.entries.length > 0 && (
            <Table>
              <thead><tr><th>Plek</th><th>E-mail</th><th>Land</th><th>Platforms</th><th>Doorverwezen</th><th>Aangemeld</th><th></th></tr></thead>
              <tbody>{data.entries.slice(0, 50).map((e) => (
                <tr key={e.id}>
                  <td>#{e.position}</td>
                  <td>{e.email} {e.confirmed ? <Badge tone="blue">bevestigd</Badge> : <Badge>niet bevestigd</Badge>} {e.converted && <Badge tone="green">klant</Badge>}</td>
                  <td>{e.country ?? "—"} <span className="text-xs text-zinc-500">{e.language}</span></td>
                  <td className="text-xs">{e.platforms.join(", ") || "—"}</td>
                  <td>{e.referrals}</td>
                  <td>{d(e.created_at)}</td>
                  <td>{asking === e.id
                    ? <Button variant="danger" onClick={() => void remove(e.id, e.email)}>Zeker weten?</Button>
                    : <Button variant="secondary" onClick={() => setAsking(e.id)}>Wissen</Button>}</td>
                </tr>))}
              </tbody>
            </Table>
          )}
        </div>
      )}
    </Card>
  );
}

type Feedback = {
  id: number; kind: string; message: string; page: string | null; status: string; reply: string | null;
  created_at: string; workspace: string; user: string | null;
};
const KINDS: Record<string, string> = { idea: "Idee", problem: "Probleem", question: "Vraag", other: "Anders" };
const STATUS_TONE: Record<string, "gray" | "blue" | "green"> = { new: "gray", planned: "blue", done: "green" };
const STATUS_LABEL: Record<string, string> = { new: "Nieuw", planned: "Gepland", done: "Opgelost" };

/** Everything customers sent via "Feedback geven". Answer, plan or close it; they see your answer. */
function FeedbackInbox() {
  const { data, error, reload } = useApi<{ open: number; items: Feedback[] }>("/api/admin/feedback");
  return (
    <Card title={`Feedback van klanten${data ? ` (${data.open} open)` : ""}`}
      subtitle="Je antwoord verschijnt bij de klant op de feedbackpagina.">
      {error && <LoadError text={error} retry={reload} />}
      {!data && !error && <Loading />}
      {data && data.items.length === 0 && <p className="text-sm text-zinc-500">Nog geen feedback ontvangen.</p>}
      <ul className="space-y-3">{data?.items.map((f) => <FeedbackItem key={f.id} f={f} onSaved={reload} />)}</ul>
    </Card>
  );
}

function FeedbackItem({ f, onSaved }: { f: Feedback; onSaved: () => Promise<void> }) {
  const [reply, setReply] = useState(f.reply ?? "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function save(status: string) {
    setBusy(true);
    setErr(null);
    try {
      await api(`/api/admin/feedback/${f.id}`, { method: "PUT", body: JSON.stringify({ status, reply }) });
      await onSaved();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Er ging iets mis");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="space-y-2 rounded-lg border border-zinc-200 p-3 text-sm dark:border-zinc-800">
      <div className="flex flex-wrap items-center gap-2">
        <b>{f.workspace}</b><span className="text-xs text-zinc-500">{f.user}</span>
        <Badge>{KINDS[f.kind] ?? f.kind}</Badge>
        <Badge tone={STATUS_TONE[f.status] ?? "gray"}>{STATUS_LABEL[f.status] ?? f.status}</Badge>
        <span className="text-xs text-zinc-500">{d(f.created_at)}{f.page && ` · vanaf ${f.page}`}</span>
      </div>
      <p className="whitespace-pre-wrap">{f.message}</p>
      <Textarea label="Antwoord aan de klant" rows={2} value={reply} onChange={(e) => setReply(e.target.value)} />
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" disabled={busy} onClick={() => void save("planned")}>Opslaan als gepland</Button>
        <Button disabled={busy} onClick={() => void save("done")}>Opgelost</Button>
        {f.status !== "new" && <Button variant="secondary" disabled={busy} onClick={() => void save("new")}>Terug naar nieuw</Button>}
      </div>
      {err && <Alert>{err}</Alert>}
    </li>
  );
}
