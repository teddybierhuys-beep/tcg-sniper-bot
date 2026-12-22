"use client";

import Link from "next/link";
import { useEffect, useId, useState } from "react";
import { ChevronDown, Eye, EyeOff, type LucideIcon } from "lucide-react";

import { formatMoney } from "@/lib/api";

export { Table } from "@/components/Table";

export function Card({ title, subtitle, action, children, className = "", id }: {
  title?: string; subtitle?: string; action?: React.ReactNode; children: React.ReactNode; className?: string; id?: string;
}) {
  return (
    <section id={id} className={`scroll-mt-20 min-w-0 rounded-xl border border-zinc-200 bg-white p-4 sm:p-5 dark:border-zinc-800 dark:bg-zinc-900 ${className}`}>
      {(title || action) && (
        <header className="mb-4 flex items-start justify-between gap-4">
          <div className="min-w-0">
            {title && <h2 className="text-sm font-semibold">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-zinc-500">{subtitle}</p>}
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

export function StatTile({ label, value, icon: Icon, hint, href }: {
  label: string; value: React.ReactNode; icon: LucideIcon; hint?: string; href?: string;
}) {
  const box = "block min-w-0 rounded-xl border border-zinc-200 bg-white p-3 sm:p-4 dark:border-zinc-800 dark:bg-zinc-900";
  const content = (
    <>
      <div className="flex items-start justify-between gap-2 text-zinc-500">
        <span className="min-w-0 break-words text-xs font-medium">{label}</span>
        <Icon size={16} aria-hidden className="shrink-0" />
      </div>
      <div className="mt-1.5 break-words text-lg font-semibold tabular-nums sm:text-2xl">{value}</div>
      {hint && <div className="mt-1 text-xs text-zinc-500">{hint}</div>}
    </>
  );
  return href
    ? <Link href={href} className={`${box} transition hover:border-blue-400 dark:hover:border-blue-700`}>{content}</Link>
    : <div className={box}>{content}</div>;
}

/** Grey blocks while a page loads, so it is clear that something is coming. */
export function Loading({ rows = 4 }: { rows?: number }) {
  return (
    <div role="status" aria-label="Laden" className="space-y-3">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="h-14 animate-pulse rounded-xl bg-zinc-200/70 dark:bg-zinc-800/70" />
      ))}
    </div>
  );
}

/** Loading failed: says why and offers to try again without refreshing the whole page. */
export function LoadError({ text, retry }: { text: string; retry: () => unknown }) {
  return (
    <Alert>
      <span className="flex flex-wrap items-center justify-between gap-2">
        {text}
        <button type="button" onClick={() => void retry()} className="font-medium underline">Opnieuw proberen</button>
      </span>
    </Alert>
  );
}

export function DemoBadge() {
  return (
    <span title="Verzonnen gegevens om de app te laten zien" className="inline-flex shrink-0 items-center whitespace-nowrap rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide text-amber-800 dark:bg-amber-900/40 dark:text-amber-300">
      Voorbeeld
    </span>
  );
}

export function EmptyState({ children, action }: { children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="py-6 text-center text-sm text-zinc-500">
      <p>{children}</p>
      {action && <div className="mt-3 flex justify-center">{action}</div>}
    </div>
  );
}

/** A profit or loss: green above zero, red below, plain at zero. */
export function Amount({ cents, sign = false }: { cents: number | null | undefined; sign?: boolean }) {
  const tone = !cents ? (cents === 0 ? "" : "text-zinc-500") : cents > 0 ? "text-green-700 dark:text-green-400" : "text-red-700 dark:text-red-400";
  return <span className={tone}>{sign && cents && cents > 0 ? "+" : ""}{formatMoney(cents)}</span>;
}

export function Button({ variant = "primary", className = "", ...props }:
  React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" }) {
  const styles = {
    primary: "bg-blue-600 text-white hover:bg-blue-500 disabled:bg-blue-600/50",
    secondary: "border border-zinc-300 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800",
    danger: "border border-red-300 text-red-700 hover:bg-red-50 dark:border-red-900 dark:text-red-400 dark:hover:bg-red-950",
  }[variant];
  return <button className={`min-h-9 rounded-md px-3 py-2 text-sm font-medium transition disabled:cursor-not-allowed ${styles} ${className}`} {...props} />;
}

const FIELD = "w-full rounded-md border border-zinc-300 bg-white px-3 py-2 text-base outline-none sm:text-sm focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20 disabled:opacity-60 dark:border-zinc-700 dark:bg-zinc-950";

export function Input({ label, id, hint, type, ...props }: React.InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: string }) {
  const auto = useId();
  const inputId = id ?? auto;
  const [visible, setVisible] = useState(false);
  const secret = type === "password";
  return (
    <div className="block">
      {label && <label htmlFor={inputId} className="mb-1 block text-sm font-medium">{label}</label>}
      <div className="relative">
        <input
          id={inputId}
          type={secret && visible ? "text" : type}
          aria-describedby={hint ? `${inputId}-hint` : undefined}
          className={`${FIELD} ${secret ? "pr-11" : ""}`}
          {...props}
        />
        {secret && (
          <button type="button" onClick={() => setVisible(!visible)} aria-label={visible ? "Verberg wat je typt" : "Laat zien wat je typt"} aria-pressed={visible}
            className="absolute inset-y-0 right-0 flex w-10 items-center justify-center text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100">
            {visible ? <EyeOff size={16} /> : <Eye size={16} />}
          </button>
        )}
      </div>
      {hint && <p id={`${inputId}-hint`} className="mt-1 text-xs text-zinc-500">{hint}</p>}
    </div>
  );
}

export function Alert({ kind = "error", children }: { kind?: "error" | "success" | "info"; children: React.ReactNode }) {
  const styles = {
    error: "border-red-300 bg-red-50 text-red-800 dark:border-red-900 dark:bg-red-950/50 dark:text-red-300",
    success: "border-green-300 bg-green-50 text-green-800 dark:border-green-900 dark:bg-green-950/50 dark:text-green-300",
    info: "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200",
  }[kind];
  return <div role={kind === "error" ? "alert" : "status"} className={`rounded-md border px-3 py-2 text-sm ${styles}`}>{children}</div>;
}

export function Select({ label, children, id, ...props }:
  React.SelectHTMLAttributes<HTMLSelectElement> & { label?: string }) {
  const auto = useId();
  const selectId = id ?? auto;
  const el = (
    <select
      id={selectId}
      className={FIELD}
      {...props}
    >
      {children}
    </select>
  );
  if (!label) return el;
  return (
    <div className="block">
      <label htmlFor={selectId} className="mb-1 block text-sm font-medium">{label}</label>
      {el}
    </div>
  );
}

export function Textarea({ label, id, ...props }: React.TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string }) {
  const auto = useId();
  const length = typeof props.value === "string" ? props.value.length : 0;
  const nearlyFull = props.maxLength !== undefined && length > props.maxLength * 0.8;
  const areaId = id ?? auto;
  return (
    <div className="block">
      <label htmlFor={areaId} className="mb-1 block text-sm font-medium">{label}</label>
      <textarea
        id={areaId}
        rows={3}
        className={FIELD}
        {...props}
      />
      {nearlyFull && <p className="mt-1 text-right text-xs text-zinc-500" role="status">Nog {props.maxLength! - length} tekens</p>}
    </div>
  );
}

/** The buttons at the end of a long form stay in view, also on a phone. */
export function FormActions({ children }: { children: React.ReactNode }) {
  return (
    <div className="sticky bottom-0 -mx-4 -mb-4 flex justify-end gap-2 rounded-b-xl border-t border-zinc-200 bg-white px-4 py-3 sm:-mx-5 sm:-mb-5 sm:px-5 dark:border-zinc-800 dark:bg-zinc-900">
      {children}
    </div>
  );
}

/** A card you can fold away. Remembers per device whether it was open. */
export function FoldCard({ name, title, subtitle, icon, startOpen = false, children, id }: {
  name: string; title: string; subtitle?: string; icon?: React.ReactNode; startOpen?: boolean; children: React.ReactNode; id?: string;
}) {
  const key = `lt-open:${name}`;
  const [open, setOpen] = useState(() => {
    try { return (localStorage.getItem(key) ?? (startOpen ? "1" : "0")) === "1"; } catch { return startOpen; }
  });
  return (
    <details id={id} open={open} onToggle={(e) => {
      const now = e.currentTarget.open;
      if (now === open) return;
      setOpen(now);
      try { localStorage.setItem(key, now ? "1" : "0"); } catch { /* private mode */ }
    }} className="group min-w-0 scroll-mt-20 rounded-xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900">
      <summary className="flex cursor-pointer list-none items-start gap-3 p-4 sm:p-5 [&::-webkit-details-marker]:hidden">
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-semibold">{title}</span>
          {subtitle && <span className="mt-0.5 block text-xs text-zinc-500">{subtitle}</span>}
        </span>
        {icon}
        <ChevronDown size={18} aria-hidden className="shrink-0 text-zinc-500 transition group-open:rotate-180" />
      </summary>
      <div className="px-4 pb-4 sm:px-5 sm:pb-5">{children}</div>
    </details>
  );
}

export function Checkbox({ label, hint, ...props }: React.InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: string }) {
  return (
    <label className="flex items-start gap-2 text-sm">
      <input type="checkbox" className="mt-0.5 h-4 w-4 accent-blue-600" {...props} />
      <span>
        {label}
        {hint && <span className="block text-xs text-zinc-500">{hint}</span>}
      </span>
    </label>
  );
}

const BADGE_TONES = {
  gray: "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300",
  blue: "bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300",
  green: "bg-green-100 text-green-800 dark:bg-green-900/40 dark:text-green-300",
  amber: "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300",
  red: "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300",
} as const;

export function Badge({ tone = "gray", children, title }: { tone?: keyof typeof BADGE_TONES; children: React.ReactNode; title?: string }) {
  return (
    <span title={title} className={`inline-flex items-center gap-1 whitespace-nowrap rounded px-1.5 py-0.5 text-[11px] font-medium ${BADGE_TONES[tone]}`}>
      {children}
    </span>
  );
}

export function PageHeader({ title, description, actions }: { title: string; description?: string; actions?: React.ReactNode }) {
  useEffect(() => {
    const before = document.title;
    document.title = `${title} · LootTracker`;
    return () => { document.title = before; };
  }, [title]);
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold">{title}</h1>
        {description && <p className="mt-0.5 max-w-2xl text-sm text-zinc-500">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}
