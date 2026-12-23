"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { ArrowUp, WifiOff } from "lucide-react";

export function BackToTop() {
  const [show, setShow] = useState(false);
  useEffect(() => {
    const onScroll = () => setShow(window.scrollY > window.innerHeight * 1.5);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  if (!show) return null;
  return (
    <button type="button" onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })} aria-label="Terug naar boven" title="Terug naar boven"
      className="fixed bottom-4 right-4 z-20 rounded-full border border-zinc-300 bg-white p-3 text-zinc-600 shadow-lg hover:text-zinc-900 print:hidden dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-300">
      <ArrowUp size={18} aria-hidden />
    </button>
  );
}

function subscribe(changed: () => void) {
  window.addEventListener("online", changed);
  window.addEventListener("offline", changed);
  return () => { window.removeEventListener("online", changed); window.removeEventListener("offline", changed); };
}

/** Says why nothing is updated when the internet connection is gone. */
export function OfflineNotice() {
  const online = useSyncExternalStore(subscribe, () => navigator.onLine, () => true);
  if (online) return null;
  return (
    <p role="alert" className="flex items-center justify-center gap-2 bg-zinc-800 px-4 py-2 text-center text-sm text-white">
      <WifiOff size={15} aria-hidden /> Je hebt geen internet. Wat je ziet kan verouderd zijn en opslaan lukt nu niet.
    </p>
  );
}

const SHORTCUTS: [keys: string, does: string][] = [
  ["Ctrl + K", "Snel zoeken in de hele app (op een Mac: Cmd + K)"], ["/", "Zoeken op deze pagina"], ["?", "Deze lijst"], ["Esc", "Venster sluiten"], ["Enter", "Gekozen regel openen"],
];

export function ShortcutList() {
  return (
    <dl className="grid grid-cols-[auto_1fr] items-center gap-x-4 gap-y-3 text-sm">
      {SHORTCUTS.map(([keys, does]) => (
        <div key={keys} className="contents">
          <dt><kbd className="rounded border border-zinc-300 bg-zinc-50 px-2 py-1 font-mono text-xs dark:border-zinc-700 dark:bg-zinc-950">{keys}</kbd></dt>
          <dd>{does}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Ctrl+K, "/" and "?" anywhere, except while someone is typing or a window is open. */
export function useShortcuts({ search, help, enabled }: { search: () => void; help: () => void; enabled: boolean }) {
  useEffect(() => {
    if (!enabled) return;
    const onKey = (e: KeyboardEvent) => {
      if (document.querySelector("dialog[open], [aria-modal=true]")) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); search(); return; }
      const el = e.target as HTMLElement;
      if (e.ctrlKey || e.metaKey || e.altKey || el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName)) return;
      if (e.key === "/") {
        e.preventDefault();
        const box = document.querySelector<HTMLInputElement>("[data-page-search]");
        if (box) box.focus(); else search();
      }
      if (e.key === "?") help();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [search, help, enabled]);
}
