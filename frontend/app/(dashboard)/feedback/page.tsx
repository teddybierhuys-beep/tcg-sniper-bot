"use client";

import { useState } from "react";
import { Alert, Badge, Button, Card, PageHeader, Select, Textarea } from "@/components/ui";
import { api, parseTime } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useSaved } from "@/lib/list";

type Item = { id: number; kind: string; message: string; status: string; reply: string | null; created_at: string };

const KINDS: Record<string, string> = { idea: "Idee", problem: "Probleem", question: "Vraag", other: "Anders" };
const STATUS: Record<string, { label: string; tone: "gray" | "blue" | "green" }> = {
  new: { label: "Ontvangen", tone: "gray" }, planned: { label: "Gepland", tone: "blue" }, done: { label: "Opgelost", tone: "green" },
};

const PLACEHOLDER: Record<string, string> = {
  idea: "Wat zou je graag willen kunnen, en wat levert het je op?",
  problem: "Wat deed je, wat gebeurde er en wat had je verwacht?",
  question: "Waar loop je tegenaan? Noem de pagina erbij.",
  other: "Vertel het ons",
};

/** Customers tell the app owner what they miss or what goes wrong, and see the answers. */
export default function FeedbackPage() {
  const { data, reload } = useApi<Item[]>("/api/feedback");
  const [kind, setKind] = useState("idea");
  const [message, setMessage] = useSaved("feedback-concept", "");   // not lost when you look something up
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      await api("/api/feedback", { method: "POST", body: JSON.stringify({ kind, message, page: document.referrer ? new URL(document.referrer).pathname : null }) });
      setMessage("");
      await reload();
      setMsg({ kind: "success", text: "Bedankt! Je bericht is verstuurd. Het antwoord zie je hieronder." });
    } catch (err) {
      setMsg({ kind: "error", text: err instanceof Error ? err.message : "Er ging iets mis" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Feedback" description="Mis je iets, werkt iets niet, of heb je een idee? Laat het weten. We lezen alles." />
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      <Card title="Nieuw bericht">
        <form onSubmit={(e) => void send(e)} className="space-y-3">
          <Select label="Soort" value={kind} onChange={(e) => setKind(e.target.value)}>
            {Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
          <Textarea label="Je bericht" rows={5} placeholder={PLACEHOLDER[kind]} value={message} onChange={(e) => setMessage(e.target.value)} minLength={3} maxLength={4000} required />
          <Button type="submit" disabled={busy || message.trim().length < 3}>{busy ? "Versturen…" : "Verstuur"}</Button>
        </form>
      </Card>
      {data && data.length > 0 && (
        <Card title="Eerder verstuurd">
          <ul className="space-y-3">
            {data.map((f) => (
              <li key={f.id} className="rounded-lg border border-zinc-200 p-3 text-sm dark:border-zinc-800">
                <div className="mb-1 flex flex-wrap items-center gap-2">
                  <Badge>{KINDS[f.kind] ?? f.kind}</Badge>
                  <Badge tone={STATUS[f.status]?.tone ?? "gray"}>{STATUS[f.status]?.label ?? f.status}</Badge>
                  <span className="text-xs text-zinc-500">{new Intl.DateTimeFormat("nl-NL", { dateStyle: "medium" }).format(parseTime(f.created_at))}</span>
                </div>
                <p className="whitespace-pre-wrap">{f.message}</p>
                {f.reply && <p className="mt-2 whitespace-pre-wrap rounded-md bg-blue-50 p-2 dark:bg-blue-950/40"><b>Antwoord:</b> {f.reply}</p>}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
