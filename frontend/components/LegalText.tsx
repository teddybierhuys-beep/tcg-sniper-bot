"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";

/** Shows one of the legal texts (written as simple Markdown on the server). */
export function LegalText({ name }: { name: "voorwaarden" | "privacy" | "verwerkersovereenkomst" }) {
  const [doc, setDoc] = useState<{ markdown: string; draft: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<{ markdown: string; draft: boolean }>(`/api/legal/${name}`).then(setDoc).catch((e: Error) => setError(e.message));
  }, [name]);

  return (
    <div className="mx-auto max-w-2xl space-y-3 p-6 text-sm leading-relaxed">
      <div className="flex justify-between gap-4 print:hidden">
        <Link href="/login" className="text-blue-600 hover:underline dark:text-blue-400">← Terug</Link>
        <button type="button" onClick={() => window.print()} className="text-blue-600 hover:underline dark:text-blue-400">Opslaan als PDF of printen</button>
      </div>
      {doc?.draft && (
        <p className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
          Dit is nog een concept: de bedrijfsgegevens worden nog ingevuld.
        </p>
      )}
      {error && <p className="text-red-600">{error}</p>}
      {doc === null && !error && <p className="text-zinc-500">Laden…</p>}
      {doc && render(doc.markdown)}
    </div>
  );
}

function inline(text: string) {
  // **bold** only; everything else is plain text (no HTML from the server is ever rendered).
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") ? <b key={i}>{part.slice(2, -2)}</b> : <span key={i}>{part}</span>);
}

function render(md: string) {
  const blocks: React.ReactNode[] = [];
  const lines = md.split("\n");
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.startsWith("# ")) blocks.push(<h1 key={i} className="text-2xl font-bold">{line.slice(2)}</h1>);
    else if (line.startsWith("## ")) blocks.push(<h2 key={i} className="pt-3 text-lg font-semibold">{line.slice(3)}</h2>);
    else if (line.startsWith("> ")) blocks.push(
      <p key={i} className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">{inline(line.slice(2))}</p>);
    else if (line.startsWith("- ")) {
      const items: string[] = [];
      while (i < lines.length && lines[i].startsWith("- ")) items.push(lines[i++].slice(2));
      i--;
      blocks.push(<ul key={i} className="list-disc space-y-1 pl-5">{items.map((t, j) => <li key={j}>{inline(t)}</li>)}</ul>);
    } else if (line.startsWith("| ")) {
      const rows: string[][] = [];
      while (i < lines.length && lines[i].startsWith("| ")) {
        if (!/^\|\s*-/.test(lines[i])) rows.push(lines[i].split("|").slice(1, -1).map((c) => c.trim()));
        i++;
      }
      i--;
      blocks.push(
        <div key={i} className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <tbody>{rows.map((r, j) => (
              <tr key={j} className="border-b border-zinc-200 dark:border-zinc-800">
                {r.map((c, k) => j === 0 ? <th key={k} className="p-2 font-semibold">{c}</th> : <td key={k} className="p-2 align-top">{inline(c)}</td>)}
              </tr>))}
            </tbody>
          </table>
        </div>);
    } else if (line.trim()) blocks.push(<p key={i}>{inline(line)}</p>);
  }
  return blocks;
}
