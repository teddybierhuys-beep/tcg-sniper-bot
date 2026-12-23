"use client";

import { useEffect, useId, useState } from "react";
import { Bell, Check, ClipboardPaste, ExternalLink } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { Alert, Badge, Button, Checkbox, Input, Select } from "@/components/ui";
import { api, eurosToCents } from "@/lib/api";
import { followedSomething, hasLink } from "@/lib/follow";
import { LANGUAGES, type FollowItem, type FollowResult, type SearchResult } from "@/lib/types";
import { useApi, useSettled } from "@/lib/useApi";

type Row = FollowItem & { typedName: string; terms: boolean; max: string; price: string; busy?: boolean; error?: string; done?: string };

const STATE: Record<FollowItem["state"], { text: string; tone: "green" | "amber" | "gray" }> = {
  automatic: { text: "automatisch", tone: "green" },
  stopped: { text: "controle staat stil", tone: "amber" },
  manual: { text: "nog niet automatisch", tone: "amber" },
  refused: { text: "alleen zelf kijken", tone: "amber" },
  unknown: { text: "nieuwe winkel", tone: "amber" },
};

const message = (e: unknown) => (e instanceof Error ? e.message : "Er ging iets mis");
const host = (url: string) => new URL(url).hostname.replace(/^www\./, "");
/** Without a shop there is nothing to follow; the app owner can add the shop in the same step. */
const canFollow = (r: Row) => !r.done && !r.followed_as && r.typedName.trim().length >= 2 && (r.state !== "unknown" || r.can_enable);

function doneText(r: FollowResult): string {
  if (r.already) return `${r.product} werd al gevolgd bij ${r.shop}.`;
  const auto = r.state === "automatic";
  const what = r.replaced ? `De link van ${r.product} bij ${r.shop} is vervangen door deze.` : `${r.product} ${auto ? "wordt gevolgd" : "is bewaard"} bij ${r.shop}.`;
  return `${what} ${auto ? "De eerste controle is binnen enkele minuten." : r.explanation}`;
}

function AskForShop({ url }: { url: string }) {
  const [sent, setSent] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (sent) return <p className="text-sm text-zinc-500" role="status">{sent}</p>;
  return (
    <Button type="button" variant="secondary" disabled={busy} onClick={async () => {
      setBusy(true);
      try {
        await api("/api/feedback", { method: "POST", body: JSON.stringify({ kind: "idea", message: `Graag deze winkel toevoegen: ${host(url)}\n${url}`, page: "/volgen" }) });
        setSent("Je aanvraag is verstuurd.");
      } catch (e) { setSent(message(e)); } finally { setBusy(false); }
    }}>Vraag deze winkel aan</Button>
  );
}

function LinkRow({ row, single, change, follow }: { row: Row; single: boolean; change: (part: Partial<Row>) => void; follow: () => void }) {
  if (row.done || row.followed_as) {
    return (
      <li className="flex items-start gap-2 rounded-lg border border-green-300 bg-green-50 p-3 text-sm dark:border-green-900 dark:bg-green-950/30" role="status">
        <Check size={18} className="mt-0.5 shrink-0 text-green-700 dark:text-green-400" aria-hidden />
        <span className="min-w-0 break-words">{row.done ?? `Je volgt dit al: ${row.followed_as}.`}</span>
      </li>
    );
  }
  const blocked = row.state === "unknown" && !row.can_enable;
  return (
    <li className="space-y-3 rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-medium">{row.shop ?? host(row.url)}</span>
        <Badge tone={STATE[row.state].tone}>{STATE[row.state].text}</Badge>
        <a href={row.url} target="_blank" rel="noopener noreferrer" className="ml-auto inline-flex items-center gap-1 py-1 text-blue-600 hover:underline dark:text-blue-400">
          Bekijk <ExternalLink size={13} aria-hidden />
        </a>
      </div>
      {blocked ? (
        <>
          <p className="text-sm text-zinc-500">Deze winkel zit nog niet in de app, dus dit product kun je nog niet volgen.</p>
          <AskForShop url={row.url} />
        </>
      ) : (
        <>
          <Input label="Naam van het product" value={row.typedName} maxLength={200} onChange={(e) => change({ typedName: e.target.value })}
            placeholder="Bijv. Prismatic Evolutions ETB" hint={row.name ? undefined : "De naam staat niet in de link. Typ hem zelf."} />
          {row.can_enable ? (
            <Checkbox label={`Automatisch controleren: ik heb de voorwaarden van ${row.shop ?? host(row.url)} gelezen en het mag`} checked={row.terms}
              onChange={(e) => change({ terms: e.target.checked })}
              hint="Zonder vinkje bewaart de app alleen de link en krijg je geen meldingen. Dit hoef je per winkel maar één keer te doen." />
          ) : row.state !== "automatic" && <p className="text-sm text-amber-800 dark:text-amber-300">{row.explanation}</p>}
          <details className="text-sm">
            <summary className="cursor-pointer py-1 text-zinc-500">Meer opties</summary>
            <div className="mt-2 grid gap-3 sm:grid-cols-3">
              <Select label="Taal van de kaarten" value={row.language} onChange={(e) => change({ language: e.target.value })}>
                {LANGUAGES.map((l) => <option key={l}>{l}</option>)}
              </Select>
              <Input label="Max per klant" type="number" min={1} max={1000} value={row.max} onChange={(e) => change({ max: e.target.value })} />
              <Input label="Verkoopprijs (€)" inputMode="decimal" value={row.price} onChange={(e) => change({ price: e.target.value })} />
            </div>
          </details>
          {row.error && <Alert>{row.error}</Alert>}
          <Button type="button" variant={single ? "primary" : "secondary"} disabled={row.busy || !canFollow(row)} onClick={follow}
            className={single ? "flex w-full items-center justify-center gap-2 py-3! text-base!" : ""}>
            {single && <Bell size={18} aria-hidden />} {row.busy ? "Bezig…" : "Volgen"}
          </Button>
        </>
      )}
    </li>
  );
}

/** One page found by name: one press and it is followed. */
function PageRow({ name, shop, url, productId }: { name: string; shop: string; url: string; productId?: number }) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ kind: "success" | "error"; text: string } | null>(null);
  return (
    <li className="space-y-2 py-2 text-sm">
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0"><div className="break-words font-medium">{name}</div><div className="text-xs text-zinc-500">{shop}</div></div>
        {result?.kind !== "success" && (
          <Button type="button" disabled={busy} aria-label={`${name} volgen bij ${shop}`} onClick={async () => {
            setBusy(true);
            try {
              const r = await api<FollowResult>("/api/simple/watch", { method: "POST", body: JSON.stringify({ url, product_id: productId ?? null }) });
              setResult({ kind: "success", text: doneText(r) });
              followedSomething();
            } catch (e) { setResult({ kind: "error", text: message(e) }); } finally { setBusy(false); }
          }}>{busy ? "Bezig…" : "Volgen"}</Button>
        )}
      </div>
      {result && <Alert kind={result.kind}>{result.text}</Alert>}
    </li>
  );
}

function ByName({ query }: { query: string }) {
  const { data, error } = useApi<SearchResult>(query.length >= 2 ? `/api/search?q=${encodeURIComponent(query.slice(0, 200))}` : null);
  if (query.length < 2) return null;
  if (error) return <Alert>{error}</Alert>;
  if (!data) return <p className="text-sm text-zinc-500" role="status">Zoeken…</p>;
  const known = data.products.flatMap((p) => p.available.map((a) => ({ ...a, id: p.id, name: p.name })));
  const followed = data.products.filter((p) => p.shops.length > 0);
  return (
    <div aria-live="polite" className="space-y-2">
      {known.length + data.pages.length > 0 && (
        <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
          {known.map((k) => <PageRow key={`${k.id}-${k.url}`} name={k.name} shop={k.shop} url={k.url} productId={k.id} />)}
          {data.pages.filter((p) => !known.some((k) => k.url === p.url)).map((p) => <PageRow key={p.url} name={p.name} shop={p.shop} url={p.url} />)}
        </ul>
      )}
      {followed.length > 0 && <p className="text-sm text-zinc-500">Volg je al: {followed.map((p) => `${p.name} (${p.shops.map((s) => s.shop).join(", ")})`).join("; ")}.</p>}
      <p className="text-sm text-zinc-500">
        {known.length + data.pages.length > 0 ? "Staat het er niet bij?" : followed.length > 0 ? "Ook bij een andere winkel volgen?" : "Geen winkelpagina gevonden met deze naam."} Open het product in de webshop, kopieer de link en plak die hierboven.
      </p>
    </div>
  );
}

/** Follow a product with as little work as possible: paste a link (or several), or type a name.
 *  The app finds the shop, the name and the language. */
export function FollowBox({ initial = "" }: { initial?: string }) {
  const { status } = useAuth();
  const id = useId();   // the window can be open on top of the start page, which has the same box
  const [text, setText] = useState(initial);
  const [rows, setRows] = useState<Row[] | null>(null);
  const [skipped, setSkipped] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [allBusy, setAllBusy] = useState(false);
  const settled = useSettled(text.trim());
  const links = hasLink(settled);
  // Reading the clipboard needs https and a browser that allows it; otherwise pasting by hand still works.
  const [canPaste, setCanPaste] = useState(false);
  // eslint-disable-next-line react-hooks/set-state-in-effect -- only known in the browser
  useEffect(() => { setCanPaste(typeof navigator.clipboard?.readText === "function"); }, []);

  useEffect(() => {
    /* eslint-disable react-hooks/set-state-in-effect -- the old answer no longer fits the text */
    setRows(null);
    setError(null);
    /* eslint-enable react-hooks/set-state-in-effect */
    if (!links) return;
    let current = true;
    api<{ items: FollowItem[]; skipped: number }>("/api/follow/preview", { method: "POST", body: JSON.stringify({ text: settled.slice(0, 20_000) }) })
      .then((r) => {
        if (!current) return;
        setSkipped(r.skipped);
        setRows(r.items.map((i) => ({ ...i, typedName: i.name ?? "", terms: false, max: "", price: "" })));
      })
      .catch((e) => { if (current) setError(message(e)); });
    return () => { current = false; };
  }, [settled, links]);

  const change = (url: string, part: Partial<Row>) => setRows((old) => old?.map((r) => (r.url === url ? { ...r, ...part } : r)) ?? null);

  async function follow(row: Row) {
    const price = eurosToCents(row.price);
    if (Number.isNaN(price)) return change(row.url, { error: "De verkoopprijs klopt niet. Typ hem zoals 64,99." });
    change(row.url, { busy: true, error: undefined });
    try {
      if (row.can_enable && (row.state === "unknown" || row.terms)) {
        await api("/api/follow/shop", { method: "POST", body: JSON.stringify({ url: row.url, terms_checked: row.terms }) });
      }
      const r = await api<FollowResult>("/api/simple/watch", { method: "POST", body: JSON.stringify({
        url: row.url, name: row.typedName.trim(), language: row.language, max_per_order: row.max ? Number(row.max) : null, expected_price_cents: price,
      }) });
      change(row.url, { busy: false, done: doneText(r) });
      followedSomething();
    } catch (e) {
      change(row.url, { busy: false, error: message(e) });
    }
  }

  const open = rows?.filter(canFollow) ?? [];
  const finished = rows && rows.length > 0 && rows.every((r) => r.done || r.followed_as);

  return (
    <div className="space-y-4">
      <div>
        <label htmlFor={id} className="mb-1 block text-sm font-medium">Plak de link van het product, of typ de naam</label>
        <textarea id={id} rows={2} value={text} onChange={(e) => setText(e.target.value)} placeholder="https://www.intertoys.nl/…" maxLength={20_000}
          className="w-full rounded-md border border-zinc-300 bg-white px-3 py-2 text-base outline-none focus:border-blue-500 focus:ring-2 focus:ring-blue-500/20 dark:border-zinc-700 dark:bg-zinc-950" />
        <div className="mt-2 flex flex-wrap items-center gap-2">
          {canPaste && !text && (
            <Button type="button" variant="secondary" className="flex items-center gap-1.5" onClick={async () => {
              try {
                const copied = (await navigator.clipboard.readText()).trim();
                if (copied) setText(copied); else setError("Je hebt nog niets gekopieerd.");
              } catch { setError("Plakken met de knop mag niet van je browser. Houd het vak ingedrukt en kies Plakken."); }
            }}><ClipboardPaste size={16} aria-hidden /> Plakken</Button>
          )}
          {text
            ? <Button type="button" variant="secondary" onClick={() => setText("")}>{finished ? "Nog een product" : "Leegmaken"}</Button>
            : <p className="text-xs text-zinc-500">Meer links tegelijk mag ook.</p>}
        </div>
      </div>
      {error && <Alert>{error}</Alert>}
      {links && !rows && !error && <p className="text-sm text-zinc-500" role="status">Link bekijken…</p>}
      {rows?.length === 0 && <Alert>Hier zit geen bruikbare link in. Kopieer de link uit de adresbalk van de webshop.</Alert>}
      {rows && rows.length > 0 && (
        <>
          {rows.length > 1 && open.length > 1 && (
            <Button type="button" className="w-full py-3! text-base!" disabled={allBusy} onClick={async () => {
              setAllBusy(true);
              for (const row of open) await follow(row);   // one by one: two links can be of the same new shop
              setAllBusy(false);
            }}>{allBusy ? "Bezig…" : `Alle ${open.length} volgen`}</Button>
          )}
          <ul className="space-y-3">
            {rows.map((r) => <LinkRow key={r.url} row={r} single={rows.length === 1} change={(part) => change(r.url, part)} follow={() => void follow(r)} />)}
          </ul>
          {skipped > 0 && <Alert kind="info">Je kunt {rows.length} links tegelijk toevoegen. De laatste {skipped} {skipped === 1 ? "is" : "zijn"} overgeslagen.</Alert>}
        </>
      )}
      {!links && settled && text && <ByName key={settled} query={settled} />}
      {!status?.simple_mode && <p className="text-xs text-zinc-500">Doelprijs, set of EAN toevoegen? Dat kan later bij Producten.</p>}
    </div>
  );
}
