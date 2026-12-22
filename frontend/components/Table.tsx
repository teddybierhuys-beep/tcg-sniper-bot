"use client";

import { useEffect, useRef } from "react";

/** A table that turns into a list of cards on a phone, so nothing falls off the screen. Each cell
 *  gets its column name (from the header) as a label; see .stack-table in globals.css. */
export function Table({ children, label }: { children: React.ReactNode; label?: string }) {
  const table = useRef<HTMLTableElement>(null);
  useEffect(() => {
    const el = table.current;
    if (!el) return;
    const names = [...(el.tHead?.rows[0]?.cells ?? [])].map((c) => c.textContent?.trim() ?? "");
    // The title of a card is the first column with a name, or a first column without one that holds text.
    const first = el.tBodies[0]?.rows[0]?.cells[0];
    const title = !names[0] && first && !first.querySelector("button, input, svg") && first.textContent?.trim() ? 0 : names.findIndex(Boolean);
    for (const body of el.tBodies) for (const row of body.rows) {
      let column = 0;
      for (const cell of row.cells) {
        if (cell.colSpan > 1) cell.dataset.wide = "";
        else if (column === title) cell.dataset.title = "";
        else cell.dataset.label = names[column] ?? "";
        if (!names[column] && cell !== row.cells[0] && column !== title) cell.dataset.action = "";
        column += cell.colSpan;
      }
    }
  });
  return (
    <div className="stack-table overflow-x-auto rounded-xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900">
      <table ref={table} aria-label={label} className="w-full text-left text-sm [&_td]:px-3 [&_td]:py-2.5 [&_th]:px-3 [&_th]:py-2 [&_th]:text-xs [&_th]:font-medium [&_th]:uppercase [&_th]:tracking-wide [&_th]:text-zinc-500 [&_thead]:border-b [&_thead]:border-zinc-200 dark:[&_thead]:border-zinc-800 [&_tbody_tr]:border-b [&_tbody_tr]:border-zinc-100 dark:[&_tbody_tr]:border-zinc-800/70 [&_tbody_tr:last-child]:border-0">
        {children}
      </table>
    </div>
  );
}
