"use client";

import { useState } from "react";
import { ExternalLink, Pencil, Plus, Trash2 } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, Card, Checkbox, EmptyState, Input, PageHeader, Select, Textarea } from "@/components/ui";
import { api, eurosToCents, formatDate, formatMoney } from "@/lib/api";
import type { Product, Supplier } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const STATUS: Record<Supplier["status"], { label: string; tone: "gray" | "blue" | "amber" | "green" | "red" }> = {
  lead: { label: "Lead", tone: "gray" }, contacted: { label: "Contacted", tone: "blue" }, applied: { label: "Account requested", tone: "amber" },
  approved: { label: "Approved", tone: "green" }, rejected: { label: "Rejected", tone: "red" },
};

function SupplierForm({ s, onDone }: { s?: Supplier; onDone: () => void }) {
  const [f, setF] = useState({
    name: s?.name ?? "", website: s?.website ?? "", country: s?.country ?? "NL", contact_email: s?.contact_email ?? "",
    contact_phone: s?.contact_phone ?? "", business_requirements: s?.business_requirements ?? "",
    product_categories: s?.product_categories ?? "", minimum_order: s?.minimum_order ?? "",
    shipping_conditions: s?.shipping_conditions ?? "", status: s?.status ?? "lead", source_url: s?.source_url ?? "",
    last_verified_at: s?.last_verified_at ?? "", notes: s?.notes ?? "",
  });
  const [verified, setVerified] = useState(s?.verified ?? false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      const body = Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v === "" ? null : v]));
      try {
        await api(s ? `/api/suppliers/${s.id}` : "/api/suppliers", { method: s ? "PUT" : "POST", body: JSON.stringify({ ...body, verified }) });
        onDone();
      } catch (err) { setError(err instanceof Error ? err.message : "Could not save"); }
    }}>
      <div className="grid gap-3 sm:grid-cols-[2fr_1fr]">
        <Input label="Company name" value={f.name} onChange={set("name")} required />
        <Input label="Country (2 letters)" value={f.country} onChange={set("country")} maxLength={2} />
      </div>
      <Input label="Website" type="url" value={f.website} onChange={set("website")} placeholder="https://" />
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Contact e-mail" type="email" value={f.contact_email} onChange={set("contact_email")} />
        <Input label="Contact phone" value={f.contact_phone} onChange={set("contact_phone")} />
      </div>
      <Textarea label="Business requirements" value={f.business_requirements} onChange={set("business_requirements")} placeholder="e.g. KvK number, VAT number, physical shop" />
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Product categories" value={f.product_categories} onChange={set("product_categories")} placeholder="Booster boxes, ETBs" />
        <Input label="Minimum order" value={f.minimum_order} onChange={set("minimum_order")} placeholder="e.g. €500 or 1 case" />
      </div>
      <Textarea label="Shipping conditions" value={f.shipping_conditions} onChange={set("shipping_conditions")} />
      <Select label="Status" value={f.status} onChange={set("status")}>
        {Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
      </Select>
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Source link (where the details come from)" type="url" value={f.source_url} onChange={set("source_url")} placeholder="https://" />
        <Input label="Last verified on" type="date" value={f.last_verified_at} onChange={set("last_verified_at")} />
      </div>
      <Checkbox label="Verified" hint="Only tick this after confirming the details from an official source (needs a source link)." checked={verified} onChange={(e) => setVerified(e.target.checked)} />
      <Textarea label="Notes" value={f.notes} onChange={set("notes")} />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Save supplier</Button></div>
    </form>
  );
}

function QuoteForm({ s, products, onDone }: { s: Supplier; products: Product[]; onDone: () => void }) {
  const [f, setF] = useState({ product_id: "", description: "", price: "", min: "", ship: "", valid_until: "", received_at: "", resale: "unknown", notes: "" });
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      const price = eurosToCents(f.price), ship = eurosToCents(f.ship);
      if (price === null || Number.isNaN(price) || Number.isNaN(ship)) { setError("Enter prices like 42,50"); return; }
      try {
        await api(`/api/suppliers/${s.id}/quotes`, { method: "POST", body: JSON.stringify({
          product_id: f.product_id ? Number(f.product_id) : null, description: f.description, unit_price_cents: price,
          minimum_quantity: f.min ? Number(f.min) : null, shipping_cents: ship, valid_until: f.valid_until || null,
          received_at: f.received_at || null, resale_permitted: f.resale === "unknown" ? null : f.resale === "yes", notes: f.notes || null }) });
        onDone();
      } catch (err) { setError(err instanceof Error ? err.message : "Could not save"); }
    }}>
      <Select label="Product (needed for the bulk comparison)" value={f.product_id} onChange={set("product_id")}>
        <option value="">Not linked</option>
        {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language})</option>)}
      </Select>
      <Input label="What is offered" value={f.description} onChange={set("description")} placeholder="e.g. ETB, case of 10" required />
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Price per unit (€, excl. shipping)" inputMode="decimal" value={f.price} onChange={set("price")} required />
        <Input label="Minimum quantity" type="number" min={1} value={f.min} onChange={set("min")} />
        <Input label="Shipping (€, total)" inputMode="decimal" value={f.ship} onChange={set("ship")} />
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Received on" type="date" value={f.received_at} onChange={set("received_at")} />
        <Input label="Valid until" type="date" value={f.valid_until} onChange={set("valid_until")} />
        <Select label="Resale allowed?" value={f.resale} onChange={set("resale")}>
          <option value="unknown">Unknown</option><option value="yes">Yes</option><option value="no">No</option>
        </Select>
      </div>
      <Textarea label="Notes" value={f.notes} onChange={set("notes")} />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Save quote</Button></div>
    </form>
  );
}

export default function WholesalePage() {
  const { data, error, reload } = useApi<Supplier[]>("/api/suppliers");
  const { data: products } = useApi<Product[]>("/api/products");
  const [editing, setEditing] = useState<Supplier | "new" | null>(null);
  const [quoteFor, setQuoteFor] = useState<Supplier | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  return (
    <div className="space-y-5">
      <PageHeader title="Wholesale Finder"
        description="Keep track of distributors and wholesalers: what they require, your contact status and the quotes you received. Nothing here is looked up automatically: you add what you have verified yourself."
        actions={<Button onClick={() => setEditing("new")}><Plus size={15} className="mr-1 inline" />Add supplier</Button>} />
      <Alert kind="info">Most distributors and wholesalers only sell to registered businesses (for example with a KvK and VAT number): check each one. Mark a supplier &ldquo;verified&rdquo; only when you checked its details at an official source.</Alert>
      {error && <Alert>{error}</Alert>}
      {msg && <Alert>{msg}</Alert>}
      {data && data.length === 0 && <EmptyState>No suppliers yet. Add a wholesaler or distributor you want to contact.</EmptyState>}
      <div className="grid gap-4 lg:grid-cols-2">
        {data?.map((s) => (
          <Card key={s.id}>
            <div className="flex items-start gap-2">
              <div className="flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="font-semibold">{s.name}</h2>
                  {s.country && <span className="text-xs text-zinc-500">{s.country}</span>}
                  <Badge tone={STATUS[s.status].tone}>{STATUS[s.status].label}</Badge>
                  {s.verified ? <Badge tone="green">Verified</Badge> : <Badge tone="amber">Unverified lead</Badge>}
                </div>
                {s.website && <a href={s.website} target="_blank" rel="noopener noreferrer" className="mt-0.5 inline-flex items-center gap-1 text-xs text-blue-600 hover:underline dark:text-blue-400">{s.website} <ExternalLink size={11} /></a>}
              </div>
              <button onClick={() => setEditing(s)} className="p-1.5 text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100" aria-label={`Edit ${s.name}`}><Pencil size={15} /></button>
              <button onClick={async () => {
                if (!confirm(`Delete ${s.name} and its quotes?`)) return;
                try { await api(`/api/suppliers/${s.id}`, { method: "DELETE" }); void reload(); } catch (err) { setMsg(err instanceof Error ? err.message : "Failed"); }
              }} className="p-1.5 text-zinc-500 hover:text-red-600" aria-label={`Delete ${s.name}`}><Trash2 size={15} /></button>
            </div>
            <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
              {s.business_requirements && <><dt className="text-zinc-500">Requirements</dt><dd>{s.business_requirements}</dd></>}
              {s.product_categories && <><dt className="text-zinc-500">Products</dt><dd>{s.product_categories}</dd></>}
              {s.minimum_order && <><dt className="text-zinc-500">Minimum order</dt><dd>{s.minimum_order}</dd></>}
              {s.shipping_conditions && <><dt className="text-zinc-500">Shipping</dt><dd>{s.shipping_conditions}</dd></>}
              {(s.contact_email || s.contact_phone) && <><dt className="text-zinc-500">Contact</dt><dd>{[s.contact_email, s.contact_phone].filter(Boolean).join(" · ")}</dd></>}
              <dt className="text-zinc-500">Source</dt><dd>{s.source_url ? <a className="underline" href={s.source_url} target="_blank" rel="noopener noreferrer">link</a> : "none"}{s.last_verified_at ? ` · checked ${formatDate(s.last_verified_at)}` : ""}</dd>
            </dl>
            {s.notes && <p className="mt-2 rounded-md bg-zinc-50 p-2 text-sm dark:bg-zinc-950/50">{s.notes}</p>}
            <div className="mt-3 border-t border-zinc-100 pt-3 dark:border-zinc-800">
              <div className="mb-1 flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Quotes</span>
                <button onClick={() => setQuoteFor(s)} className="text-xs text-blue-600 hover:underline dark:text-blue-400">+ Add quote</button>
              </div>
              {s.quotes.length === 0 ? <p className="text-xs text-zinc-500">No quotes recorded.</p> : (
                <ul className="space-y-1.5">
                  {s.quotes.map((q) => (
                    <li key={q.id} className={`flex items-start gap-2 text-sm ${q.expired ? "opacity-60" : ""}`}>
                      <div className="flex-1">
                        <span className="font-medium">{q.description}</span>{q.product && <span className="text-xs text-zinc-500"> · {q.product}</span>}
                        <div className="text-xs text-zinc-500">
                          {formatMoney(q.unit_price_cents)} per unit{q.minimum_quantity ? ` · min ${q.minimum_quantity}` : ""}{q.shipping_cents != null ? ` · shipping ${formatMoney(q.shipping_cents)}` : ""}
                          {q.valid_until ? ` · valid until ${formatDate(q.valid_until)}` : ""}{q.expired ? " (expired)" : ""}
                          {" · resale "}{q.resale_permitted == null ? "unknown" : q.resale_permitted ? "allowed" : "not allowed"}
                        </div>
                      </div>
                      <button aria-label="Delete quote" className="text-zinc-400 hover:text-red-600" onClick={async () => { await api(`/api/suppliers/${s.id}/quotes/${q.id}`, { method: "DELETE" }); void reload(); }}><Trash2 size={13} /></button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </Card>
        ))}
      </div>
      {editing && <Modal wide title={editing === "new" ? "Add supplier" : `Edit ${editing.name}`} onClose={() => setEditing(null)}>
        <SupplierForm s={editing === "new" ? undefined : editing} onDone={() => { setEditing(null); void reload(); }} /></Modal>}
      {quoteFor && products && <Modal wide title={`Quote from ${quoteFor.name}`} onClose={() => setQuoteFor(null)}>
        <QuoteForm s={quoteFor} products={products} onDone={() => { setQuoteFor(null); void reload(); }} /></Modal>}
    </div>
  );
}

