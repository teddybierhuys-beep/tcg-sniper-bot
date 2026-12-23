"use client";

import { useEffect, useState } from "react";
import { ExternalLink, Link2, RefreshCw } from "lucide-react";
import { Alert, Badge, Button, Card, EmptyState, Input, Select, Table } from "@/components/ui";
import { api, formatMoney, timeAgo } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { confirmAction } from "@/lib/feedback";

type Item = {
  id: number; title: string; quantity: number; unit_price_cents: number; currency: string; fees_cents: number;
  state: "booked" | "waiting" | "needs_link" | "no_stock" | "cancelled" | "other_currency";
  order_status: string; transaction_type: string | null; ordered_at: string | null; order_url: string | null;
  product: string | null; link_key: string;
};
type Listing = {
  id: number; title: string; variant: string | null; sku: string | null; price_cents: number | null; cost_cents: number | null;
  currency: string | null; available_quantity: number; url: string | null; link_key: string; product: string | null;
};
type WhatnotState = {
  connected: boolean; token_hint: string | null; last_sync_at: string | null; last_error: string | null; syncing: boolean;
  booked_sales: number; listings: Listing[]; listed_units: number; open_items: Item[]; recent: Item[];
  products: { id: number; name: string }[];
};

const STATE_TEXT: Record<Item["state"], { text: string; tone: "green" | "amber" | "red" | "gray" }> = {
  booked: { text: "In voorraad verwerkt", tone: "green" },
  waiting: { text: "Nog niet betaald", tone: "gray" },
  needs_link: { text: "Welk product?", tone: "amber" },
  no_stock: { text: "Geen inkoop gevonden", tone: "amber" },
  cancelled: { text: "Geannuleerd", tone: "gray" },
  other_currency: { text: "Andere munt", tone: "red" },
};

const DEVELOPER_PAGE = "https://www.whatnot.com/dashboard/developer?tab=tokens";

function Steps() {
  return (
    <details className="text-sm"><summary className="cursor-pointer font-medium text-blue-600 dark:text-blue-400">Zo kom je aan een sleutel (6 stappen, 3 minuten)</summary>
    <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm">
      <li>Log op je computer in op <b>whatnot.com</b> met je verkopersaccount (de eigenaar van het account, niet een moderator).</li>
      <li>
        Open de pagina voor sleutels:{" "}
        <a className="inline-flex items-center gap-1 font-semibold text-blue-600 underline" href={DEVELOPER_PAGE} target="_blank" rel="noopener noreferrer">
          Whatnot → Developer → Personal access tokens <ExternalLink size={14} aria-hidden />
        </a>
      </li>
      <li>Maak een nieuwe sleutel (token). Naam: <b>LootTracker</b>. Verloopt na: <b>90 dagen</b> (of nooit).</li>
      <li>Zet alleen deze twee rechten aan: <b>read:orders</b> en <b>read:inventory</b>. Niets met &quot;write&quot;: de app hoeft niets te veranderen.</li>
      <li>Kopieer de sleutel. Hij begint met <code>wn_pat_tk_</code> en je ziet hem maar één keer.</li>
      <li>Plak hem hieronder en druk op <b>Koppelen</b>. Stuur de sleutel nooit via WhatsApp, mail of chat.</li>
    </ol></details>
  );
}

function ConnectForm({ onDone, again = false }: { onDone: () => void; again?: boolean }) {
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <form className="space-y-3" onSubmit={(e) => {
      e.preventDefault();
      setBusy(true);
      setError(null);
      api("/api/whatnot/connect", { method: "POST", body: JSON.stringify({ token: token.trim() }) })
        .then(() => { setToken(""); onDone(); })
        .catch((err) => setError(err instanceof Error ? err.message : "Koppelen lukte niet"))
        .finally(() => setBusy(false));
    }}>
      <Input label={again ? "Nieuwe Whatnot-sleutel" : "Whatnot-sleutel"} type="password" autoComplete="off" spellCheck={false}
        placeholder="wn_pat_tk_..." value={token} onChange={(e) => setToken(e.target.value)} required />
      <Button disabled={busy || token.trim().length < 12}>{busy ? "Controleren bij Whatnot…" : "Koppelen"}</Button>
      {error && <Alert>{error}</Alert>}
    </form>
  );
}

function LinkRow({ item, products, onDone }: { item: Item; products: WhatnotState["products"]; onDone: () => void }) {
  const [choice, setChoice] = useState("");
  const [name, setName] = useState(item.title);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);
  const canLink = item.state === "needs_link" || item.state === "no_stock";
  return (
    <li className="space-y-2 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-900 dark:bg-amber-950/30">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="font-medium">{item.quantity}× {item.title}</div>
          <div className="text-xs text-zinc-500">
            {formatMoney(item.unit_price_cents, item.currency)} · {timeAgo(item.ordered_at)}
            {item.product && ` · gekoppeld aan ${item.product}`}
          </div>
        </div>
        <Badge tone={STATE_TEXT[item.state].tone}>{STATE_TEXT[item.state].text}</Badge>
      </div>
      {item.state === "no_stock" && (
        <p className="text-xs">Voer de inkoop van <b>{item.product}</b> in bij &quot;Inkoop invoeren&quot;. Daarna wordt deze verkoop vanzelf verwerkt.</p>
      )}
      {item.state === "other_currency" && <p className="text-xs">Deze verkoop is niet in euro. Voer hem met de hand in als je hem wilt meetellen.</p>}
      {canLink && (
        <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => {
          e.preventDefault();
          setBusy(true);
          setMsg(null);
          api<{ product: string; booked: number }>("/api/whatnot/link", {
            method: "POST",
            body: JSON.stringify({ link_key: item.link_key, product_id: choice ? Number(choice) : null, product_name: choice ? null : name }),
          }).then((r) => {
            setMsg({ kind: "success", text: r.booked ? `Gekoppeld aan ${r.product}. ${r.booked} verkoop verwerkt.` : `Gekoppeld aan ${r.product}.` });
            onDone();
          }).catch((err) => setMsg({ kind: "error", text: err instanceof Error ? err.message : "Lukte niet" }))
            .finally(() => setBusy(false));
        }}>
          <div className="min-w-56 flex-1">
            <Select label={item.state === "no_stock" ? "Ander product kiezen?" : "Welk product uit je voorraad is dit?"} value={choice} onChange={(e) => setChoice(e.target.value)}>
              <option value="">Nieuw product (naam hiernaast)</option>
              {products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </Select>
          </div>
          {!choice && <div className="min-w-48 flex-1"><Input label="Naam" value={name} onChange={(e) => setName(e.target.value)} /></div>}
          <Button disabled={busy}>Onthouden</Button>
        </form>
      )}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
    </li>
  );
}

export function WhatnotCard({ onSynced }: { onSynced: () => void }) {
  const { data, error, reload } = useApi<WhatnotState>("/api/whatnot");
  const [action, setAction] = useState<string | null>(null);
  const syncing = data?.syncing ?? false;

  // While Whatnot is being read, look again every few seconds; refresh the rest of the page when it's done.
  useEffect(() => {
    if (!syncing) return;
    const t = setInterval(() => void reload(), 3000);
    return () => { clearInterval(t); onSynced(); };
  }, [syncing, reload, onSynced]);

  if (error) return <Alert>{error}</Alert>;
  if (!data) return null;

  if (!data.connected) {
    return (
      <Card title="Koppel Whatnot" subtitle="Dan komen je Whatnot-verkopen en je Whatnot-voorraad vanzelf in de app. Alleen lezen: de app verandert niets op Whatnot."
        action={<Link2 size={18} className="text-zinc-400" aria-hidden />}>
        <div className="space-y-4">
          <Steps />
          <ConnectForm onDone={() => void reload()} />
          <p className="text-xs text-zinc-500">
            Zie je op Whatnot geen &quot;Developer&quot;-pagina? Dan staat de Seller API nog niet aan voor je account. Vraag het aan via de
            support van Whatnot (&quot;I&apos;d like access to the Seller API&quot;). Je kunt verkopen tot die tijd met de hand invoeren.
          </p>
        </div>
      </Card>
    );
  }

  const sync = () => {
    setAction(null);
    api("/api/whatnot/sync", { method: "POST" }).then(() => reload()).catch((e) => setAction(e instanceof Error ? e.message : "Lukte niet"));
  };
  const disconnect = async () => {
    if (!(await confirmAction("Whatnot loskoppelen? Nieuwe verkopen komen dan niet meer vanzelf binnen. Wat al verwerkt is, blijft staan.", { yes: "Loskoppelen" }))) return;
    api("/api/whatnot/connect", { method: "DELETE" }).then(() => reload()).catch((e) => setAction(e instanceof Error ? e.message : "Lukte niet"));
  };

  return (
    <Card title="Whatnot" subtitle={`Gekoppeld (sleutel eindigt op …${data.token_hint}). Elk kwartier haalt de app nieuwe verkopen op.`}
      action={<Button variant="secondary" disabled={syncing} onClick={sync} className="flex items-center gap-2">
        <RefreshCw size={14} className={syncing ? "animate-spin" : ""} aria-hidden /> {syncing ? "Bezig…" : "Nu ophalen"}
      </Button>}>
      <div className="space-y-4">
        <div className="grid grid-cols-3 gap-3 text-center text-sm">
          <div><div className="text-2xl font-semibold">{data.booked_sales}</div><div className="text-zinc-500">verkopen verwerkt</div></div>
          <div><div className="text-2xl font-semibold">{data.listed_units}</div><div className="text-zinc-500">stuks op Whatnot</div></div>
          <div><div className="text-2xl font-semibold">{data.open_items.length}</div><div className="text-zinc-500">vragen</div></div>
        </div>
        <p className="text-xs text-zinc-500">
          {data.last_sync_at ? `Laatst opgehaald ${timeAgo(data.last_sync_at)}.` : "Wordt voor het eerst opgehaald…"}
          {" "}Whatnot-kosten zijn een schatting met je tarieven hieronder; je uitbetaling op Whatnot is de echte stand.
        </p>
        {data.last_error && (
          <div className="space-y-3">
            <Alert>{data.last_error}</Alert>
            <ConnectForm again onDone={() => void reload()} />
          </div>
        )}
        {action && <Alert>{action}</Alert>}

        {data.open_items.length > 0 && (
          <div>
            <h3 className="mb-2 font-medium">Even helpen</h3>
            <p className="mb-2 text-xs text-zinc-500">Deze verkopen kan de app nog niet aan je voorraad koppelen. Eén keer kiezen is genoeg: de app onthoudt het.</p>
            <ul className="space-y-2">
              {data.open_items.map((i) => <LinkRow key={i.id} item={i} products={data.products} onDone={() => { void reload(); onSynced(); }} />)}
            </ul>
          </div>
        )}

        <details>
          <summary className="cursor-pointer text-sm font-medium">Laatste Whatnot-verkopen ({data.recent.length})</summary>
          {data.recent.length === 0 ? <EmptyState>Nog geen verkopen gevonden in de laatste 90 dagen.</EmptyState> : (
            <Table>
              <thead><tr><th>Wat</th><th>Prijs</th><th>Kosten</th><th>Status</th></tr></thead>
              <tbody>{data.recent.map((i) => (
                <tr key={i.id}>
                  <td>{i.quantity}× {i.title}<div className="text-xs text-zinc-500">{timeAgo(i.ordered_at)}{i.transaction_type === "giveaway" && " · giveaway"}</div></td>
                  <td className="tabular-nums">{formatMoney(i.unit_price_cents, i.currency)}</td>
                  <td className="tabular-nums">{formatMoney(i.fees_cents, i.currency)}</td>
                  <td><Badge tone={STATE_TEXT[i.state].tone}>{STATE_TEXT[i.state].text}</Badge></td>
                </tr>
              ))}</tbody>
            </Table>
          )}
        </details>

        <details>
          <summary className="cursor-pointer text-sm font-medium">Wat staat er op Whatnot ({data.listings.length})</summary>
          {data.listings.length === 0 ? <EmptyState>Geen producten in je Whatnot-voorraad.</EmptyState> : (
            <Table>
              <thead><tr><th>Product</th><th>Stuks</th><th>Prijs</th><th>Inkoop (Whatnot)</th><th>In de app</th></tr></thead>
              <tbody>{data.listings.map((l) => (
                <tr key={l.id}>
                  <td>
                    {l.url ? <a className="underline" href={l.url} target="_blank" rel="noopener noreferrer">{l.title}</a> : l.title}
                    {(l.variant || l.sku) && <div className="text-xs text-zinc-500">{[l.variant, l.sku].filter(Boolean).join(" · ")}</div>}
                  </td>
                  <td className="tabular-nums">{l.available_quantity}</td>
                  <td className="tabular-nums">{l.price_cents === null ? "—" : formatMoney(l.price_cents, l.currency ?? "EUR")}</td>
                  <td className="tabular-nums">{l.cost_cents === null ? "—" : formatMoney(l.cost_cents, l.currency ?? "EUR")}</td>
                  <td className="text-xs">{l.product ?? <span className="text-zinc-500">nog niet gekoppeld</span>}</td>
                </tr>
              ))}</tbody>
            </Table>
          )}
        </details>

        <div className="text-right">
          <button type="button" className="text-xs text-zinc-500 underline" onClick={() => void disconnect()}>Whatnot ontkoppelen</button>
        </div>
      </div>
    </Card>
  );
}
