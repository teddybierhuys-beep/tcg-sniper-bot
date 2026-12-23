"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Bell } from "lucide-react";
import { api } from "@/lib/api";
import { useAutoRefresh } from "@/lib/useApi";

const CHANGED = "lt-alerts-changed";
/** Call after reading alerts, so the number next to the bell follows at once. */
export const alertsChanged = () => window.dispatchEvent(new Event(CHANGED));

export function AlertBell({ simple }: { simple: boolean }) {
  const [count, setCount] = useState(0);
  const load = useCallback(() => {
    // Without the number the bell still works, so a failure here is not worth a message.
    api<{ unread: number }>("/api/notifications/unread-count").then((r) => setCount(r.unread)).catch(() => undefined);
  }, []);
  useEffect(() => {
    load();
    window.addEventListener(CHANGED, load);
    return () => window.removeEventListener(CHANGED, load);
  }, [load]);
  useAutoRefresh(load);
  const label = count ? `Meldingen: ${count} nieuw` : "Meldingen";
  return (
    <Link href={`${simple ? "/simple" : "/stock"}#meldingen`} title={label} aria-label={label}
      className="relative rounded-md p-2 text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900 dark:hover:bg-zinc-800 dark:hover:text-zinc-100">
      <Bell size={17} aria-hidden />
      {count > 0 && <span aria-hidden className="absolute -right-0.5 -top-0.5 min-w-4 rounded-full bg-red-600 px-1 text-center text-[10px] font-bold leading-4 text-white">{count > 99 ? "99+" : count}</span>}
    </Link>
  );
}
