"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { parseTime } from "@/lib/api";

const KEEP = "lt-keep:";
const KEEP_OWNER = "lt-keep-owner";

/** Filters, drafts and answers belong to one login. Someone else on the same computer never sees them. */
export function forgetSaved(nextUser: string | null) {
  try {
    if (nextUser && sessionStorage.getItem(KEEP_OWNER) === nextUser) return;
    Object.keys(sessionStorage).filter((k) => k.startsWith(KEEP) || k === "lt-last-show" || k === KEEP_OWNER).forEach((k) => sessionStorage.removeItem(k));
    if (nextUser) sessionStorage.setItem(KEEP_OWNER, nextUser);
  } catch { /* private mode */ }
}

/** Like useState, but the choice (a filter, a tab) is still there when you come back to the page.
 *  Kept per browser tab, so it is gone after closing it. */
export function useSaved<T>(key: string, initial: T): [T, (value: T) => void] {
  const name = `${KEEP}${key}`;
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = sessionStorage.getItem(name);
      return raw === null ? initial : JSON.parse(raw) as T;
    } catch { return initial; }
  });
  const save = useCallback((next: T) => {
    setValue(next);
    try { sessionStorage.setItem(name, JSON.stringify(next)); } catch { /* private mode */ }
  }, [name]);
  return [value, save];
}

export type SortValue = string | number | null | undefined;
export type Sort = { by: string | null; down: boolean; toggle: (by: string) => void; set: (by: string | null, down: boolean) => void };

/** Sorts a list by the column someone picked. Unknown values always go last. Remembers the choice. */
export function useSort<T>(name: string, rows: T[], columns: Record<string, (row: T) => SortValue>): [T[], Sort] {
  const [{ by, down }, save] = useSaved<{ by: string | null; down: boolean }>(`sort:${name}`, { by: null, down: false });
  const sorted = useMemo(() => {
    const read = by ? columns[by] : undefined;
    if (!read) return rows;
    return [...rows].sort((a, b) => {
      const x = read(a), y = read(b);
      const noX = x === null || x === undefined, noY = y === null || y === undefined;
      if (noX || noY) return Number(noX) - Number(noY);
      const order = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), "nl", { numeric: true });
      return down ? -order : order;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the columns are the same functions on every render
  }, [rows, by, down]);
  // Numbers are mostly wanted from high to low, words from A to Z. A third click restores the old order.
  const toggle = (next: string) => {
    if (by !== next) {
      const example = rows.map(columns[next]).find((v) => v !== null && v !== undefined);
      save({ by: next, down: typeof example === "number" });
      return;
    }
    const firstDown = typeof rows.map(columns[next]).find((v) => v !== null && v !== undefined) === "number";
    save(down === firstDown ? { by, down: !down } : { by: null, down: false });
  };
  return [sorted, { by, down, toggle, set: (b, d) => save({ by: b, down: d }) }];
}

/** Lower case and without accents, so "pokemon" finds "Pokémon". */
export function plain(text: string): string {
  return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

/** True when every typed word appears somewhere in the given texts. */
export function matches(query: string, ...texts: (string | null | undefined)[]): boolean {
  const all = plain(texts.filter(Boolean).join(" "));
  return plain(query).split(/\s+/).filter(Boolean).every((word) => all.includes(word));
}

/** Scrolls to #part-of-page from a link once the page has loaded its data. */
export function useHashScroll(ready: boolean) {
  useEffect(() => {
    if (!ready || !window.location.hash) return;
    document.getElementById(decodeURIComponent(window.location.hash.slice(1)))?.scrollIntoView();
  }, [ready]);
}

export type CsvColumn<T> = [name: string, read: (row: T) => string | number | null | undefined];

/** One cell. Text that a spreadsheet would run as a formula gets a quote in front. */
export function csvCell(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "number") return String(value).replace(".", ",");
  const safe = /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
  return /[";\r\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
}

/** Downloads a list for Excel: semicolons and decimal commas, as a Dutch Excel expects. */
export function downloadCsv<T>(name: string, rows: T[], columns: CsvColumn<T>[]) {
  const lines = [columns.map(([title]) => csvCell(title)), ...rows.map((r) => columns.map(([, read]) => csvCell(read(r))))];
  const blob = new Blob([`\ufeff${lines.map((l) => l.join(";")).join("\r\n")}`], { type: "text/csv;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  const today = new Date();
  link.download = `loottracker-${name}-${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}

export const inEuros = (cents: number | null | undefined) => (cents === null || cents === undefined ? null : cents / 100);

/** "22-12-2026", which a Dutch Excel reads as a date and can sort. */
export function excelDate(iso: string): string {
  return parseTime(iso.length === 10 ? `${iso}T12:00:00` : iso).toLocaleDateString("nl-NL", { day: "2-digit", month: "2-digit", year: "numeric" });
}
