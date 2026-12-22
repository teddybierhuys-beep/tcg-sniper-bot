"use client";

import { useState } from "react";
import { ExternalLink, Pencil, Plus, ShieldAlert, Trash2 } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, Card, DemoBadge, EmptyState, Input, PageHeader, Select, Textarea } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatDate, formatMoney, timeAgo } from "@/lib/api";
import type { Shop } from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";
import { useApi } from "@/lib/useApi";

const METHOD: Record<Shop["monitoring_method"], string> = {
  official_api: "Official API", product_feed: "Product feed", public_page: "Public product pages",
  manual: "Manual links", unsupported: "Not supported",
};
const STATUS: Record<Shop["connection_status"], { label: string; tone: "gray" | "green" | "amber" | "red"; help: string }> = {
  unverified: { label: "Unverified", tone: "amber", help: "Terms and technical access not yet checked. Use manual links." },
  active: { label: "Active", tone: "green", help: "Monitoring works and has been tested." },
  paused: { label: "Paused", tone: "gray", help: "Monitoring is switched off by you." },
  error: { label: "Error", tone: "red", help: "The last scan failed. See the error below." },
  unsupported: { label: "No automation", tone: "red", help: "This shop does not permit or block automated access. Manual workflow only." },
};
const RESTRICTION_LABEL: Record<string, string> = {
  max_per_order: "Max per order", max_per_customer: "Max per customer", no_automation: "No automated access",
  no_resale: "No resale allowed", business_only: "Business accounts only", other: "Other",
};

function ShopForm({ shop, onSaved, onCancel }: { shop?: Shop; onSaved: () => void; onCancel: () => void }) {
  const [f, setF] = useState({
    name: shop?.name ?? "", website: shop?.website ?? "https://", country: shop?.country ?? "NL",
    monitoring_method: shop?.monitoring_method ?? "manual", connection_status: shop?.connection_status ?? "unverified",
    terms_notes: shop?.terms_notes ?? "", terms_checked: shop?.terms_checked_at?.slice(0, 10) ?? "",
    shipping: centsToEuros(shop?.default_shipping_cents), free_from: centsToEuros(shop?.free_shipping_from_cents),
  });
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      try {
        const { terms_checked, shipping, free_from, ...rest } = f;
        const ship = eurosToCents(shipping), free = eurosToCents(free_from);
        if (Number.isNaN(ship) || Number.isNaN(free)) { setError("Enter shipping amounts like 4,95"); return; }
        await api(shop ? `/api/shops/${shop.id}` : "/api/shops", {
          method: shop ? "PUT" : "POST",
          body: JSON.stringify({ ...rest, terms_notes: f.terms_notes || null, terms_checked_at: terms_checked ? `${terms_checked}T00:00:00Z` : null,
            default_shipping_cents: ship, free_shipping_from_cents: free }),
        });
        onSaved();
      } catch (err) { setError(err instanceof Error ? err.message : "Could not save"); }
    }}>
      <div className="grid gap-3 sm:grid-cols-[2fr_1fr]">
        <Input label="Shop name" value={f.name} onChange={set("name")} required />
        <Input label="Country (2 letters)" value={f.country} onChange={set("country")} maxLength={2} required />
      </div>
      <Input label="Website" type="url" value={f.website} onChange={set("website")} required />
      <div className="grid gap-3 sm:grid-cols-2">
        <Select label="Monitoring method" value={f.monitoring_method} onChange={set("monitoring_method")}>
          {Object.entries(METHOD).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
        <Select label="Status" value={f.connection_status} onChange={set("connection_status")}>
          {Object.entries(STATUS).filter(([k]) => k !== "active" && k !== "error").map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </Select>
      </div>
      <p className="text-xs text-zinc-500">“Active” is set by the scanner only after a successful, tested scan. It can’t be set by hand.</p>
      <Textarea label="Terms & automation notes" value={f.terms_notes} onChange={set("terms_notes")} placeholder="What do the shop's terms say about automated access, purchase limits and resale?" />
      <Input label="Terms last checked on" type="date" value={f.terms_checked} onChange={set("terms_checked")} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Shipping cost per order (€, optional)" inputMode="decimal" value={f.shipping} onChange={set("shipping")} placeholder="4,95" />
        <Input label="Free shipping from (€, optional)" inputMode="decimal" value={f.free_from} onChange={set("free_from")} placeholder="50,00" />
      </div>
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onCancel}>Cancel</Button>
        <Button type="submit">Save shop</Button>
      </div>
    </form>
  );
}

function RestrictionForm({ shop, onSaved }: { shop: Shop; onSaved: () => void }) {
  const [kind, setKind] = useState("max_per_order");
  const [qty, setQty] = useState("");
  const [desc, setDesc] = useState("");
  const [url, setUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      try {
        await api(`/api/shops/${shop.id}/restrictions`, { method: "POST", body: JSON.stringify({
          kind, max_quantity: qty ? Number(qty) : null, description: desc || null, source_url: url || null,
          verified_at: new Date().toISOString() }) });
        onSaved();
      } catch (err) { setError(err instanceof Error ? err.message : "Could not save"); }
    }}>
      <Select label="Rule" value={kind} onChange={(e) => setKind(e.target.value)}>
        {Object.entries(RESTRICTION_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </Select>
      {(kind === "max_per_order" || kind === "max_per_customer") && <Input label="Maximum quantity" type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} required />}
      <Textarea label="Details" value={desc} onChange={(e) => setDesc(e.target.value)} />
      <Input label="Source (link to terms page)" type="url" value={url} onChange={(e) => setUrl(e.target.value)} />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Add rule</Button></div>
    </form>
  );
}

export default function ShopsPage() {
  const { data: shops, error, reload } = useApi<Shop[]>("/api/shops");
  const admin = Boolean(useAuth().status?.is_platform_admin); // shops are shared: only the app owner changes them
  const [editing, setEditing] = useState<Shop | "new" | null>(null);
  const [ruleFor, setRuleFor] = useState<Shop | null>(null);
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);

  async function addKnown() {
    const r = await api<{ added: string[] }>("/api/shops/known", { method: "POST" });
    setMsg({ kind: "success", text: r.added.length ? `Added: ${r.added.join(", ")}. All start as unverified until their terms are checked.` : "All starter retailers are already in your list." });
    void reload();
  }

  async function remove(s: Shop) {
    if (!window.confirm(`Delete shop "${s.name}"?`)) return;
    try { await api(`/api/shops/${s.id}`, { method: "DELETE" }); setMsg(null); void reload(); }
    catch (e) { setMsg({ kind: "error", text: e instanceof Error ? e.message : "Could not delete" }); }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Shop Manager"
        description="Retailers and the rules that apply to them. A shop only counts as automatically monitored once its terms allow it and a real scan has succeeded."
        actions={admin && <>
          <Button variant="secondary" onClick={() => void addKnown()}>Add starter NL/EU retailers</Button>
          <Button onClick={() => setEditing("new")} className="flex items-center gap-1.5"><Plus size={15} /> New shop</Button>
        </>}
      />
      {error && <Alert>{error}</Alert>}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      {shops && !shops.length && <EmptyState>{admin ? "No shops yet. Start with the starter list or add your own." : "No shops yet. The app owner adds them."}</EmptyState>}
      <div className="grid gap-4 lg:grid-cols-2">
        {shops?.map((s) => {
          const st = STATUS[s.connection_status];
          return (
            <Card key={s.id}>
              <div className="flex items-start gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    {s.is_demo && <DemoBadge />}
                    <h2 className="font-semibold">{s.name}</h2>
                    <span className="text-xs text-zinc-500">{s.country}</span>
                    <Badge tone={st.tone} title={st.help}>{st.label}</Badge>
                    <Badge>{METHOD[s.monitoring_method]}</Badge>
                  </div>
                  <a href={s.website} target="_blank" rel="noopener noreferrer" className="mt-0.5 inline-flex items-center gap-1 text-xs text-blue-600 hover:underline dark:text-blue-400">
                    {s.website} <ExternalLink size={11} />
                  </a>
                </div>
                {admin && <><button onClick={() => setEditing(s)} className="p-1.5 text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100" aria-label={`Edit ${s.name}`}><Pencil size={15} /></button>
                <button onClick={() => void remove(s)} className="p-1.5 text-zinc-500 hover:text-red-600" aria-label={`Delete ${s.name}`}><Trash2 size={15} /></button></>}
              </div>
              <p className="mt-2 text-xs text-zinc-500">{st.help}</p>
              {s.terms_notes && <p className="mt-2 rounded-md bg-zinc-50 p-2 text-sm dark:bg-zinc-950/50">{s.terms_notes}</p>}
              <dl className="mt-3 grid grid-cols-2 gap-y-1 text-xs sm:grid-cols-4">
                <dt className="text-zinc-500">Products linked</dt><dd>{s.watched_products}</dd>
                <dt className="text-zinc-500">Terms checked</dt><dd>{s.terms_checked_at ? formatDate(s.terms_checked_at) : "never"}</dd>
                <dt className="text-zinc-500">Last successful scan</dt><dd>{timeAgo(s.last_successful_scan_at)}</dd>
                <dt className="text-zinc-500">Last error</dt><dd className="truncate">{s.last_error ?? "none"}</dd>
                <dt className="text-zinc-500">Shipping</dt><dd>{s.default_shipping_cents == null ? "not set" : formatMoney(s.default_shipping_cents)}{s.free_shipping_from_cents != null ? ` (free from ${formatMoney(s.free_shipping_from_cents)})` : ""}</dd>
              </dl>
              <div className="mt-3 border-t border-zinc-100 pt-3 dark:border-zinc-800">
                <div className="mb-1 flex items-center justify-between">
                  <span className="flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-zinc-500"><ShieldAlert size={13} /> Rules & limits</span>
                  {admin && <button onClick={() => setRuleFor(s)} className="text-xs text-blue-600 hover:underline dark:text-blue-400">+ Add rule</button>}
                </div>
                {s.restrictions.length === 0 ? <p className="text-xs text-zinc-500">No rules recorded yet.</p> : (
                  <ul className="space-y-1">
                    {s.restrictions.map((r) => (
                      <li key={r.id} className="flex items-start gap-2 text-sm">
                        <Badge tone="amber">{RESTRICTION_LABEL[r.kind] ?? r.kind}{r.max_quantity ? `: ${r.max_quantity}` : ""}</Badge>
                        <span className="flex-1 text-xs text-zinc-600 dark:text-zinc-400">
                          {r.description}
                          {r.source_url && <> · <a className="underline" href={r.source_url} target="_blank" rel="noopener noreferrer">source</a></>}
                        </span>
                        {admin && <button aria-label="Remove rule" className="text-zinc-400 hover:text-red-600"
                          onClick={async () => { await api(`/api/shops/${s.id}/restrictions/${r.id}`, { method: "DELETE" }); void reload(); }}>
                          <Trash2 size={13} />
                        </button>}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </Card>
          );
        })}
      </div>
      {editing && (
        <Modal title={editing === "new" ? "New shop" : `Edit ${editing.name}`} onClose={() => setEditing(null)}>
          <ShopForm shop={editing === "new" ? undefined : editing} onCancel={() => setEditing(null)} onSaved={() => { setEditing(null); void reload(); }} />
        </Modal>
      )}
      {ruleFor && (
        <Modal title={`Add rule for ${ruleFor.name}`} onClose={() => setRuleFor(null)}>
          <RestrictionForm shop={ruleFor} onSaved={() => { setRuleFor(null); void reload(); }} />
        </Modal>
      )}
    </div>
  );
}
