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
      setMsg({ kind: "success", text: "Telegram settings saved." }); void reload();
    } catch (e) { setMsg({ kind: "error", text: e instanceof Error ? e.message : "Failed" }); }
  };
  return (
    <Card title="Telegram alerts" subtitle="Alerts are sent by your own Telegram bot, once per event. Demo data is never sent.">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2 text-sm">
          Bot token on the server: {data.bot_configured ? <Badge tone="green">set</Badge> : <Badge tone="amber">not set</Badge>}
          {data.last_sent_at && <span className="text-xs text-zinc-500">Last alert sent {timeAgo(data.last_sent_at)}</span>}
        </div>
        {!data.bot_configured && (
          <Alert kind="info">{!admin ? "Telegram alerts are not available yet." : <>To use Telegram: create a bot with @BotFather in Telegram, put its token in <code>backend/.env</code> as <code>TELEGRAM_BOT_TOKEN=…</code> and restart the backend. Then send your bot a message and fill in your chat id below (for example via @userinfobot). The token is never stored in the database.</>}</Alert>
        )}
        <Input label="Your chat id" value={chatValue} onChange={(e) => setChat(e.target.value)} placeholder="e.g. 123456789" />
        <fieldset>
          <legend className="mb-1 text-sm font-medium">Send these alerts</legend>
          <div className="grid gap-1 sm:grid-cols-2">
            {Object.entries(data.all_categories).map(([k, label]) => (
              <Checkbox key={k} label={label} checked={catValue.includes(k)}
                onChange={(e) => setCats(e.target.checked ? [...catValue, k] : catValue.filter((c) => c !== k))} />
            ))}
          </div>
        </fieldset>
        <Checkbox label="Telegram alerts on" hint={`Checked every minute. Only alerts from the last ${data.max_age_hours} hours are sent, so you never get a flood of old ones.`}
          checked={enabledValue} onChange={(e) => setEnabled(e.target.checked)} />
        {data.last_error && <Alert>Last error: {data.last_error}</Alert>}
        {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => void save()}>Save</Button>
          <Button variant="secondary" disabled={!data.bot_configured || !data.chat_id} onClick={async () => {
            try { await api("/api/telegram/test", { method: "POST" }); setMsg({ kind: "success", text: "Test message sent. Check Telegram." }); }
            catch (e) { setMsg({ kind: "error", text: e instanceof Error ? e.message : "Failed" }); void reload(); }
          }}>Send test message</Button>
        </div>
      </div>
    </Card>
  );
}
