"use client";

import { RestockPanel } from "@/components/intel/RestockPanel";

import { useMemo, useState } from "react";
import Link from "next/link";
import { Bell, ExternalLink, Pause, Play, RefreshCw, Settings2, Zap } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, Card, Checkbox, DemoBadge, EmptyState, Input, PageHeader, Select, Table } from "@/components/ui";
import { api, formatDateTime, formatMoney, timeAgo } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { useApi } from "@/lib/useApi";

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
  active: { label: "Active", tone: "green" }, waiting: { label: "Waiting for next scan", tone: "blue" },
  paused: { label: "Paused", tone: "gray" }, error: { label: "Error", tone: "red" }, unsupported: { label: "Manual / not automated", tone: "amber" },
};
const STOCK: Record<string, { label: string; tone: "green" | "red" | "blue" | "gray" }> = {
  in_stock: { label: "In stock", tone: "green" }, out_of_stock: { label: "Out of stock", tone: "red" },
  preorder: { label: "Pre-order", tone: "blue" }, unknown: { label: "Unknown", tone: "gray" },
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
      } catch (err) { setError(err instanceof Error ? err.message : "Could not save"); }
    }}>
      <Select label="Adapter" value={adapter} onChange={(e) => setAdapter(e.target.value)}>
        <option value="">None (manual checks only)</option>
        {adapters.map((a) => <option key={a.key} value={a.key}>{a.name}</option>)}
      </Select>
      {chosen && (
        <div className="rounded-md bg-zinc-50 p-3 text-sm dark:bg-zinc-950/50">
          <p>{chosen.description}</p>
          <p className="mt-1 text-xs text-zinc-500"><strong>Requires:</strong> {chosen.requires}</p>
        </div>
      )}
      <Checkbox label="I checked this shop's terms and they allow automated reading of their product pages"
        hint={shop.terms_checked_at ? `Terms check recorded on ${formatDateTime(shop.terms_checked_at)}.` : "First record the date you checked the terms in the Shop Manager (edit the shop)."}
        checked={permitted} onChange={(e) => setPermitted(e.target.checked)} />
      <Input label={`Scan every … minutes (minimum ${minInterval})`} type="number" min={minInterval} max={1440} value={interval} onChange={(e) => setScanInterval(e.target.value)} />
      <p className="text-xs text-zinc-500">The scanner waits at least 10 seconds between requests to the same shop, obeys robots.txt and stops completely at any bot check. Fast polling is not possible by design.</p>
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onCancel}>Cancel</Button>
        <Button type="submit">Save</Button>
      </div>
    </form>
  );
}

export default function LiveStockPage() {
  const admin = Boolean(useAuth().status?.is_platform_admin); // how a shop is scanned is the same for everyone
  const { data: status, reload: reloadStatus } = useApi<Status>("/api/scanner/status");
  const { data: rows, error, reload: reloadRows } = useApi<StockRow[]>("/api/stock");
  const { data: notes, reload: reloadNotes } = useApi<Note[]>("/api/notifications?limit=15");
  const { data: logs, reload: reloadLogs } = useApi<Log[]>("/api/scanner/logs?limit=15");
  const [configuring, setConfiguring] = useState<ShopStatus | null>(null);
  const [filter, setFilter] = useState("");
  const [shopFilter, setShopFilter] = useState("");
  const [busy, setBusy] = useState<number | null>(null);
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);

  const reloadAll = () => { void reloadStatus(); void reloadRows(); void reloadNotes(); void reloadLogs(); };

  async function act(shop: ShopStatus, action: "scan" | "pause" | "resume") {
    setBusy(shop.shop_id);
    try {
      const r = await api<{ summary?: { checked: number; succeeded: number; failed: number; events: number } }>(
        `/api/scanner/shops/${shop.shop_id}/${action}`, { method: "POST" });
      if (r.summary) setMsg({ kind: r.summary.failed ? "error" : "success",
        text: `${shop.name}: checked ${r.summary.checked}, ok ${r.summary.succeeded}, failed ${r.summary.failed}, new alerts ${r.summary.events}.` });
      else setMsg(null);
      reloadAll();
    } catch (e) {
      setMsg({ kind: "error", text: e instanceof Error ? e.message : "Failed" });
    } finally { setBusy(null); }
  }

  const visible = useMemo(() => (rows ?? []).filter((r) =>
    (!filter || (filter === "none" ? r.stock_status === null : r.stock_status === filter)) &&
    (!shopFilter || String(r.shop_id) === shopFilter)), [rows, filter, shopFilter]);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Live Stock"
        description="Latest known stock and price for every product–shop link. Automatic scans run only for shops whose terms allow it; everything else shows your manual checks."
        actions={<Button variant="secondary" onClick={reloadAll} className="flex items-center gap-1.5"><RefreshCw size={14} /> Refresh</Button>}
      />
      {status && !status.scheduler_running && <Alert kind="info">Automatic scans are off at the moment.{admin && " Check SCHEDULER_ENABLED in the server settings."}</Alert>}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}

      <section>
        <h2 className="mb-2 text-sm font-semibold">Scanner status per shop</h2>
        {status && status.shops.length === 0 && <EmptyState>No shops yet. Add them in the <Link className="underline" href="/shops">Shop Manager</Link>.</EmptyState>}
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {status?.shops.map((s) => (
            <div key={s.shop_id} className="rounded-xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
              <div className="flex items-center gap-2">
                {s.is_demo && <DemoBadge />}
                <span className="font-medium">{s.name}</span>
                <div className="flex-1" />
                <Badge tone={STATE[s.state].tone}>{STATE[s.state].label}</Badge>
              </div>
              <p className="mt-1 text-xs text-zinc-500">{s.state === "waiting" ? `Next scan ${formatDateTime(s.next_scan_at)}` : s.explanation}</p>
              <dl className="mt-2 grid grid-cols-2 gap-y-0.5 text-xs">
                <dt className="text-zinc-500">Products linked</dt><dd>{s.targets}</dd>
                <dt className="text-zinc-500">Interval</dt><dd>{s.adapter_key ? `${s.scan_interval_minutes} min` : "—"}</dd>
                <dt className="text-zinc-500">Last successful scan</dt><dd>{timeAgo(s.last_successful_scan_at)}</dd>
              </dl>
              {s.last_error && <p className="mt-2 rounded bg-red-50 p-1.5 text-xs text-red-800 dark:bg-red-950/40 dark:text-red-300">{s.last_error}</p>}
              <div className="mt-3 flex flex-wrap gap-1.5">
                {admin && <Button variant="secondary" className="flex items-center gap-1 !px-2 !py-1 text-xs" onClick={() => setConfiguring(s)}><Settings2 size={13} /> Configure</Button>}
                {(s.state === "active" || s.state === "waiting") && <>
                  <Button variant="secondary" disabled={busy === s.shop_id} className="flex items-center gap-1 !px-2 !py-1 text-xs" onClick={() => void act(s, "scan")}><Zap size={13} /> {busy === s.shop_id ? "Scanning…" : "Scan now"}</Button>
                  {admin && <Button variant="secondary" className="flex items-center gap-1 !px-2 !py-1 text-xs" onClick={() => void act(s, "pause")}><Pause size={13} /> Pause</Button>}
                </>}
                {admin && (s.state === "paused" || s.state === "error") && <Button variant="secondary" className="flex items-center gap-1 !px-2 !py-1 text-xs" onClick={() => void act(s, "resume")}><Play size={13} /> Resume</Button>}
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-sm font-semibold">Products</h2>
          <div className="flex-1" />
          <div className="w-44"><Select aria-label="Filter by stock" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">All statuses</option><option value="in_stock">In stock</option><option value="out_of_stock">Out of stock</option>
            <option value="preorder">Pre-order</option><option value="none">Never checked</option>
          </Select></div>
          <div className="w-44"><Select aria-label="Filter by shop" value={shopFilter} onChange={(e) => setShopFilter(e.target.value)}>
            <option value="">All shops</option>
            {status?.shops.map((s) => <option key={s.shop_id} value={s.shop_id}>{s.name}</option>)}
          </Select></div>
        </div>
        {error && <Alert>{error}</Alert>}
        {rows && rows.length === 0 && <EmptyState>No product–shop links yet. Link shops to products in the <Link className="underline" href="/products">Product Manager</Link>.</EmptyState>}
        {visible.length > 0 && (
          <Table>
            <thead><tr><th>Product</th><th>Shop</th><th>Status</th><th className="text-right">Price</th><th>Last update</th><th>How</th><th></th></tr></thead>
            <tbody>
              {visible.map((r) => {
                const st = r.stock_status ? STOCK[r.stock_status] : null;
                const changed = r.previous_status && r.previous_status !== r.stock_status;
                const overMax = r.price_cents !== null && r.max_price_cents !== null && r.price_cents > r.max_price_cents;
                return (
                  <tr key={r.watch_id} className={r.product_monitored && r.watch_active ? "" : "opacity-60"}>
                    <td>
                      <div className="flex items-center gap-1.5 font-medium">{r.is_demo && <DemoBadge />}{r.product}</div>
                      <div className="text-xs text-zinc-500">{r.language}{!r.product_monitored ? " · not monitored" : ""}</div>
                    </td>
                    <td>{r.shop}</td>
                    <td>
                      {st ? <Badge tone={st.tone}>{st.label}</Badge> : <span className="text-xs text-zinc-500">never checked</span>}
                      {changed && <div className="mt-0.5 text-[11px] text-zinc-500">was {STOCK[r.previous_status!]?.label.toLowerCase()}</div>}
                    </td>
                    <td className="whitespace-nowrap text-right tabular-nums">
                      <span className={overMax ? "text-red-600 dark:text-red-400" : ""} title={overMax ? "Above your maximum price" : undefined}>{formatMoney(r.price_cents)}</span>
                      {r.previous_price_cents !== null && r.price_cents !== null && r.previous_price_cents !== r.price_cents &&
                        <div className="text-[11px] text-zinc-500">was {formatMoney(r.previous_price_cents)}</div>}
                    </td>
                    <td className="whitespace-nowrap text-xs">{r.observed_at ? timeAgo(r.observed_at) : "—"}<div className="text-zinc-500">{r.observations} checks</div></td>
                    <td className="text-xs">{r.source ? (r.source === "manual" ? "Manual" : "Automatic") : "—"}{!r.automatic && <div className="text-zinc-500">manual shop</div>}</td>
                    <td>{r.product_url && <a href={r.product_url} target="_blank" rel="noopener noreferrer" className="text-blue-600 dark:text-blue-400" aria-label={`Open ${r.product} at ${r.shop}`}><ExternalLink size={15} /></a>}</td>
                  </tr>
                );
              })}
            </tbody>
          </Table>
        )}
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Alerts" subtitle="Restocks, new listings and price drops. Each event is stored once and, if switched on in Settings, sent to Telegram once."
          action={notes && notes.some((n) => !n.read_at) ? <Button variant="secondary" className="!px-2 !py-1 text-xs" onClick={async () => { await api("/api/notifications/read-all", { method: "POST" }); void reloadNotes(); }}>Mark all read</Button> : undefined}>
          {notes && notes.length === 0 && <EmptyState>No alerts yet.</EmptyState>}
          <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
            {notes?.map((n) => (
              <li key={n.id} className="flex gap-2 py-2 text-sm">
                <Bell size={14} className={`mt-0.5 shrink-0 ${n.read_at ? "text-zinc-400" : "text-blue-600 dark:text-blue-400"}`} aria-hidden />
                <div className="min-w-0">
                  <div className={`flex items-center gap-1.5 ${n.read_at ? "" : "font-medium"}`}>{n.is_demo && <DemoBadge />}{n.title}</div>
                  <div className="text-xs text-zinc-500">{n.body} · {timeAgo(n.created_at)}</div>
                </div>
              </li>
            ))}
          </ul>
        </Card>
        <Card title="Scanner log" subtitle="Latest scans and manual checks">
          {logs && logs.length === 0 && <EmptyState>Nothing logged yet.</EmptyState>}
          <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
            {logs?.map((l) => (
              <li key={l.id} className="flex items-start justify-between gap-2 py-2 text-sm">
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5 truncate">{l.is_demo && <DemoBadge />}{l.product ?? "—"} <span className="text-xs text-zinc-500">at {l.shop ?? "—"}</span></div>
                  <div className="truncate text-xs text-zinc-500">{timeAgo(l.started_at)}{l.message ? ` · ${l.message}` : ""}{l.http_status ? ` · HTTP ${l.http_status}` : ""}{l.duration_ms !== null ? ` · ${l.duration_ms} ms` : ""}</div>
                </div>
                <Badge tone={l.result === "success" ? "green" : "red"}>{l.result === "success" ? "OK" : "Error"}</Badge>
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <RestockPanel />

      {configuring && status && (
        <Modal title={`Scanner settings: ${configuring.name}`} onClose={() => setConfiguring(null)}>
          <ScannerSettings shop={configuring} adapters={status.adapters} minInterval={status.min_interval_minutes}
            onCancel={() => setConfiguring(null)} onSaved={() => { setConfiguring(null); reloadAll(); }} />
        </Modal>
      )}
    </div>
  );
}
