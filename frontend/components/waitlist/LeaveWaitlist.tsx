"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { T, Lang } from "./texts";

const button = "rounded-lg border border-zinc-300 px-3 py-1.5 text-sm hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:hover:bg-zinc-800";

/** "Take me off the list and delete my data": straight away for someone we recognise (token), otherwise
 *  through a link in an e-mail. */
export function LeaveWaitlist({ token, open, t, onLeft }: {
  token: string | null; open: boolean; t: (typeof T)[Lang]; onLeft: () => void;
}) {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setNote(null);
    try {
      await action();
    } catch {
      setNote(t.error);
    } finally {
      setBusy(false);
    }
  }

  const leave = () => run(async () => {
    await api("/api/waitlist/leave", { method: "POST", body: JSON.stringify({ token }) });
    onLeft();
  });

  const askLink = (e: React.FormEvent) => {
    e.preventDefault();
    return run(async () => {
      const r = await api<{ email_enabled: boolean; contact: string | null }>("/api/waitlist/leave-link", {
        method: "POST", body: JSON.stringify({ email }),
      });
      setNote(r.email_enabled ? t.leaveSent : t.leaveNoMail(r.contact));
    });
  };

  return (
    <details open={open} className="text-sm">
      <summary className="cursor-pointer text-zinc-500 hover:underline">{t.leaveTitle}</summary>
      <div className="mt-2 space-y-2">
        {token ? (
          <>
            <p>{t.leaveConfirm}</p>
            <button type="button" disabled={busy} onClick={() => void leave()} className={button}>{t.leaveButton}</button>
          </>
        ) : (
          <form onSubmit={(e) => void askLink(e)} className="space-y-2">
            <p>{t.leaveAsk}</p>
            <div className="flex flex-wrap gap-2">
              <input type="email" required maxLength={254} aria-label={t.email} placeholder={t.email} value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="min-w-0 flex-1 rounded-lg border border-zinc-300 bg-white px-3 py-1.5 dark:border-zinc-700 dark:bg-zinc-950" />
              <button type="submit" disabled={busy} className={button}>{t.leaveSend}</button>
            </div>
          </form>
        )}
        {note && <p role="status">{note}</p>}
      </div>
    </details>
  );
}
