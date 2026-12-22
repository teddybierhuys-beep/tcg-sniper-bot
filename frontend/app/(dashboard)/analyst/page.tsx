"use client";

import { useState } from "react";
import { Bot, Send } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Badge, Button, Card, PageHeader, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";

type Brief = Record<string, unknown>;
type Status = { configured: boolean; model: string; brief: Brief };
type Answer = { question: string; answer: string; model: string; refused: boolean };

const EXAMPLES = [
  "Which of my opportunities look best right now, and what is the main risk for each?",
  "Is any product in my inventory at risk because the market is filling up?",
  "When do restocks usually happen at my shops?",
  "How much budget do I have left and what would you prioritise?",
];

function countOf(brief: Brief, key: string): number {
  const v = brief[key];
  if (Array.isArray(v)) return v.length;
  if (v && typeof v === "object" && "on_hand" in v && Array.isArray((v as { on_hand: unknown[] }).on_hand)) return (v as { on_hand: unknown[] }).on_hand.length;
  return 0;
}

export default function AnalystPage() {
  const admin = Boolean(useAuth().status?.is_platform_admin);
  const { data, error } = useApi<Status>("/api/analyst");
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [answers, setAnswers] = useState<Answer[]>([]);
  const [askError, setAskError] = useState<string | null>(null);
  const [showBrief, setShowBrief] = useState(false);

  const ask = async (q: string) => {
    setBusy(true); setAskError(null);
    try {
      const r = await api<Omit<Answer, "question">>("/api/analyst/ask", { method: "POST", body: JSON.stringify({ question: q }) });
      setAnswers((a) => [{ question: q, ...r }, ...a]);
      setQuestion("");
    } catch (e) { setAskError(e instanceof Error ? e.message : "Failed"); }
    finally { setBusy(false); }
  };

  return (
    <div className="space-y-5">
      <PageHeader title="AI Analyst"
        description="Ask questions about your own data. The analyst only sees a summary built from your database (opportunities, market data, inventory, budget, restock and saturation analysis) and must cite where each number comes from." />
      {error && <Alert>{error}</Alert>}
      {data && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          Status: {data.configured ? <Badge tone="green">on · {data.model}</Badge> : <Badge tone="amber">off: no API key</Badge>}
          <span className="text-xs text-zinc-500">The summary sent contains {countOf(data.brief, "opportunities")} opportunities, {countOf(data.brief, "inventory")} inventory items, {countOf(data.brief, "saturation")} saturation results and {countOf(data.brief, "restocks")} restock patterns. No passwords, keys or personal details.</span>
        </div>
      )}
      {data && !data.configured && (
        <Alert kind="info">{!admin ? "The AI Analyst is not available yet. Everything else in the app works without it." : <>The AI Analyst is optional. To switch it on, put an Anthropic API key in <code>backend/.env</code> as <code>ANTHROPIC_API_KEY=…</code> and restart the backend. Each question costs a small amount of API usage. Everything else in the app works without it.</>}</Alert>
      )}
      <Card>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); if (question.trim()) void ask(question.trim()); }}>
          <Textarea label="Your question" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="e.g. Which product should I focus on this week?" maxLength={2000} />
          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((q) => (
              <button key={q} type="button" onClick={() => setQuestion(q)} className="rounded-full border border-zinc-300 px-3 py-1 text-xs hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800">{q}</button>
            ))}
          </div>
          {askError && <Alert>{askError}</Alert>}
          <div className="flex justify-end"><Button type="submit" disabled={busy || !data?.configured}><Send size={14} className="mr-1 inline" />{busy ? "Thinking…" : "Ask"}</Button></div>
        </form>
      </Card>
      {answers.map((a, i) => (
        <Card key={answers.length - i}>
          <p className="text-sm font-medium">{a.question}</p>
          <div className="mt-3 flex gap-2">
            <Bot size={16} className="mt-0.5 shrink-0 text-zinc-500" aria-hidden />
            <div className="whitespace-pre-wrap text-sm leading-relaxed">{a.answer}</div>
          </div>
          <p className="mt-2 text-[11px] text-zinc-500">{a.model} · based only on your data at the moment of asking · not financial or tax advice</p>
        </Card>
      ))}
      {data && (
        <Card title="What the analyst sees" subtitle="The exact data summary sent with each question (money in euro cents).">
          <Button variant="secondary" onClick={() => setShowBrief(!showBrief)}>{showBrief ? "Hide" : "Show"} data summary</Button>
          {showBrief && <pre className="mt-3 max-h-[480px] overflow-auto rounded-md bg-zinc-50 p-3 text-[11px] dark:bg-zinc-950">{JSON.stringify(data.brief, null, 2)}</pre>}
        </Card>
      )}
    </div>
  );
}
