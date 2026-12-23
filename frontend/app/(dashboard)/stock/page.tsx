"use client";

import { Suspense, useCallback, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { alertsChanged } from "@/components/Alerts";
import { RestockPanel } from "@/components/intel/RestockPanel";
import { ExportButton, FilterSummary, SearchBox, SortSelect, SortTh } from "@/components/List";
import { Bell, ExternalLink, Pause, Play, Plus, RefreshCw, Settings2, Zap } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, Card, Checkbox, DemoBadge, EmptyState, FoldCard, Input, LoadError, Loading, PageHeader, Select, Table } from "@/components/ui";
import { api, formatDateTime, formatMoney, formatPct, parseTime, timeAgo } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { openFollow, useFollowed } from "@/lib/follow";
import { excelDate, inEuros, matches, useHashScroll, useSaved, useSort } from "@/lib/list";
import { useApi, useAutoRefresh } from "@/lib/useApi";

type ShopStatus = {
  shop_id: number; name: string; state: "active" | "paused" | "error" | "unsupported" | "waiting"; explanation: string;
  monitoring_method: string; connection_status: string; adapter_key: string | null; automation_permitted: boolean;
  terms_checked_at: string | null; scan_interval_minutes: number; next_scan_at: string | null;
  last_successful_scan_at: string | null; last_error: string | null; consecutive_failures: number; targets: number; is_demo: boolean;
};
type Adapter = { key: string; name: string; method: string; description: string; requires: string };
type Status = { scheduler_running: boolean; min_interval_minutes: number; adapters: Adapter[]; shops: ShopStatus[] };
type StockRow = {
  watch_id: number; product_id: number; product: string; language: string; shop_id: number; shop: string;
  product_url: string | null; watch_active: boolean; product_monitored: boolean; max_price_cents: number | null;
  target_price_cents: number | null; scanner_state: string; scanner_explanation: string; automatic: boolean;
  stock_status: string | null; previous_status: string | null; price_cents: number | null; previous_price_cents: number | null;
  observed_at: string | null; source: string | null; observations: number; is_demo: boolean;
};
type Note = { id: number; category: string; title: string; body: string | null; url: string | null; created_at: string; read_at: string | null; is_demo: boolean };
type Log = { id: number; shop: string | null; product: string | null; result: string; message: string | null; http_status: number | null; duration_ms: number | null; started_at: string; is_demo: boolean };

const STATE: Record<ShopStatus["state"], { label: string; tone: "green" | "gray" | "red" | "amber" | "blue" }> = {
  active: { label: "Actief", tone: "green" }, waiting: { label: "Wacht op controle", tone: "blue" },
  paused: { label: "Gepauzeerd", tone: "gray" }, error: { label: "Fout", tone: "red" }, unsupported: { label: "Zelf controleren", tone: "amber" },
};
const STOCK: Record<string, { label: string; tone: "green" | "red" | "blue" | "gray" }> = {
  in_stock: { label: "Op voorraad", tone: "green" }, out_of_stock: { label: "Uitverkocht", tone: "red" },
  preorder: { label: "Pre-order", tone: "blue" }, unknown: { label: "Onbekend", tone: "gray" },
};

function ScannerSettings({ shop, adapters, minInterval, onSaved, onCancel }: {
  shop: ShopStatus; adapters: Adapter[]; minInterval: number; onSaved: () => void; onCancel: () => void;
}) {
  const [adapter, setAdapter] = useState(shop.adapter_key ?? "");
  const [permitted, setPermitted] = useState(shop.automation_permitted);
  const [interval, setScanInterval] = useState(String(shop.scan_interval_minutes));
  const [error, setError] = useState<string | null>(null);
  const chosen = adapters.find((a) => a.key === adapter);
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      try {
        await api(`/api/scanner/shops/${shop.shop_id}`, { method: "PUT", body: JSON.stringify({
          adapter_key: adapter || null, automation_permitted: permitted, scan_interval_minutes: Number(interval) }) });
        onSaved();
      } catch (err) { setError(err instanceof Error ? err.message : "Opslaan is niet gelukt"); }
    }}>
      <Select label="Leesmethode" value={adapter} onChange={(e) => setAdapter(e.target.value)}>
        <option value="">Geen (alleen zelf controleren)</option>
        {adapters.map((a) => <option key={a.key} value={a.key}>{a.name}</option>)}
      </Select>
      {chosen && (
        <div className="rounded-md bg-zinc-50 p-3 text-sm dark:bg-zinc-950/50">
          <p>{chosen.description}</p>
          <p className="mt-1 text-xs text-zinc-500"><strong>Nodig:</strong> {chosen.requires}</p>
        </div>
      )}
      <Checkbox label="Ik heb de voorwaarden gelezen en automatisch lezen van productpagina's mag"
        hint={shop.terms_checked_at ? `Nagekeken op ${formatDateTime(shop.terms_checked_at)}.` : "Vul eerst bij Winkels in wanneer je de voorwaarden hebt nagekeken."}
        checked={permitted} onChange={(e) => setPermitted(e.target.checked)} />
      <Input label={`Controleer elke … minuten (minimaal ${minInterval})`} type="number" min={minInterval} max={1440} value={interval} onChange={(e) => setScanInterval(e.target.value)} />
      <p className="text-xs text-zinc-500">De app wacht minstens 10 seconden tussen twee pagina&apos;s van dezelfde winkel, houdt zich aan robots.txt en stopt bij elke robotcontrole. Sneller kan bewust niet.</p>
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onCancel}>Annuleren</Button>
        <Button type="submit">Opslaan</Button>
      </div>
    </form>
  );
}

const ALERT_KIND: Record<string, string> = { restock: "Weer op voorraad", new_listing: "Nieuw bij een winkel", price_drop: "Prijs gedaald", release: "Release", opportunity: "Kans", new_page: "Nieuwe pagina" };
/** How much the price is above the target; zero or less is a good buy. */
const overTarget = (r: StockRow) => r.target_price_cents !== null && r.price_cents !== null ? r.price_cents - r.target_price_cents : null;

function LiveStock() {
  const params = useSearchParams();
  const admin = Boolean(useAuth().status?.is_platform_admin); // how a shop is scanned is the same for everyone
  const { data: status, reload: reloadStatus } = useApi<Status>("/api/scanner/status");
  const { data: rows, error, reload: reloadRows } = useApi<StockRow[]>("/api/stock");
  const [noteLimit, setNoteLimit] = useState(15);
  const [kind, setKind] = useSaved("meldingen-soort", "");
  const { data: notes, reload: reloadNotes } = useApi<Note[]>(`/api/notifications?limit=${noteLimit}${kind ? `&category=${kind}` : ""}`);
  const { data: logs, reload: reloadLogs } = useApi<Log[]>("/api/scanner/logs?limit=15");
  const [configuring, setConfiguring] = useState<ShopStatus | null>(null);
  const [savedFilter, setFilter] = useSaved("live-status", params.get("status") ?? "");
  const [linked, setLinked] = useState(params.get("status"));   // from a tile on the overview
  const filter = linked ?? savedFilter;
  const [query, setQuery] = useSaved("live-zoek", "");
  const [shopFilter, setShopFilter] = useSaved("live-winkel", "");
  const [busy, setBusy] = useState<number | null>(null);
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);

  const reloadAll = useCallback(() => { void reloadStatus(); void reloadRows(); void reloadNotes(); void reloadLogs(); }, [reloadStatus, reloadRows, reloadNotes, reloadLogs]);

  async function act(shop: ShopStatus, action: "scan" | "pause" | "resume") {
    setBusy(shop.shop_id);
    try {
      const r = await api<{ summary?: { checked: number; succeeded: number; failed: number; events: number } }>(
        `/api/scanner/shops/${shop.shop_id}/${action}`, { method: "POST" });
      if (r.summary) setMsg({ kind: r.summary.failed ? "error" : "success",
        text: `${shop.name}: ${r.summary.checked} gecontroleerd, ${r.summary.succeeded} gelukt, ${r.summary.failed} mislukt, ${r.summary.events} nieuwe meldingen.` });
      else setMsg(null);
      reloadAll();
    } catch (e) {
      setMsg({ kind: "error", text: e instanceof Error ? e.message : "Dat is niet gelukt" });
    } finally { setBusy(null); }
  }

  useAutoRefresh(reloadAll);
  useFollowed(reloadAll);

  useHashScroll(Boolean(rows && notes && status));

  const found = useMemo(() => (rows ?? []).filter((r) =>
    (!filter || (filter === "none" ? r.stock_status === null : filter === "good" ? r.stock_status === "in_stock" && (overTarget(r) ?? 1) <= 0 : r.stock_status === filter)) &&
    (!shopFilter || String(r.shop_id) === shopFilter) && matches(query, r.product, r.language, r.shop)), [rows, filter, shopFilter, query]);
  const [visible, sort] = useSort("live", found, {
    product: (r) => r.product, shop: (r) => r.shop, status: (r) => (r.stock_status ? ["in_stock", "preorder", "out_of_stock", "unknown"].indexOf(r.stock_status) : null),
    price: (r) => r.price_cents, checked: (r) => (r.observed_at ? parseTime(r.observed_at).getTime() : null),
  });
  const chooseStatus = (value: string) => { setLinked(null); setFilter(value); };
  const clearFilters = () => { chooseStatus(""); setShopFilter(""); setQuery(""); };
  const broken = status?.shops.filter((s) => s.state === "error").length ?? 0;
  const readOne = async (n: Note) => {
    if (n.read_at) return;
    await api(`/api/notifications/${n.id}/read`, { method: "POST" });
    void reloadNotes();
    alertsChanged();
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Live voorraad"
        description="De laatste voorraad en prijs per product en winkel. De app controleert alleen winkels die dat toestaan; bij de rest zie je wat je zelf hebt vastgelegd."
        actions={<><Button variant="secondary" onClick={reloadAll} className="flex items-center gap-1.5"><RefreshCw size={14} /> Vernieuwen</Button><Button onClick={openFollow} className="flex items-center gap-1.5"><Plus size={15} /> Product volgen</Button></>}
      />
      {status && !status.scheduler_running && <Alert kind="info">Automatisch controleren staat nu uit.{admin && " Kijk naar SCHEDULER_ENABLED in de serverinstellingen."}</Alert>}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}

      <section className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="w-full text-sm font-semibold sm:w-auto">Producten</h2>
          <div className="hidden flex-1 sm:block" />
          <SearchBox value={query} onChange={setQuery} placeholder="Product of winkel…" className="w-full sm:w-56" />
          <div className="min-w-36 flex-1 sm:w-44 sm:flex-none"><Select aria-label="Filter op voorraad" value={filter} onChange={(e) => chooseStatus(e.target.value)}>
            <option value="">Elke status</option><option value="in_stock">Op voorraad</option><option value="good">Op voorraad en goedkoop genoeg</option><option value="out_of_stock">Uitverkocht</option>
            <option value="preorder">Pre-order</option><option value="none">Nooit gecontroleerd</option>
          </Select></div>
          <div className="min-w-36 flex-1 sm:w-44 sm:flex-none"><Select aria-label="Filter op winkel" value={shopFilter} onChange={(e) => setShopFilter(e.target.value)}>
            <option value="">Alle winkels</option>
            {status?.shops.map((s) => <option key={s.shop_id} value={s.shop_id}>{s.name}</option>)}
          </Select></div>
          <SortSelect sort={sort} options={[["status", false, "Op voorraad eerst"], ["price", false, "Laagste prijs"], ["checked", true, "Laatst gecontroleerd"], ["product", false, "Naam A-Z"]]} />
          <ExportButton name="live-voorraad" rows={visible} columns={[
            ["Product", (r) => r.product], ["Taal", (r) => r.language], ["Winkel", (r) => r.shop], ["Status", (r) => (r.stock_status ? STOCK[r.stock_status]?.label : "Nooit gecontroleerd")],
            ["Prijs", (r) => inEuros(r.price_cents)], ["Doelprijs", (r) => inEuros(r.target_price_cents)], ["Maximumprijs", (r) => inEuros(r.max_price_cents)],
            ["Laatste controle", (r) => (r.observed_at ? excelDate(r.observed_at) : "")], ["Link", (r) => r.product_url]]} />
        </div>
        {rows && rows.length > 0 && <FilterSummary shown={visible.length} total={rows.length} one="regel" many="regels" clear={filter || shopFilter || query ? clearFilters : undefined} />}
        {error && <LoadError text={error} retry={reloadRows} />}
      {!rows && !error && <Loading />}
        {rows && rows.length === 0 && <EmptyState action={<Button onClick={openFollow}>Product volgen</Button>}>Je volgt nog niets. Plak de link van een product en de app houdt de voorraad in de gaten.</EmptyState>}
        {rows && rows.length > 0 && visible.length === 0 && <EmptyState>Niets gevonden met deze filters. <button className="font-medium underline" onClick={clearFilters}>Filters wissen</button></EmptyState>}
        {visible.length > 0 && (
          <Table>
            <thead><tr><SortTh by="product" sort={sort}>Product</SortTh><SortTh by="shop" sort={sort}>Winkel</SortTh><SortTh by="status" sort={sort}>Status</SortTh><SortTh by="price" sort={sort} right>Prijs</SortTh><SortTh by="checked" sort={sort}>Laatste controle</SortTh><th>Hoe</th><th></th></tr></thead>
            <tbody>
              {visible.map((r) => {
                const st = r.stock_status ? STOCK[r.stock_status] : null;
                const changed = r.previous_status && r.previous_status !== r.stock_status;
                const overMax = r.price_cents !== null && r.max_price_cents !== null && r.price_cents > r.max_price_cents;
                return (
                  <tr key={r.watch_id} className={r.product_monitored && r.watch_active ? "" : "opacity-75"}>
                    <td>
                      <div className="flex items-center gap-1.5 font-medium">{r.is_demo && <DemoBadge />}{r.product}</div>
                      <div className="text-xs text-zinc-500">{r.language}{!r.product_monitored ? " · niet gevolgd" : ""}</div>
                    </td>
                    <td>{r.shop}</td>
                    <td>
                      {st ? <Badge tone={st.tone}>{st.label}</Badge> : <span className="text-xs text-zinc-500">nooit gecontroleerd</span>}
                      {changed && <div className="mt-0.5 text-[11px] text-zinc-500">was {(STOCK[r.previous_status!]?.label ?? "onbekend").toLowerCase()}</div>}
                    </td>
                    <td className="whitespace-nowrap text-right tabular-nums">
                      <span className={overMax ? "text-red-600 dark:text-red-400" : ""} title={overMax ? "Boven je maximumprijs" : undefined}>{formatMoney(r.price_cents)}</span>
                      {r.previous_price_cents !== null && r.price_cents !== null && r.previous_price_cents !== r.price_cents &&
                        <div className={`text-[11px] ${r.price_cents < r.previous_price_cents ? "text-green-700 dark:text-green-400" : "text-red-700 dark:text-red-400"}`}>{r.price_cents < r.previous_price_cents ? "▼" : "▲"} was {formatMoney(r.previous_price_cents)}</div>}
                      {r.price_cents !== null && r.target_price_cents ? <div className="text-[11px] text-zinc-500">{r.price_cents <= r.target_price_cents ? "onder je doelprijs" : `${formatPct((r.price_cents / r.target_price_cents - 1) * 100)} boven doel`}</div> : null}
                    </td>
                    <td className="whitespace-nowrap text-xs">{r.observed_at ? timeAgo(r.observed_at) : "—"}<div className="text-zinc-500">{r.observations} {r.observations === 1 ? "controle" : "controles"}</div></td>
                    <td className="max-sm:hidden! text-xs">{r.source ? (r.source === "manual" ? "Zelf" : "Automatisch") : "—"}{!r.automatic && <div className="text-zinc-500">winkel zelf controleren</div>}</td>
                    <td>{r.product_url && <a href={r.product_url} target="_blank" rel="noopener noreferrer" className="inline-block py-1 text-blue-600 dark:text-blue-400" aria-label={`Open ${r.product} bij ${r.shop}`}><span className="sm:hidden">Open bij {r.shop} </span><ExternalLink size={15} className="inline" /></a>}</td>
                  </tr>
                );
              })}
            </tbody>
          </Table>
        )}
      </section>

      {/* Folded away when all is well: the products are what people come for. */}
      <FoldCard key={broken ? "problem" : "fine"} name="winkelstatus" title="Status per winkel" startOpen={broken > 0}
        subtitle={status ? `${status.shops.filter((s) => s.state === "active" || s.state === "waiting" || s.state === "error").length} automatisch gecontroleerd${broken ? ` · ${broken} met een fout` : ""}` : undefined}>
        {status && status.shops.length === 0 && <EmptyState>Nog geen winkels. Voeg ze toe bij <Link className="underline" href="/shops">Winkels</Link>.</EmptyState>}
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {status?.shops.map((s) => (
            <div key={s.shop_id} className="rounded-xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
              <div className="flex items-center gap-2">
                {s.is_demo && <DemoBadge />}
                <span className="font-medium">{s.name}</span>
                <div className="flex-1" />
                <Badge tone={STATE[s.state].tone}>{STATE[s.state].label}</Badge>
              </div>
              <p className="mt-1 text-xs text-zinc-500">{s.state === "waiting" ? `Volgende controle ${formatDateTime(s.next_scan_at)}` : s.explanation}</p>
              <dl className="mt-2 grid grid-cols-2 gap-y-0.5 text-xs">
                <dt className="text-zinc-500">Gekoppelde producten</dt><dd>{s.targets}</dd>
                {s.adapter_key && <><dt className="text-zinc-500">Controleert elke</dt><dd>{s.scan_interval_minutes} min</dd></>}
                <dt className="text-zinc-500">Laatste controle</dt><dd>{timeAgo(s.last_successful_scan_at)}</dd>
              </dl>
              {s.last_error && <p className="mt-2 rounded bg-red-50 p-1.5 text-xs text-red-800 dark:bg-red-950/40 dark:text-red-300">{s.last_error}</p>}
              <div className="mt-3 flex flex-wrap gap-1.5">
                {admin && <Button variant="secondary" className="flex items-center gap-1 !px-2 !py-1 text-xs" onClick={() => setConfiguring(s)}><Settings2 size={13} /> Instellen</Button>}
                {(s.state === "active" || s.state === "waiting") && <>
                  <Button variant="secondary" disabled={busy === s.shop_id} className="flex items-center gap-1 !px-2 !py-1 text-xs" onClick={() => void act(s, "scan")}><Zap size={13} /> {busy === s.shop_id ? "Bezig…" : "Controleer nu"}</Button>
                  {admin && <Button variant="secondary" className="flex items-center gap-1 !px-2 !py-1 text-xs" onClick={() => void act(s, "pause")}><Pause size={13} /> Pauzeren</Button>}
                </>}
                {admin && (s.state === "paused" || s.state === "error") && <Button variant="secondary" className="flex items-center gap-1 !px-2 !py-1 text-xs" onClick={() => void act(s, "resume")}><Play size={13} /> Hervatten</Button>}
              </div>
            </div>
          ))}
        </div>
      </FoldCard>

      <div className="grid gap-4 lg:grid-cols-2">
        <div id="meldingen" className="min-w-0 scroll-mt-20"><Card title="Meldingen" subtitle="Weer op voorraad, nieuw of goedkoper. Zet Telegram aan bij Instellingen om ze op je telefoon te krijgen."
          action={notes && notes.some((n) => !n.read_at) ? <Button variant="secondary" className="!px-2 !py-1 text-xs" onClick={async () => { await api("/api/notifications/read-all", { method: "POST" }); void reloadNotes(); alertsChanged(); }}>Alles gelezen</Button> : undefined}>
          <div className="mb-2 w-52"><Select aria-label="Soort melding" value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">Alle meldingen</option>
            {["restock", "price_drop", "new_listing", "release", "opportunity"].map((k) => <option key={k} value={k}>{ALERT_KIND[k]}</option>)}
          </Select></div>
          {notes && notes.length === 0 && <EmptyState>{kind ? "Geen meldingen van deze soort." : "Nog geen meldingen."}</EmptyState>}
          <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
            {notes?.map((n) => (
              <li key={n.id} className="flex gap-2 py-2 text-sm">
                <Bell size={14} className={`mt-0.5 shrink-0 ${n.read_at ? "text-zinc-400" : "text-blue-600 dark:text-blue-400"}`} aria-hidden />
                <div className="min-w-0">
                  <div className={`flex flex-wrap items-center gap-1.5 ${n.read_at ? "" : "font-medium"}`}>{n.is_demo && <DemoBadge />}{n.title}</div>
                  <div className="text-xs text-zinc-500">{n.body} · {timeAgo(n.created_at)}{n.url && <> · <a className="font-medium text-blue-600 underline dark:text-blue-400" href={n.url} target="_blank" rel="noopener noreferrer" onClick={() => void readOne(n)}>Bekijk</a></>}
                    {!n.read_at && <> · <button className="underline" onClick={() => void readOne(n)}>Gelezen</button></>}</div>
                </div>
              </li>
            ))}
          </ul>
          {notes && notes.length === noteLimit && noteLimit < 200 && <button className="mt-2 text-sm font-medium text-blue-600 hover:underline dark:text-blue-400" onClick={() => setNoteLimit(Math.min(noteLimit * 3, 200))}>Oudere meldingen tonen</button>}
        </Card></div>
        <Card title="Logboek" subtitle="De laatste controles, automatisch en met de hand">
          {logs && logs.length === 0 && <EmptyState>Nog niets gebeurd.</EmptyState>}
          <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
            {logs?.map((l) => (
              <li key={l.id} className="flex items-start justify-between gap-2 py-2 text-sm">
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5 truncate">{l.is_demo && <DemoBadge />}{l.product ?? "—"} <span className="text-xs text-zinc-500">bij {l.shop ?? "—"}</span></div>
                  <div className="truncate text-xs text-zinc-500">{timeAgo(l.started_at)}{l.message ? ` · ${l.message}` : ""}{admin && l.http_status ? ` · HTTP ${l.http_status}` : ""}{admin && l.duration_ms !== null ? ` · ${l.duration_ms} ms` : ""}</div>
                </div>
                <Badge tone={l.result === "success" ? "green" : "red"}>{l.result === "success" ? "Gelukt" : "Mislukt"}</Badge>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <RestockPanel />

      {configuring && status && (
        <Modal title={`Controle instellen: ${configuring.name}`} onClose={() => setConfiguring(null)}>
          <ScannerSettings shop={configuring} adapters={status.adapters} minInterval={status.min_interval_minutes}
            onCancel={() => setConfiguring(null)} onSaved={() => { setConfiguring(null); reloadAll(); }} />
        </Modal>
      )}
    </div>
  );
}

function FromLink() {
  return <LiveStock key={useSearchParams().toString()} />;
}

export default function LiveStockPage() {
  return <Suspense fallback={<Loading />}><FromLink /></Suspense>;
}
