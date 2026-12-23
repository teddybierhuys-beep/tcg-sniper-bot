"use client";

import { useEffect, useRef, useState } from "react";
import { Check, Copy, Mail } from "lucide-react";

/** Shows the address to mail to. Not a bare mailto: link, because that does nothing without a mail app. */
export function ContactButton({ email }: { email: string }) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => {
      const at = e.target as Node;
      if (!panel.current?.contains(at) && !button.current?.contains(at)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { setOpen(false); button.current?.focus(); }
    };
    document.addEventListener("pointerdown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("pointerdown", onDown); document.removeEventListener("keydown", onKey); };
  }, [open]);

  async function copy() {
    try { await navigator.clipboard.writeText(email); setCopied(true); } catch { /* the address is on screen to select */ }
  }

  return (
    <>
      <button ref={button} type="button" title="Contact" aria-expanded={open} aria-controls="contact-panel"
        onClick={() => { setCopied(false); setOpen(!open); }}
        className="flex shrink-0 items-center gap-1.5 rounded-md p-2 text-sm text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900 dark:hover:bg-zinc-800 dark:hover:text-zinc-100">
        <Mail size={16} aria-hidden /> <span className="sr-only md:not-sr-only">Contact</span>
      </button>
      {open && (
        // Placed against the page header, so it also fits on a phone.
        <div ref={panel} id="contact-panel" role="region" aria-label="Contact"
          className="absolute right-4 top-full mt-2 w-80 max-w-[calc(100vw-2rem)] rounded-xl border border-zinc-200 bg-white p-4 text-sm shadow-xl dark:border-zinc-700 dark:bg-zinc-900">
          <p className="font-semibold">Contact opnemen</p>
          <p className="mt-1 text-zinc-600 dark:text-zinc-300">Vraag of probleem? Stuur een e-mail naar:</p>
          <p className="mt-2 select-all break-all font-medium">{email}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <a href={`mailto:${email}`} className="flex items-center gap-1.5 rounded-md bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-500">
              <Mail size={14} aria-hidden /> E-mail schrijven
            </a>
            <button type="button" onClick={() => void copy()}
              className="flex items-center gap-1.5 rounded-md border border-zinc-300 px-3 py-1.5 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800">
              {copied ? <Check size={14} aria-hidden /> : <Copy size={14} aria-hidden />} <span aria-live="polite">{copied ? "Gekopieerd" : "Kopieer adres"}</span>
            </button>
          </div>
        </div>
      )}
    </>
  );
}
