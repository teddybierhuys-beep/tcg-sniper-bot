"use client";

import { useState } from "react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Badge, Button, Card, Checkbox, Input } from "@/components/ui";
import { api, timeAgo } from "@/lib/api";
import { useApi } from "@/lib/useApi";

type TelegramStatus = {
  bot_configured: boolean; enabled: boolean; chat_id: string | null; categories: string[];
  all_categories: Record<string, string>; last_sent_at: string | null; last_error: string | null;
  unsent_real_alerts: number; max_age_hours: number;
};

export function TelegramCard() {
  const admin = Boolean(useAuth().status?.is_platform_admin);
  const { data, reload } = useApi<TelegramStatus>("/api/telegram");
  const [chat, setChat] = useState<string | null>(null);
  const [cats, setCats] = useState<string[] | null>(null);
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [msg, setMsg] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  if (!data) return null;
  const chatValue = chat ?? data.chat_id ?? "";
  const catValue = cats ?? data.categories;
  const enabledValue = enabled ?? data.enabled;
  const save = async () => {
    try {
      await api("/api/telegram", { method: "PUT", body: JSON.stringify({ enabled: enabledValue, chat_id: chatValue || null, categories: catValue }) });
      setMsg({ kind: "success", text: "Telegram-instellingen opgeslagen." }); void reload();
    } catch (e) { setMsg({ kind: "error", text: e instanceof Error ? e.message : "Dat is niet gelukt" }); }
  };
  return (
    <Card title="Telegram-meldingen" subtitle="Krijg een bericht op je telefoon zodra er iets gebeurt.">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          Telegram-bot: {data.bot_configured ? <Badge tone="green">klaar</Badge> : <Badge tone="amber">niet ingesteld</Badge>}
          {data.last_sent_at && <span className="text-xs text-zinc-500">Laatste melding {timeAgo(data.last_sent_at)}</span>}
        </div>
        {!data.bot_configured && (
          <Alert kind="info">{!admin ? "Telegram-meldingen zijn nog niet beschikbaar." : <>Maak in Telegram een bot met @BotFather en zet de sleutel in Render bij Environment als <code>TELEGRAM_BOT_TOKEN</code>. Stuur je bot daarna een bericht en vul hieronder je chat-id in (die krijg je van @userinfobot).</>}</Alert>
        )}
        <Input label="Je chat-id" value={chatValue} onChange={(e) => setChat(e.target.value)} placeholder="Bijv. 123456789" />
        <fieldset>
          <legend className="mb-1 text-sm font-medium">Deze meldingen wil ik</legend>
          <div className="grid gap-1 sm:grid-cols-2">
            {Object.entries(data.all_categories).map(([k, label]) => (
              <Checkbox key={k} label={label} checked={catValue.includes(k)}
                onChange={(e) => setCats(e.target.checked ? [...catValue, k] : catValue.filter((c) => c !== k))} />
            ))}
          </div>
        </fieldset>
        <Checkbox label="Meldingen via Telegram aan" hint={`Oude meldingen van meer dan ${data.max_age_hours} uur geleden worden niet meer verstuurd.`}
          checked={enabledValue} onChange={(e) => setEnabled(e.target.checked)} />
        {data.last_error && <Alert>Laatste fout: {data.last_error}</Alert>}
        {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => void save()}>Opslaan</Button>
          <Button variant="secondary" disabled={!data.bot_configured || !data.chat_id} onClick={async () => {
            try { await api("/api/telegram/test", { method: "POST" }); setMsg({ kind: "success", text: "Testbericht verstuurd. Kijk in Telegram." }); }
            catch (e) { setMsg({ kind: "error", text: e instanceof Error ? e.message : "Dat is niet gelukt" }); void reload(); }
          }}>Testbericht sturen</Button>
        </div>
      </div>
    </Card>
  );
}
