"use client";

import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { ApiError } from "@/lib/api";

/** Shows why an action failed when the button itself does not. Without this, a refused click looks
 * like nothing happened. */
export function ActionErrors() {
  const [message, setMessage] = useState<string | null>(null);
  useEffect(() => {
    const onReject = (e: PromiseRejectionEvent) => {
      if (!(e.reason instanceof ApiError)) return;
      e.preventDefault();
      if (e.reason.status !== 401) setMessage(e.reason.message);
    };
    window.addEventListener("unhandledrejection", onReject);
    return () => window.removeEventListener("unhandledrejection", onReject);
  }, []);
  useEffect(() => {
    if (!message) return;
    const t = setTimeout(() => setMessage(null), 10_000);
    return () => clearTimeout(t);
  }, [message]);
  if (!message) return null;
  return (
    <div role="alert" className="fixed inset-x-4 bottom-4 z-[60] mx-auto flex max-w-md items-start gap-2 rounded-md border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-800 shadow-lg dark:border-red-900 dark:bg-red-950 dark:text-red-200">
      <span className="flex-1">{message}</span>
      <button onClick={() => setMessage(null)} aria-label="Sluiten" className="p-0.5"><X size={15} /></button>
    </div>
  );
}
