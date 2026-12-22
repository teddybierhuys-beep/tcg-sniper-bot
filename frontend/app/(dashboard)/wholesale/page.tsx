"use client";

import { useState } from "react";
import { ExternalLink, Pencil, Plus, Trash2 } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, Card, Checkbox, EmptyState, Input, LoadError, Loading, PageHeader, Select, Textarea } from "@/components/ui";
import { api, eurosToCents, formatDate, formatMoney } from "@/lib/api";
import type { Product, Supplier } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { confirmAction } from "@/lib/feedback";

const STATUS: Record<Supplier["status"], { label: string; tone: "gray" | "blue" | "amber" | "green" | "red" }> = {
  lead: { label: "Nog benaderen", tone: "gray" }, contacted: { label: "Benaderd", tone: "blue" }, applied: { label: "Account aangevraagd", tone: "amber" },
  approved: { label: "Goedgekeurd", tone: "green" }, rejected: { label: "Afgewezen", tone: "red" },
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
      } catch (err) { setError(err instanceof Error ? err.message : "Opslaan is niet gelukt"); }
    }}>
      <div className="grid gap-3 sm:grid-cols-[2fr_1fr]">
        <Input label="Bedrijfsnaam" value={f.name} onChange={set("name")} required />
        <Input label="Land (2 letters)" value={f.country} onChange={set("country")} maxLength={2} />
      </div>
      <Input label="Website" type="url" value={f.website} onChange={set("website")} placeholder="https://" />
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="E-mailadres" type="email" value={f.contact_email} onChange={set("contact_email")} />
        <Input label="Telefoonnummer" value={f.contact_phone} onChange={set("contact_phone")} />
      </div>
      <Textarea label="Wat vragen ze van je?" value={f.business_requirements} onChange={set("business_requirements")} placeholder="Bijv. KvK-nummer, btw-nummer, fysieke winkel" />
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Wat verkopen ze?" value={f.product_categories} onChange={set("product_categories")} placeholder="Booster boxes, ETB's" />
        <Input label="Minimale bestelling" value={f.minimum_order} onChange={set("minimum_order")} placeholder="Bijv. € 500 of 1 doos" />
      </div>
      <Textarea label="Verzending" value={f.shipping_conditions} onChange={set("shipping_conditions")} />
      <Select label="Status" value={f.status} onChange={set("status")}>
        {Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
      </Select>
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Link waar je dit hebt gevonden" type="url" value={f.source_url} onChange={set("source_url")} placeholder="https://" />
        <Input label="Nagekeken op" type="date" value={f.last_verified_at} onChange={set("last_verified_at")} />
      </div>
      <Checkbox label="Nagekeken" hint="Vink dit aan als je de gegevens bij een officiële bron hebt gecontroleerd (met link)." checked={verified} onChange={(e) => setVerified(e.target.checked)} />
      <Textarea label="Notities" value={f.notes} onChange={set("notes")} />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Groothandel opslaan</Button></div>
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
      if (price === null || Number.isNaN(price) || Number.isNaN(ship)) { setError("Vul prijzen in zoals 42,50"); return; }
      try {
        await api(`/api/suppliers/${s.id}/quotes`, { method: "POST", body: JSON.stringify({
          product_id: f.product_id ? Number(f.product_id) : null, description: f.description, unit_price_cents: price,
          minimum_quantity: f.min ? Number(f.min) : null, shipping_cents: ship, valid_until: f.valid_until || null,
          received_at: f.received_at || null, resale_permitted: f.resale === "unknown" ? null : f.resale === "yes", notes: f.notes || null }) });
        onDone();
      } catch (err) { setError(err instanceof Error ? err.message : "Opslaan is niet gelukt"); }
    }}>
      <Select label="Product (nodig om te vergelijken)" value={f.product_id} onChange={set("product_id")}>
        <option value="">Geen</option>
        {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.language})</option>)}
      </Select>
      <Input label="Wat bieden ze aan?" value={f.description} onChange={set("description")} placeholder="Bijv. ETB, doos van 10" required />
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Prijs per stuk (€)" inputMode="decimal" value={f.price} onChange={set("price")} required />
        <Input label="Minimaal aantal" type="number" min={1} value={f.min} onChange={set("min")} />
        <Input label="Verzending totaal (€)" inputMode="decimal" value={f.ship} onChange={set("ship")} />
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Ontvangen op" type="date" value={f.received_at} onChange={set("received_at")} />
        <Input label="Geldig tot" type="date" value={f.valid_until} onChange={set("valid_until")} />
        <Select label="Doorverkopen?" value={f.resale} onChange={set("resale")}>
          <option value="unknown">Onbekend</option><option value="yes">Mag</option><option value="no">Mag niet</option>
        </Select>
      </div>
      <Textarea label="Notities" value={f.notes} onChange={set("notes")} />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Offerte opslaan</Button></div>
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
      <PageHeader title="Groothandels"
        description="Je eigen lijst met groothandels: wat ze vragen, hoe ver je bent en welke offertes je hebt. De app zoekt hier niets zelf op."
        actions={<Button onClick={() => setEditing("new")}><Plus size={15} className="mr-1 inline" />Groothandel toevoegen</Button>} />
      <Alert kind="info">De meeste groothandels verkopen alleen aan bedrijven met een KvK- en btw-nummer. Vraag het steeds na.</Alert>
      {error && <LoadError text={error} retry={reload} />}
      {!data && !error && <Loading />}
      {msg && <Alert>{msg}</Alert>}
      {data && data.length === 0 && <EmptyState>Nog geen groothandels. Voeg er een toe die je wilt benaderen.</EmptyState>}
      <div className="grid gap-4 lg:grid-cols-2">
        {data?.map((s) => (
          <Card key={s.id}>
            <div className="flex items-start gap-2">
              <div className="flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="font-semibold">{s.name}</h2>
                  {s.country && <span className="text-xs text-zinc-500">{s.country}</span>}
                  <Badge tone={STATUS[s.status].tone}>{STATUS[s.status].label}</Badge>
                  {s.verified ? <Badge tone="green">Nagekeken</Badge> : <Badge tone="amber">Niet nagekeken</Badge>}
                </div>
                {s.website && <a href={s.website} target="_blank" rel="noopener noreferrer" className="mt-0.5 inline-flex items-center gap-1 text-xs text-blue-600 hover:underline dark:text-blue-400">{s.website} <ExternalLink size={11} /></a>}
              </div>
              <button onClick={() => setEditing(s)} className="p-1.5 text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100" aria-label={`${s.name} aanpassen`}><Pencil size={15} /></button>
              <button onClick={async () => {
                if (!(await confirmAction(`${s.name} en alle offertes verwijderen?`))) return;
                try { await api(`/api/suppliers/${s.id}`, { method: "DELETE" }); void reload(); } catch (err) { setMsg(err instanceof Error ? err.message : "Dat is niet gelukt"); }
              }} className="p-1.5 text-zinc-500 hover:text-red-600" aria-label={`${s.name} verwijderen`}><Trash2 size={15} /></button>
            </div>
            <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
              {s.business_requirements && <><dt className="text-zinc-500">Ze vragen</dt><dd>{s.business_requirements}</dd></>}
              {s.product_categories && <><dt className="text-zinc-500">Producten</dt><dd>{s.product_categories}</dd></>}
              {s.minimum_order && <><dt className="text-zinc-500">Minimale bestelling</dt><dd>{s.minimum_order}</dd></>}
              {s.shipping_conditions && <><dt className="text-zinc-500">Verzending</dt><dd>{s.shipping_conditions}</dd></>}
              {(s.contact_email || s.contact_phone) && <><dt className="text-zinc-500">Contact</dt><dd>{[s.contact_email, s.contact_phone].filter(Boolean).join(" · ")}</dd></>}
              <dt className="text-zinc-500">Bron</dt><dd>{s.source_url ? <a className="underline" href={s.source_url} target="_blank" rel="noopener noreferrer">link</a> : "geen"}{s.last_verified_at ? ` · nagekeken ${formatDate(s.last_verified_at)}` : ""}</dd>
            </dl>
            {s.notes && <p className="mt-2 rounded-md bg-zinc-50 p-2 text-sm dark:bg-zinc-950/50">{s.notes}</p>}
            <div className="mt-3 border-t border-zinc-100 pt-3 dark:border-zinc-800">
              <div className="mb-1 flex items-center justify-between">
                <span className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Offertes</span>
                <button onClick={() => setQuoteFor(s)} className="text-xs text-blue-600 hover:underline dark:text-blue-400">+ Offerte toevoegen</button>
              </div>
              {s.quotes.length === 0 ? <p className="text-xs text-zinc-500">Nog geen offertes.</p> : (
                <ul className="space-y-1.5">
                  {s.quotes.map((q) => (
                    <li key={q.id} className={`flex items-start gap-2 text-sm ${q.expired ? "opacity-60" : ""}`}>
                      <div className="flex-1">
                        <span className="font-medium">{q.description}</span>{q.product && <span className="text-xs text-zinc-500"> · {q.product}</span>}
                        <div className="text-xs text-zinc-500">
                          {formatMoney(q.unit_price_cents)} per stuk{q.minimum_quantity ? ` · minimaal ${q.minimum_quantity}` : ""}{q.shipping_cents != null ? ` · verzending ${formatMoney(q.shipping_cents)}` : ""}
                          {q.valid_until ? ` · geldig tot ${formatDate(q.valid_until)}` : ""}{q.expired ? " (verlopen)" : ""}
                          {" · doorverkopen "}{q.resale_permitted == null ? "onbekend" : q.resale_permitted ? "mag" : "mag niet"}
                        </div>
                      </div>
                      <button aria-label="Offerte verwijderen" className="text-zinc-400 hover:text-red-600" onClick={async () => { if (!(await confirmAction("Deze offerte verwijderen?"))) return; await api(`/api/suppliers/${s.id}/quotes/${q.id}`, { method: "DELETE" }); void reload(); }}><Trash2 size={13} /></button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </Card>
        ))}
      </div>
      {editing && <Modal wide title={editing === "new" ? "Groothandel toevoegen" : `${editing.name} aanpassen`} onClose={() => setEditing(null)}>
        <SupplierForm s={editing === "new" ? undefined : editing} onDone={() => { setEditing(null); void reload(); }} /></Modal>}
      {quoteFor && products && <Modal wide title={`Offerte van ${quoteFor.name}`} onClose={() => setQuoteFor(null)}>
        <QuoteForm s={quoteFor} products={products} onDone={() => { setQuoteFor(null); void reload(); }} /></Modal>}
    </div>
  );
}

