"use client";

import { useState } from "react";
import { FileSpreadsheet, FileText } from "lucide-react";
import { Alert, Button } from "@/components/ui";
import { ApiError } from "@/lib/api";

type Kind = "xlsx" | "docx";

async function download(kind: Kind) {
  const res = await fetch(`/api/account/export/${kind}`, { credentials: "same-origin", cache: "no-store" });
  if (!res.ok) {
    throw new ApiError(res.status, res.status === 429
      ? "Je hebt net al een paar keer gedownload. Wacht een minuut en probeer het opnieuw."
      : "Downloaden is niet gelukt. Probeer het zo nog eens.");
  }
  const name = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") ?? "")?.[1] ?? `administratie.${kind}`;
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);   // Safari still needs the address just after the click
}

/** The two buttons to take the whole administration along, as Excel (everything) and Word (to read or print). */
export function AdministrationDownload() {
  const [busy, setBusy] = useState<Kind | null>(null);
  const [done, setDone] = useState<Kind[]>([]);
  const [error, setError] = useState<string | null>(null);

  async function run(kind: Kind) {
    setBusy(kind);
    setError(null);
    try {
      await download(kind);
      setDone((d) => [...d.filter((k) => k !== kind), kind]);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Downloaden is niet gelukt. Probeer het zo nog eens.");
    } finally {
      setBusy(null);
    }
  }

  const label = (kind: Kind, name: string) =>
    busy === kind ? "Bestand maken…" : done.includes(kind) ? `${name} gedownload ✓` : `Download ${name}`;

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="secondary" disabled={busy !== null} onClick={() => void run("xlsx")}>
          <span className="flex items-center gap-2"><FileSpreadsheet size={16} aria-hidden /> {label("xlsx", "Excel")}</span>
        </Button>
        <Button type="button" variant="secondary" disabled={busy !== null} onClick={() => void run("docx")}>
          <span className="flex items-center gap-2"><FileText size={16} aria-hidden /> {label("docx", "Word")}</span>
        </Button>
      </div>
      <p className="text-xs text-zinc-500">
        In Excel staat alles: inkoop, verkopen, winst, voorraad, leveranciers en de rest. Word is een overzicht om te lezen of te printen.
      </p>
      {error && <Alert>{error}</Alert>}
    </div>
  );
}
