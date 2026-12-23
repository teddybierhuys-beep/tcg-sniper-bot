"use client";

import { useCallback, useEffect, useRef } from "react";
import { X } from "lucide-react";
import { confirmAction } from "@/lib/feedback";

const FOCUSABLE = "a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled])";

/** A window on top of the page. Keeps the keyboard inside, gives the focus back afterwards, and asks
 *  before throwing away something that was already typed (askBeforeClose). */
export function Modal({ title, onClose, children, wide = false, askBeforeClose = true }: {
  title: string; onClose: () => void; children: React.ReactNode; wide?: boolean; askBeforeClose?: boolean;
}) {
  const box = useRef<HTMLDivElement>(null);
  const typed = useRef(false);
  const close = useRef(onClose);
  useEffect(() => { close.current = onClose; });

  const tryClose = useCallback(async () => {
    if (typed.current && !(await confirmAction("Je hebt iets ingevuld dat nog niet is opgeslagen. Toch sluiten?", { yes: "Sluiten zonder opslaan" }))) return;
    close.current();
  }, []);

  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    const scroll = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const first = box.current?.querySelector<HTMLElement>("[data-modal-body] :is(input:not([type=checkbox]), select, textarea)");
    // On a phone, focusing a field right away opens the keyboard over the window.
    if (first && window.matchMedia("(pointer: fine)").matches) first.focus();
    else box.current?.focus();
    return () => {
      document.body.style.overflow = scroll;
      before?.focus?.();
    };
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (document.querySelector("dialog[open]")) return;   // the "are you sure?" question comes first
      if (e.key === "Escape") void tryClose();
      if (e.key !== "Tab" || !box.current) return;
      const items = [...box.current.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((el) => el.offsetParent !== null);
      if (!items.length) return;
      const [start, end] = [items[0], items[items.length - 1]];
      const inside = box.current.contains(document.activeElement);
      if (e.shiftKey && (!inside || document.activeElement === start || document.activeElement === box.current)) { e.preventDefault(); end.focus(); }
      else if (!e.shiftKey && (!inside || document.activeElement === end)) { e.preventDefault(); start.focus(); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [tryClose]);

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/50 p-2 sm:p-8" onMouseDown={(e) => { if (e.target === e.currentTarget) void tryClose(); }}>
      <div
        ref={box}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onInput={() => { typed.current = askBeforeClose; }}
        className={`w-full ${wide ? "max-w-3xl" : "max-w-lg"} rounded-xl border border-zinc-200 bg-white shadow-xl outline-none dark:border-zinc-800 dark:bg-zinc-900`}
      >
        <header className="sticky top-0 z-10 flex items-center justify-between gap-3 rounded-t-xl border-b border-zinc-200 bg-white px-4 py-3 sm:px-5 dark:border-zinc-800 dark:bg-zinc-900">
          <h2 className="min-w-0 break-words font-semibold">{title}</h2>
          <button type="button" onClick={() => void tryClose()} className="-mr-1 shrink-0 rounded p-2 text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800" aria-label="Sluiten">
            <X size={18} />
          </button>
        </header>
        <div data-modal-body className="p-4 sm:p-5">{children}</div>
      </div>
    </div>
  );
}
