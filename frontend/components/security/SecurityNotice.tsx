"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ShieldAlert, X } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";

const HIDE_KEY = "lt-two-step-nudge-hidden";
const NOTE_KEY = "lt-security-note";

/** A thin bar at the top: asks owners to switch on two-step verification, and shows a note left by
 *  the login page (e.g. "only 2 recovery codes left"). Hidden for the rest of the browser session. */
export function SecurityNotice() {
  const { status } = useAuth();
  const [note, setNote] = useState<string | null>(null);
  const [hidden, setHidden] = useState(true);

  useEffect(() => {
    /* eslint-disable react-hooks/set-state-in-effect -- reads browser storage once after login */
    try {
      setNote(sessionStorage.getItem(NOTE_KEY));
      setHidden(sessionStorage.getItem(HIDE_KEY) === "1");
    } catch { setHidden(false); }
    /* eslint-enable react-hooks/set-state-in-effect */
  }, []);

  const nudge = Boolean(status?.is_owner) && !status?.two_step_enabled && !hidden;
  const text = note ?? (nudge ? "Zet tweestapsverificatie aan, dan komt niemand erin met alleen je wachtwoord." : null);
  if (!text) return null;

  function close() {
    try {
      if (note) sessionStorage.removeItem(NOTE_KEY);
      else sessionStorage.setItem(HIDE_KEY, "1");
    } catch { /* private mode */ }
    if (note) setNote(null); else setHidden(true);
  }

  return (
    <div role="status" className="flex items-center gap-2 border-b border-amber-200 bg-amber-50 px-4 py-1.5 text-xs text-amber-900 sm:text-sm dark:border-amber-900 dark:bg-amber-950 dark:text-amber-200">
      <ShieldAlert size={16} aria-hidden className="shrink-0" />
      <span className="flex-1">
        {text}{" "}
        <Link href={status?.simple_mode ? "/team" : "/settings"} className="font-medium underline">{note ? "Naar instellingen" : "Aanzetten"}</Link>
      </span>
      <button onClick={close} aria-label="Sluiten" className="p-1"><X size={14} /></button>
    </div>
  );
}
