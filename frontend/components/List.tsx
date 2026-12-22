"use client";

import { useState } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, Check, Copy, Download, Search, X } from "lucide-react";
import { Button, Select } from "@/components/ui";
import { toast } from "@/lib/feedback";
import { downloadCsv, type CsvColumn, type Sort } from "@/lib/list";

/** A column title you can click to sort the table. */
export function SortTh({ by, sort, right = false, children }: { by: string; sort: Sort; right?: boolean; children: string }) {
  const active = sort.by === by;
  const Icon = !active ? ArrowUpDown : sort.down ? ArrowDown : ArrowUp;
  return (
    <th className={right ? "text-right" : ""} aria-sort={!active ? "none" : sort.down ? "descending" : "ascending"}>
      <button type="button" onClick={() => sort.toggle(by)} title={`Sorteer op ${children.toLowerCase()}`}
        className={`inline-flex items-center gap-1 uppercase tracking-wide hover:text-zinc-900 dark:hover:text-zinc-100 ${active ? "text-zinc-900 dark:text-zinc-100" : ""}`}>
        {children}<Icon size={12} aria-hidden className={active ? "" : "opacity-40"} />
      </button>
    </th>
  );
}

/** The same sorting on a phone, where the column titles are not on the screen. */
export function SortSelect({ sort, options }: { sort: Sort; options: [by: string, down: boolean, label: string][] }) {
  return (
    <div className="min-w-36 flex-1 sm:hidden">
      <Select aria-label="Sorteren" value={sort.by ? `${sort.by}:${sort.down}` : ""} onChange={(e) => {
        const [by, down] = e.target.value.split(":");
        sort.set(by || null, down === "true");
      }}>
        <option value="">Standaard volgorde</option>
        {sort.by && !options.some(([by, down]) => by === sort.by && down === sort.down) && <option value={`${sort.by}:${sort.down}`}>Eigen volgorde</option>}
        {options.map(([by, down, label]) => <option key={label} value={`${by}:${down}`}>{label}</option>)}
      </Select>
    </div>
  );
}

export function SearchBox({ value, onChange, placeholder = "Zoeken…", label = "Zoeken", className = "" }: {
  value: string; onChange: (v: string) => void; placeholder?: string; label?: string; className?: string;
}) {
  return (
    <div className={`relative min-w-0 ${className}`}>
      <Search size={15} aria-hidden className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-zinc-400" />
      <input type="text" inputMode="search" enterKeyHint="search" data-page-search aria-label={label} placeholder={placeholder} value={value} maxLength={100}
        onChange={(e) => onChange(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape" && value) { e.stopPropagation(); onChange(""); } }}
        className="w-full rounded-md border border-zinc-300 bg-white py-2 pl-9 pr-9 text-base outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20 sm:text-sm dark:border-zinc-700 dark:bg-zinc-950" />
      {value && <button type="button" aria-label="Zoekwoord wissen" onClick={() => onChange("")} className="absolute inset-y-0 right-0 flex w-9 items-center justify-center text-zinc-500"><X size={15} /></button>}
    </div>
  );
}

/** Downloads what is on the screen now, with the same filters and order. */
export function ExportButton<T>({ name, rows, columns }: { name: string; rows: T[]; columns: CsvColumn<T>[] }) {
  return (
    <Button variant="secondary" disabled={!rows.length} title="Download deze lijst voor Excel" className="flex w-fit items-center gap-1.5"
      onClick={() => { downloadCsv(name, rows, columns); toast(`${rows.length} ${rows.length === 1 ? "regel" : "regels"} gedownload.`); }}>
      <Download size={15} aria-hidden /> Excel
    </Button>
  );
}

export function CopyButton({ text, what }: { text: string; what: string }) {
  const [done, setDone] = useState(false);
  return (
    <button type="button" aria-label={`${what} kopiëren`} title={`${what} kopiëren`} className="inline-flex rounded p-1 align-middle text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-100"
      onClick={(e) => {
        e.stopPropagation();
        navigator.clipboard.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1500); })
          .catch(() => toast("Kopiëren mag niet van je browser.", "error"));
      }}>
      {done ? <Check size={13} className="text-green-600" /> : <Copy size={13} />}
    </button>
  );
}

/** Links to the parts of a long page. */
export function SectionLinks({ items }: { items: [id: string, label: string][] }) {
  return (
    <nav aria-label="Onderdelen van deze pagina" className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 sm:mx-0 sm:flex-wrap sm:px-0">
      {items.map(([id, label]) => (
        <a key={id} href={`#${id}`} className="shrink-0 rounded-full border border-zinc-300 bg-white px-3 py-1.5 text-sm hover:bg-zinc-100 dark:border-zinc-700 dark:bg-zinc-900 dark:hover:bg-zinc-800">{label}</a>
      ))}
    </nav>
  );
}

export function FilterSummary({ shown, total, one, many, clear }: { shown: number; total: number; one: string; many: string; clear?: () => void }) {
  return (
    <p className="flex flex-wrap items-center gap-3 text-xs text-zinc-500" role="status">
      {shown === total ? `${total} ${total === 1 ? one : many}` : `${shown} van ${total} ${many}`}
      {clear && <button type="button" onClick={clear} className="font-medium text-blue-600 hover:underline dark:text-blue-400">Filters wissen</button>}
    </p>
  );
}
