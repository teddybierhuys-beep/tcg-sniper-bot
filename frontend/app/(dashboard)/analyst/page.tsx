"use client";

import { useState } from "react";
import { Bot, Send } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Badge, Button, Card, LoadError, Loading, PageHeader, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { CopyButton } from "@/components/List";
import { useSaved } from "@/lib/list";

type Brief = Record<string, unknown>;
type Status = { configured: boolean; model: string; brief: Brief };
type Answer = { question: string; answer: string; model: string; refused: boolean };

const EXAMPLES = [
  "Welke kansen zijn nu het beste, en wat is per kans het grootste risico?",
  "Loopt iets in mijn voorraad risico omdat er te veel aanbod komt?",
  "Wanneer vullen mijn winkels meestal hun voorraad aan?",
  "Hoeveel budget heb ik nog en waar zou jij mee beginnen?",
];

function countOf(brief: Brief, key: string): number {
  const v = brief[key];
  if (Array.isArray(v)) return v.length;
  if (v && typeof v === "object" && "on_hand" in v && Array.isArray((v as { on_hand: unknown[] }).on_hand)) return (v as { on_hand: unknown[] }).on_hand.length;
  return 0;
}

export default function AnalystPage() {
  const admin = Boolean(useAuth().status?.is_platform_admin);
  const { data, error, reload } = useApi<Status>("/api/analyst");
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [answers, setAnswers] = useSaved<Answer[]>("analist-antwoorden", []);
  const [askError, setAskError] = useState<string | null>(null);
  const [showBrief, setShowBrief] = useState(false);

  const ask = async (q: string) => {
    setBusy(true); setAskError(null);
    try {
      const r = await api<Omit<Answer, "question">>("/api/analyst/ask", { method: "POST", body: JSON.stringify({ question: q }) });
      setAnswers([{ question: q, ...r }, ...answers].slice(0, 20));
      setQuestion("");
    } catch (e) { setAskError(e instanceof Error ? e.message : "Dat is niet gelukt"); }
    finally { setBusy(false); }
  };

  return (
    <div className="space-y-5">
      <PageHeader title="AI-analist"
        description="Stel een vraag over je eigen cijfers. De analist ziet alleen een samenvatting van jouw gegevens en zegt erbij waar elk getal vandaan komt." />
      {error && <LoadError text={error} retry={reload} />}
      {!data && !error && <Loading />}
      {data && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          Status: {data.configured ? <Badge tone="green">aan</Badge> : <Badge tone="amber">uit</Badge>}
          <span className="text-xs text-zinc-500">De analist ziet {countOf(data.brief, "opportunities")} kansen, {countOf(data.brief, "inventory")} voorraadregels, {countOf(data.brief, "saturation")} marktcijfers en {countOf(data.brief, "restocks")} voorraadpatronen. Geen wachtwoorden of persoonsgegevens.</span>
        </div>
      )}
      {data && !data.configured && (
        <Alert kind="info">{!admin ? "De AI-analist is nog niet beschikbaar. De rest van de app werkt gewoon." : <>De AI-analist is niet verplicht. Zet hem aan door in Render bij Environment een Anthropic-sleutel toe te voegen als <code>ANTHROPIC_API_KEY</code>. Elke vraag kost een klein bedrag. De rest van de app werkt ook zonder.</>}</Alert>
      )}
      <Card>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (question.trim()) void ask(question.trim()); }}>
          <Textarea label="Je vraag" value={question} onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && question.trim() && !busy && data?.configured) { e.preventDefault(); void ask(question.trim()); } }} placeholder="Bijv. waar kan ik me deze week het beste op richten?" maxLength={2000} />
          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((q) => (
              <button key={q} type="button" onClick={() => setQuestion(q)} className="rounded-full border border-zinc-300 px-3 py-1 text-xs hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800">{q}</button>
            ))}
          </div>
          {askError && <Alert>{askError}</Alert>}
          <div className="flex justify-end"><Button type="submit" disabled={busy || !data?.configured}><Send size={14} className="mr-1 inline" />{busy ? "Even denken…" : "Vraag het"}</Button></div>
        </form>
      </Card>
      {answers.map((a, i) => (
        <Card key={answers.length - i}>
          <p className="text-sm font-medium">{a.question}</p>
          <div className="mt-3 flex gap-2">
            <Bot size={16} className="mt-0.5 shrink-0 text-zinc-500" aria-hidden />
            <div className="min-w-0 flex-1 whitespace-pre-wrap text-sm leading-relaxed">{a.answer}</div>
            <CopyButton text={a.answer} what="Antwoord" />
          </div>
          <p className="mt-2 text-[11px] text-zinc-500">Alleen gebaseerd op jouw gegevens van dit moment. Geen financieel of belastingadvies.</p>
        </Card>
      ))}
      {data && (
        <Card title="Wat de analist ziet" subtitle="Precies deze gegevens gaan mee met je vraag (bedragen in centen).">
          <Button variant="secondary" onClick={() => setShowBrief(!showBrief)}>{showBrief ? "Verberg" : "Toon"} gegevens</Button>
          {showBrief && <pre className="mt-3 max-h-[480px] overflow-auto rounded-md bg-zinc-50 p-3 text-[11px] dark:bg-zinc-950">{JSON.stringify(data.brief, null, 2)}</pre>}
        </Card>
      )}
    </div>
  );
}
