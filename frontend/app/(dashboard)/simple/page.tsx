"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Bell, ExternalLink, Rocket, ShoppingBag, Sparkles, Store, Zap } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { ProductFinder } from "@/components/products/ProductFinder";
import { WhatnotCard } from "@/components/simple/WhatnotCard";
import { Alert, Badge, Button, Card, Checkbox, DemoBadge, EmptyState, Input, LoadError, Loading, Select, Table, Amount } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatMoney, formatPct, parseTime, timeAgo } from "@/lib/api";
import { useApi, useAutoRefresh } from "@/lib/useApi";
import { toast } from "@/lib/feedback";
import { SearchBox, SectionLinks } from "@/components/List";
import { matches, useHashScroll } from "@/lib/list";
import { alertsChanged } from "@/components/Alerts";

type Fees = { commission_pct: number; processing_pct: number; processing_fixed_cents: number };
type IntertoysState = {
  exists: boolean; ready: boolean; state?: string; explanation: string; watched?: number; sitemap?: boolean;
  interval_minutes?: number; release_boost?: boolean; release_interval_minutes?: number; release_mode_until?: string | null;
  last_check_at?: string | null; last_error?: string | null; terms_checked_at?: string | null;
};
type StockItem = {
  lot_id: number; product: string; remaining: number; unit_cost_cents: number; break_even_cents: number | null;
  expected_price_cents: number | null; expected_profit_cents: number | null; supplier: string | null; is_demo: boolean;
};
type Home = {
  in_stock: { product_id: number; product: string; shop: string; url: string | null; status: string; price_cents: number | null;
    max_per_order: number | null; seen_at: string; is_demo: boolean }[];
  new_pages: { id: number; url: string; name: string; shop: string; first_seen_at: string }[];
  alerts: { id: number; title: string; body: string | null; url: string | null; created_at: string; is_demo: boolean }[];
  stock: StockItem[]; stock_units: number; stock_cost_cents: number;
  intertoys: IntertoysState;
  telegram: { bot_configured: boolean; my_chat_id: string | null };
  whatnot_fees: Fees; packaging_cents: number;
  products: { id: number; name: string }[];
};

/** Same maths as the server (app/services/whatnot.py). */
function whatnotCalc(buy: number, sell: number, fees: Fees, packaging: number) {
  const feeCents = Math.round(sell * fees.commission_pct / 100 + sell * fees.processing_pct / 100 + fees.processing_fixed_cents);
  const profit = sell - feeCents - packaging - buy;
  const keep = 1 - (fees.commission_pct + fees.processing_pct) / 100;
  const breakEven = keep > 0 ? Math.ceil((buy + packaging + fees.processing_fixed_cents) / keep) : null;
  return { feeCents, payout: sell - feeCents, profit, breakEven };
}

function useAction() {
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  async function run(action: () => Promise<string>) {
    setBusy(true);
    setMsg(null);
    try {
      setMsg({ kind: "success", text: await action() });
    } catch (e) {
      setMsg({ kind: "error", text: e instanceof Error ? e.message : "Er ging iets mis" });
    } finally {
      setBusy(false);
    }
  }
  return { msg, busy, run };
}

function BigLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer"
      className="inline-flex items-center justify-center gap-2 rounded-lg bg-green-600 px-4 py-3 text-base font-semibold text-white hover:bg-green-500">
      {children} <ExternalLink size={16} aria-hidden />
    </a>
  );
}

function IntertoysSetup({ state, onDone }: { state: IntertoysState; onDone: () => void }) {
  const [terms, setTerms] = useState(false);
  const { msg, busy, run } = useAction();
  return (
    <Card title="Intertoys klaarzetten" subtitle="Eén keer doen. Daarna kijkt de app zelf of producten op voorraad zijn.">
      <div className="space-y-3 text-sm">
        <p>
          De app leest alleen de openbare productpagina&apos;s (dat staat Intertoys toe in hun robots.txt) en wacht tussen
          elke pagina. Kopen doe je altijd zelf. Lees voor de zekerheid even de voorwaarden van Intertoys.
        </p>
        {state.exists && !state.ready && <p className="text-zinc-500">Nu: {state.explanation}</p>}
        <Checkbox label="Ik heb de voorwaarden van Intertoys gecheckt en automatisch meekijken mag" checked={terms}
          onChange={(e) => setTerms(e.target.checked)} />
        <Button disabled={busy || !terms} onClick={() => void run(async () => {
          await api("/api/simple/intertoys/setup", { method: "POST", body: JSON.stringify({ terms_checked: true }) });
          onDone();
          return "Intertoys staat klaar. Voeg hieronder de producten toe die je wilt volgen.";
        })}>Intertoys aanzetten</Button>
        {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      </div>
    </Card>
  );
}

function WatchLink({ onDone, initialUrl = "" }: { onDone: () => void; initialUrl?: string }) {
  const [url, setUrl] = useState(initialUrl);
  const [max, setMax] = useState("");
  const [price, setPrice] = useState("");
  const { msg, busy, run } = useAction();
  return (
    <form className="space-y-3" onSubmit={(e) => {
      e.preventDefault();
      void run(async () => {
        const expected = eurosToCents(price);
        if (Number.isNaN(expected)) throw new Error("Verkoopprijs klopt niet, bijvoorbeeld 64,99");
        const r = await api<{ product: string; shop: string; already: boolean }>("/api/simple/watch", {
          method: "POST",
          body: JSON.stringify({ url: url.trim(), max_per_order: max ? Number(max) : null, expected_price_cents: expected }),
        });
        setUrl(""); setMax(""); setPrice("");
        onDone();
        return r.already ? `${r.product} werd al gevolgd.` : `${r.product} wordt nu gevolgd bij ${r.shop}.`;
      });
    }}>
      <Input label="Link naar het product (bijv. van intertoys.nl)" placeholder="https://www.intertoys.nl/..." value={url}
        onChange={(e) => setUrl(e.target.value)} required />
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Max per klant (als de winkel dat zegt)" type="number" min={1} value={max} onChange={(e) => setMax(e.target.value)} />
        <Input label="Verwachte Whatnot-prijs (€, mag leeg)" inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} />
      </div>
      <Button disabled={busy || !url}>Volgen</Button>
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
    </form>
  );
}

function WhatnotCalculator({ fees, packaging }: { fees: Fees; packaging: number }) {
  const [buy, setBuy] = useState("");
  const [sell, setSell] = useState("");
  const b = eurosToCents(buy);
  const s = eurosToCents(sell);
  const r = b !== null && !Number.isNaN(b) ? whatnotCalc(b, s !== null && !Number.isNaN(s) ? s : 0, fees, packaging) : null;
  return (
    <Card id="rekenaar" title="Whatnot-rekenaar" subtitle={`Kosten: ${formatPct(fees.commission_pct)} commissie + ${formatPct(fees.processing_pct)} + ${formatMoney(fees.processing_fixed_cents)} per bestelling, ${formatMoney(packaging)} verpakking.`}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Inkoopprijs per stuk (€)" inputMode="decimal" value={buy} onChange={(e) => setBuy(e.target.value)} placeholder="45,00" />
        <Input label="Verkoopprijs op Whatnot (€)" inputMode="decimal" value={sell} onChange={(e) => setSell(e.target.value)} placeholder="65,00" />
      </div>
      {r && (
        <dl className="mt-4 grid grid-cols-2 gap-y-2 text-sm">
          <dt className="text-zinc-500">Laagste prijs zonder verlies</dt>
          <dd className="text-lg font-semibold">{formatMoney(r.breakEven)}</dd>
          {s !== null && !Number.isNaN(s) && s > 0 && <>
            <dt className="text-zinc-500">Whatnot-kosten</dt><dd>{formatMoney(r.feeCents)}</dd>
            <dt className="text-zinc-500">Je krijgt uitbetaald</dt><dd>{formatMoney(r.payout)}</dd>
            <dt className="text-zinc-500">Winst per stuk</dt>
            <dd className="text-lg font-semibold"><Amount cents={r.profit} /> {b! > 0 && <span className="text-sm font-normal text-zinc-500">({formatPct(r.profit / b! * 100)} van je inkoop)</span>}</dd>
          </>}
        </dl>
      )}
      <p className="mt-3 text-xs text-zinc-500">Tip: zet je startbod nooit onder de &quot;laagste prijs zonder verlies&quot;.</p>
    </Card>
  );
}

function PurchaseForm({ products, onDone }: { products: Home["products"]; onDone: () => void }) {
  const [f, setF] = useState({ product: "", name: "", qty: "1", price: "", ship: "", supplier: "", expected: "" });
  const { msg, busy, run } = useAction();
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <Card id="inkoop" title="Inkoop invoeren" subtitle="Iets gekocht bij een leverancier? Zet het hier in je voorraad.">
      <form className="space-y-3" onSubmit={(e) => {
        e.preventDefault();
        void run(async () => {
          const price = eurosToCents(f.price), ship = eurosToCents(f.ship), expected = eurosToCents(f.expected);
          if (price === null || Number.isNaN(price)) throw new Error("Vul de prijs per stuk in, bijvoorbeeld 42,50");
          if (Number.isNaN(ship) || Number.isNaN(expected)) throw new Error("Een bedrag klopt niet");
          const r = await api<{ product: string }>("/api/simple/purchase", {
            method: "POST",
            body: JSON.stringify({
              product_id: f.product && f.product !== "new" ? Number(f.product) : null,
              product_name: f.product === "new" || !f.product ? f.name : null,
              quantity: Number(f.qty), unit_price_cents: price, shipping_cents: ship ?? 0,
              supplier: f.supplier || null, expected_price_cents: expected,
            }),
          });
          setF({ product: "", name: "", qty: "1", price: "", ship: "", supplier: f.supplier, expected: "" });   // often several things from one supplier
          onDone();
          return `${f.qty}× ${r.product} staat in je voorraad.`;
        });
      }}>
        <Select label="Product" value={f.product} onChange={set("product")}>
          <option value="">Nieuw product (typ de naam hieronder)</option>
          {products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </Select>
        {!f.product && <Input label="Naam van het product" value={f.name} onChange={set("name")} placeholder="Bijv. Prismatic Evolutions ETB" required />}
        <div className="grid gap-3 sm:grid-cols-3">
          <Input label="Aantal" type="number" min={1} value={f.qty} onChange={set("qty")} required />
          <Input label="Prijs per stuk (€)" inputMode="decimal" value={f.price} onChange={set("price")} required />
          <Input label="Verzendkosten totaal (€)" inputMode="decimal" value={f.ship} onChange={set("ship")} />
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <Input label="Leverancier" value={f.supplier} onChange={set("supplier")} />
          <Input label="Verwachte Whatnot-prijs (€)" inputMode="decimal" value={f.expected} onChange={set("expected")} />
        </div>
        <Button disabled={busy}>Opslaan</Button>
        {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      </form>
    </Card>
  );
}

const LAST_SHOW = "lt-last-show";
function lastShow(): string {
  try { return sessionStorage.getItem(LAST_SHOW) ?? ""; } catch { return ""; }
}

function SoldRow({ item, onDone }: { item: StockItem; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  // Several sales from one show: the name of the show stays filled in.
  const [f, setF] = useState(() => ({ qty: "1", price: centsToEuros(item.expected_price_cents), show: lastShow() }));
  const { msg, busy, run } = useAction();
  return (
    <>
      <tr>
        <td>{item.product} {item.is_demo && <DemoBadge />}{item.supplier && <div className="text-xs text-zinc-500">{item.supplier}</div>}</td>
        <td className="tabular-nums">{item.remaining}</td>
        <td className="tabular-nums">{formatMoney(item.unit_cost_cents)}</td>
        <td className="tabular-nums font-medium">{formatMoney(item.break_even_cents)}</td>
        <td className="tabular-nums"><Amount cents={item.expected_profit_cents} /></td>
        <td><Button variant="secondary" onClick={() => setOpen(!open)}>Verkocht</Button></td>
      </tr>
      {open && (
        <tr>
          <td colSpan={6}>
            <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => {
              e.preventDefault();
              void run(async () => {
                const price = eurosToCents(f.price);
                if (price === null || Number.isNaN(price)) throw new Error("Vul de verkoopprijs in");
                const r = await api<{ profit_cents: number; fees_cents: number }>("/api/simple/sale", {
                  method: "POST",
                  body: JSON.stringify({ lot_id: item.lot_id, quantity: Number(f.qty), sale_price_cents: price, show: f.show || null }),
                });
                try { sessionStorage.setItem(LAST_SHOW, f.show); } catch { /* private mode */ }
                setOpen(false);
                onDone();
                const done = `Verkoop opgeslagen. Whatnot-kosten ${formatMoney(r.fees_cents)}, winst ${formatMoney(r.profit_cents)}.`;
                toast(done);   // the form closes, so say it at the bottom of the screen
                return done;
              });
            }}>
              <div className="w-20"><Input label="Aantal" type="number" min={1} max={item.remaining} value={f.qty} onChange={(e) => setF({ ...f, qty: e.target.value })} /></div>
              <div className="w-32"><Input label="Prijs per stuk €" inputMode="decimal" value={f.price} onChange={(e) => setF({ ...f, price: e.target.value })} /></div>
              <div className="w-44"><Input label="Show (mag leeg)" value={f.show} onChange={(e) => setF({ ...f, show: e.target.value })} /></div>
              <Button disabled={busy}>Opslaan</Button>
            </form>
            {msg && <div className="mt-2"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
          </td>
        </tr>
      )}
    </>
  );
}

function FeesEditor({ fees, onDone }: { fees: Fees; onDone: () => void }) {
  const [f, setF] = useState({ c: String(fees.commission_pct).replace(".", ","), p: String(fees.processing_pct).replace(".", ","), x: centsToEuros(fees.processing_fixed_cents) });
  const { msg, busy, run } = useAction();
  return (
    <details className="rounded-xl border border-zinc-200 bg-white p-4 text-sm dark:border-zinc-800 dark:bg-zinc-900">
      <summary className="cursor-pointer font-medium">Whatnot-kosten aanpassen</summary>
      <p className="mt-2 text-xs text-zinc-500">Standaard: 8% commissie, 2,9% + € 0,30 betaalkosten (whatnot.com, december 2026). Kijk op je eigen uitbetaling of dit klopt.</p>
      <div className="mt-3 grid items-end gap-3 sm:grid-cols-3">
        <Input label="Commissie %" inputMode="decimal" value={f.c} onChange={(e) => setF({ ...f, c: e.target.value })} />
        <Input label="Betaalkosten %" inputMode="decimal" value={f.p} onChange={(e) => setF({ ...f, p: e.target.value })} />
        <Input label="Vast per bestelling €" inputMode="decimal" value={f.x} onChange={(e) => setF({ ...f, x: e.target.value })} />
      </div>
      <Button className="mt-3" disabled={busy} onClick={() => void run(async () => {
        const fixed = eurosToCents(f.x), pcts = [f.c, f.p].map((v) => Number(v.replace(",", ".")));
        if (Number.isNaN(fixed) || pcts.some((v) => Number.isNaN(v) || v < 0 || v > 100)) throw new Error("Vul percentages in zoals 8 of 2,9 en een bedrag zoals 0,30");
        await api("/api/settings", { method: "PUT", body: JSON.stringify({
          whatnot_commission_pct: Number(f.c.replace(",", ".")), whatnot_processing_pct: Number(f.p.replace(",", ".")),
          whatnot_processing_fixed_cents: fixed ?? 0,
        }) });
        onDone();
        return "Opgeslagen.";
      })}>Opslaan</Button>
      {msg && <div className="mt-2"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
    </details>
  );
}

export default function SimplePage() {
  const { status } = useAuth();
  const { data, error, reload } = useApi<Home>("/api/simple/home");
  const release = useAction();
  const [query, setQuery] = useState("");
  useAutoRefresh(reload);
  useHashScroll(Boolean(data));
  useEffect(() => { document.title = "Start · LootTracker"; }, []);
  const it = data?.intertoys;
  const releaseUntil = it?.release_mode_until ? parseTime(it.release_mode_until) : null;
  const releaseOn = releaseUntil !== null;  // the server only returns it while release mode is on

  if (error && !data) return <LoadError text={error} retry={reload} />;
  if (!data) return <Loading />;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">{status?.username?.includes("@") ? status.workspace_name ?? "Welkom" : `Hoi ${status?.username}`}</h1>
          <p className="text-sm text-zinc-500">Voorraad bij winkels, je eigen voorraad en Whatnot-winst op één plek.</p>
        </div>
        <Button variant={releaseOn ? "danger" : "primary"} disabled={release.busy} className="flex items-center gap-2"
          onClick={() => void release.run(async () => {
            await api("/api/simple/release-mode", { method: "POST", body: JSON.stringify({ days: releaseOn ? 0 : 3 }) });
            await reload();
            return releaseOn ? "Release-modus staat uit." : `Release-modus aan: 3 dagen lang wordt elke ${it?.release_interval_minutes ?? 2} minuten gekeken.`;
          })}>
          <Rocket size={16} aria-hidden /> {releaseOn ? "Release-modus uitzetten" : "Nieuwe set? Release-modus aan"}
        </Button>
      </div>
      {release.msg && <Alert kind={release.msg.kind}>{release.msg.text}</Alert>}
      {releaseOn && <Alert kind="info">Release-modus staat aan tot {releaseUntil?.toLocaleString("nl-NL", { dateStyle: "medium", timeStyle: "short" })}. Gevolgde producten worden extra vaak gecheckt.</Alert>}

      <SectionLinks items={[["voorraad", "Mijn voorraad"], ["inkoop", "Inkoop invoeren"], ["volgen", "Product volgen"], ["rekenaar", "Rekenaar"], ["whatnot", "Whatnot"], ["meldingen", "Meldingen"]]} />

      {!data.telegram.my_chat_id && (
        <Alert kind="info">
          Wil je een melding op je telefoon? <Link href="/team" className="font-semibold underline">Koppel je Telegram</Link> (2 minuten werk).
        </Alert>
      )}

      {it && !it.ready && status?.is_platform_admin && <IntertoysSetup state={it} onDone={() => void reload()} />}

      <Card title="Nu op voorraad" subtitle="Snel zijn: tik op de knop en koop zelf. Houd je aan het maximum per klant van de winkel."
        action={<Zap size={18} className="text-green-600" aria-hidden />}>
        {data.in_stock.length === 0 ? (
          <EmptyState>
            Nu niets op voorraad bij de producten die je volgt.
            {it?.ready && ` De app kijkt elke ${it.release_boost ? it.release_interval_minutes : it.interval_minutes} minuten${it.last_check_at ? `, laatst ${timeAgo(it.last_check_at)}` : ""}.`}
          </EmptyState>
        ) : (
          <ul className="space-y-3">
            {data.in_stock.map((x) => (
              <li key={`${x.product_id}-${x.shop}`} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-green-300 bg-green-50 p-3 dark:border-green-900 dark:bg-green-950/30">
                <div>
                  <div className="font-semibold">{x.product} {x.is_demo && <DemoBadge />}</div>
                  <div className="text-sm text-zinc-600 dark:text-zinc-400">
                    {x.status === "preorder" ? "Pre-order open" : "Op voorraad"} bij {x.shop}
                    {x.price_cents !== null && ` · ${formatMoney(x.price_cents)}`}
                    {x.max_per_order && ` · max ${x.max_per_order} per klant`} · gezien {timeAgo(x.seen_at)}
                  </div>
                </div>
                {x.url && <BigLink href={x.url}>Open bij {x.shop}</BigLink>}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <ProductFinder renderPage={(p) => <NewPage key={p.id} page={p} onDone={() => void reload()} />} />

      <Card id="volgen" title="Product volgen" subtitle="Plak de link van een productpagina. Je krijgt een melding zodra het op voorraad komt."
        action={<Bell size={18} className="text-zinc-400" aria-hidden />}>
        <WatchLink onDone={() => void reload()} />
        {it?.ready && <p className="mt-3 text-xs text-zinc-500">Intertoys: {it.watched} {it.watched === 1 ? "product" : "producten"} gevolgd.{it.last_error && ` Laatste probleem: ${it.last_error}`}</p>}
      </Card>

      {data.new_pages.length > 0 && (
        <Card title="Nieuw bij winkels" subtitle="Deze Pokémon-pagina's zijn net verschenen. Volg ze om een voorraadmelding te krijgen."
          action={<Sparkles size={18} className="text-amber-500" aria-hidden />}>
          <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
            {data.new_pages.map((p) => <NewPage key={p.id} page={p} onDone={() => void reload()} />)}
          </ul>
        </Card>
      )}

      <WhatnotCalculator fees={data.whatnot_fees} packaging={data.packaging_cents} />

      <Card id="voorraad" title="Voorraad voor je show" subtitle={`${data.stock_units} stuks, ingekocht voor ${formatMoney(data.stock_cost_cents)}. "Minimaal" is de laagste Whatnot-prijs zonder verlies.`}
        action={<ShoppingBag size={18} className="text-zinc-400" aria-hidden />}>
        {data.stock.length > 5 && <SearchBox value={query} onChange={setQuery} placeholder="Zoek in je voorraad…" className="mb-3" />}
        {data.stock.length === 0 ? <EmptyState action={<a className="font-medium text-blue-600 underline dark:text-blue-400" href="#inkoop">Inkoop invoeren</a>}>Nog geen voorraad. Voer hieronder je eerste inkoop in.</EmptyState> : (
          <Table>
            <thead><tr><th>Product</th><th>Stuks</th><th>Inkoop</th><th>Minimaal</th><th>Verw. winst</th><th /></tr></thead>
            <tbody>{data.stock.filter((s) => matches(query, s.product, s.supplier)).map((s) => <SoldRow key={s.lot_id} item={s} onDone={() => void reload()} />)}</tbody>
          </Table>
        )}
      </Card>

      <PurchaseForm products={data.products} onDone={() => void reload()} />

      <div id="whatnot" className="scroll-mt-20"><WhatnotCard onSynced={reload} /></div>

      <Card id="meldingen" title="Laatste meldingen" action={data.alerts.length > 0 ? <Button variant="secondary" className="px-2! py-1! text-xs" onClick={() => void api("/api/notifications/read-all", { method: "POST" }).then(() => { alertsChanged(); toast("Alles staat op gelezen."); })}>Alles gelezen</Button> : <Store size={18} className="text-zinc-400" aria-hidden />}>
        {data.alerts.length === 0 ? <EmptyState>Nog geen meldingen.</EmptyState> : (
          <ul className="space-y-2 text-sm">
            {data.alerts.map((a) => (
              <li key={a.id} className="flex items-start justify-between gap-3">
                <div>
                  <div className="font-medium">{a.title} {a.is_demo && <DemoBadge />}</div>
                  {a.body && <div className="text-zinc-500">{a.body}</div>}
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <Badge>{timeAgo(a.created_at)}</Badge>
                  {a.url && <a className="text-blue-600 underline" href={a.url} target="_blank" rel="noopener noreferrer">Open</a>}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <FeesEditor fees={data.whatnot_fees} onDone={() => void reload()} />
      <p className="pb-6 text-center text-xs text-zinc-500">
        De app koopt nooit zelf en omzeilt geen limieten van winkels. Je koopt altijd zelf, binnen de regels van de winkel.
      </p>
    </div>
  );
}

function NewPage({ page, onDone }: { page: Omit<Home["new_pages"][number], "first_seen_at"> & { first_seen_at?: string }; onDone: () => void }) {
  const { msg, busy, run } = useAction();
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
      <div>
        <div className="font-medium">{page.name}</div>
        <div className="text-xs text-zinc-500">{page.shop}{page.first_seen_at && ` · ${timeAgo(page.first_seen_at)}`}</div>
        {msg && <div className="mt-1"><Alert kind={msg.kind}>{msg.text}</Alert></div>}
      </div>
      <div className="flex gap-2">
        <a className="rounded-md border border-zinc-300 px-3 py-2 dark:border-zinc-700" href={page.url} target="_blank" rel="noopener noreferrer">Bekijk</a>
        <Button disabled={busy} onClick={() => void run(async () => {
          await api("/api/simple/watch", { method: "POST", body: JSON.stringify({ url: page.url }) });
          onDone();
          return "Wordt nu gevolgd.";
        })}>Volgen</Button>
      </div>
    </li>
  );
}
